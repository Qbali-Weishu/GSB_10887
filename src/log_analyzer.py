import re
from typing import List, Dict, Optional, Tuple
from datetime import datetime
from dateutil.parser import parse as parse_datetime
from .ssh_client import SSHClient
from .crontab_parser import CrontabTask


class LogAnalyzer:
    def __init__(self, ssh_client: SSHClient):
        self.ssh_client = ssh_client

    def _parse_timestamp(self, timestamp_str: str) -> Optional[datetime]:
        if not timestamp_str:
            return None
        
        try:
            if 'T' in timestamp_str:
                dt = parse_datetime(timestamp_str)
                return dt.replace(tzinfo=None)
            else:
                current_year = datetime.now().year
                formats = [
                    "%b %d %H:%M:%S",
                    "%b  %d %H:%M:%S",
                ]
                
                for fmt in formats:
                    try:
                        parsed = datetime.strptime(timestamp_str, fmt)
                        parsed = parsed.replace(year=current_year)
                        return parsed
                    except ValueError:
                        continue
        except Exception:
            pass
        
        return None

    def _command_matches(self, task_command: str, log_command: str) -> bool:
        if not task_command or not log_command:
            return False
        
        task_clean = task_command.strip().lower()
        log_clean = log_command.strip().lower()
        
        if task_clean == log_clean:
            return True
        
        if log_clean in task_clean:
            return True
        
        if task_clean in log_clean:
            return True
        
        task_parts = set(re.findall(r'\w+', task_clean))
        log_parts = set(re.findall(r'\w+', log_clean))
        
        common = task_parts & log_parts
        if len(common) >= 3 and len(common) / len(task_parts) >= 0.5:
            return True
        
        return False

    def analyze_cron_logs(self, tasks: List[CrontabTask]) -> List[CrontabTask]:
        log_sources = [
            "/var/log/syslog",
            "/var/log/cron",
            "/var/log/messages",
        ]
        
        cmd_pattern = re.compile(
            r'^(\d{4}-\d{2}-\d{2}T\d{2}:\d{2}:\d+[.,]?\d*[+-]?\d*:?\d*)\s+\S+\s+CRON\[\d+\]:\s+\((\w+)\)\s+CMD\s*\((.*?)\)\s*$',
            re.IGNORECASE
        )
        
        cmd_pattern_old = re.compile(
            r'^(\w+\s+\d+\s+\d+:\d+:\d+)\s+\S+\s+CRON\[\d+\]:\s+\((\w+)\)\s+CMD\s*\((.*?)\)\s*$',
            re.IGNORECASE
        )
        
        generic_cron_pattern = re.compile(
            r'^(\d{4}-\d{2}-\d{2}T\d{2}:\d{2}:\d+[.,]?\d*[+-]?\d*:?\d*)\s+\S+\s+CRON\[\d+\]:\s+\((\w+)\)',
            re.IGNORECASE
        )
        
        generic_cron_pattern_old = re.compile(
            r'^(\w+\s+\d+\s+\d+:\d+:\d+)\s+\S+\s+CRON\[\d+\]:\s+\((\w+)\)',
            re.IGNORECASE
        )
        
        task_events: Dict[Tuple[str, str], List[Dict]] = {}
        
        for log_file in log_sources:
            exit_code, content, _ = self.ssh_client.execute_command(
                f"tail -n 2000 {log_file} 2>/dev/null || echo ''"
            )
            if exit_code != 0 or not content:
                continue
            
            for line in content.split('\n'):
                line = line.strip()
                if not line:
                    continue
                
                is_error = False
                if any(x in line.upper() for x in ['ERROR', 'FAILED', 'EXIT STATUS', 'EXITCODE']):
                    is_error = True
                
                timestamp = None
                user = None
                log_command = None
                matched = False
                
                match = cmd_pattern.match(line)
                if match:
                    timestamp_str = match.group(1)
                    user = match.group(2)
                    log_command = match.group(3)
                    timestamp = self._parse_timestamp(timestamp_str)
                    matched = True
                else:
                    match = cmd_pattern_old.match(line)
                    if match:
                        timestamp_str = match.group(1)
                        user = match.group(2)
                        log_command = match.group(3)
                        timestamp = self._parse_timestamp(timestamp_str)
                        matched = True
                
                if not matched:
                    match = generic_cron_pattern.match(line)
                    if match:
                        timestamp_str = match.group(1)
                        user = match.group(2)
                        timestamp = self._parse_timestamp(timestamp_str)
                        matched = True
                    else:
                        match = generic_cron_pattern_old.match(line)
                        if match:
                            timestamp_str = match.group(1)
                            user = match.group(2)
                            timestamp = self._parse_timestamp(timestamp_str)
                            matched = True
                
                if matched and user and timestamp:
                    for task in tasks:
                        if task.user != user:
                            continue
                        
                        event_key = (task.user, task.command.strip())
                        
                        if log_command and self._command_matches(task.command, log_command):
                            if event_key not in task_events:
                                task_events[event_key] = []
                            
                            task_events[event_key].append({
                                'timestamp': timestamp,
                                'is_error': is_error,
                                'line': line
                            })
                        elif not log_command:
                            if event_key not in task_events:
                                task_events[event_key] = []
                            
                            task_events[event_key].append({
                                'timestamp': timestamp,
                                'is_error': is_error,
                                'line': line
                            })
        
        for task in tasks:
            event_key = (task.user, task.command.strip())
            
            if event_key not in task_events:
                continue
            
            events = task_events[event_key]
            if not events:
                continue
            
            events.sort(key=lambda x: x['timestamp'])
            
            last_event = events[-1]
            task.last_run = last_event['timestamp']
            
            if last_event['is_error']:
                task.last_status = "failed"
            else:
                error_events = [e for e in events if e['is_error']]
                if error_events:
                    last_error = error_events[-1]
                    if last_error['timestamp'] >= last_event['timestamp']:
                        task.last_status = "failed"
                    else:
                        task.last_status = "success"
                else:
                    task.last_status = "success"
        
        return tasks

    def get_task_logs(self, user: str, command: str, lines: int = 100) -> List[Dict]:
        logs = []
        log_sources = ["/var/log/syslog", "/var/log/cron", "/var/log/messages"]
        
        for log_file in log_sources:
            exit_code, content, _ = self.ssh_client.execute_command(
                f"grep -E '({user}|{re.escape(command)})' {log_file} 2>/dev/null | tail -n {lines} || echo ''"
            )
            if exit_code != 0 or not content:
                continue
            
            for line in content.split('\n'):
                line = line.strip()
                if not line:
                    continue
                
                timestamp = None
                status = "info"
                
                if any(x in line.upper() for x in ['ERROR', 'FAILED', 'EXIT STATUS']):
                    status = "error"
                elif 'CMD' in line.upper():
                    status = "success"
                
                timestamp_match = re.match(
                    r'^(\d{4}-\d{2}-\d{2}T\d{2}:\d{2}:\d+[.,]?\d*[+-]?\d*:?\d*|\w+\s+\d+\s+\d+:\d+:\d+)',
                    line
                )
                if timestamp_match:
                    timestamp_str = timestamp_match.group(1)
                    timestamp = self._parse_timestamp(timestamp_str)
                
                logs.append({
                    'timestamp': timestamp.strftime('%Y-%m-%d %H:%M:%S') if timestamp else '未知',
                    'status': status,
                    'message': line
                })
        
        logs.sort(key=lambda x: x['timestamp'], reverse=True)
        return logs[:lines]
