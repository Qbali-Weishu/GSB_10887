import re
from typing import List, Dict, Optional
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

    def _normalize_command(self, cmd: str) -> str:
        if not cmd:
            return ""
        
        cmd = cmd.strip()
        cmd = re.sub(r'\s+', ' ', cmd)
        
        octal_pattern = r'\\([0-7]{3})'
        def octal_to_char(match):
            try:
                return chr(int(match.group(1), 8))
            except:
                return match.group(0)
        
        cmd = re.sub(octal_pattern, octal_to_char, cmd)
        
        cmd = cmd.replace("'", "").replace('"', '')
        
        cmd = cmd.lower()
        
        return cmd

    def _commands_match(self, task_cmd: str, log_cmd: str) -> bool:
        if not task_cmd or not log_cmd:
            return False
        
        task_norm = self._normalize_command(task_cmd)
        log_norm = self._normalize_command(log_cmd)
        
        if task_norm == log_norm:
            return True
        
        if task_norm in log_norm:
            return True
        
        if log_norm in task_norm:
            return True
        
        task_keywords = set(re.findall(r'\w+', task_norm))
        log_keywords = set(re.findall(r'\w+', log_norm))
        
        if not task_keywords or not log_keywords:
            return False
        
        common_keywords = task_keywords & log_keywords
        keyword_match_ratio = len(common_keywords) / len(task_keywords)
        
        if keyword_match_ratio >= 0.85 and len(common_keywords) >= 3:
            return True
        
        return False

    def _find_matching_events(self, task: CrontabTask, events: List[Dict]) -> List[Dict]:
        matching = []
        for event in events:
            if event['type'] == 'cmd' and 'command' in event:
                if self._commands_match(task.command, event['command']):
                    matching.append(event)
        return matching

    def analyze_cron_logs(self, tasks: List[CrontabTask]) -> List[CrontabTask]:
        log_sources = [
            "/var/log/syslog",
            "/var/log/cron",
            "/var/log/messages",
        ]
        
        cmd_pattern = re.compile(
            r'^(\d{4}-\d{2}-\d{2}T\d{2}:\d{2}:\d+[.,]?\d*[+-]?\d*:?\d*)\s+\S+\s+CRON\[(\d+)\]:\s+\((\w+)\)\s+CMD\s*\((.*?)\)\s*$',
            re.IGNORECASE
        )
        
        timestamp_pattern = re.compile(
            r'^(\d{4}-\d{2}-\d{2}T\d{2}:\d{2}:\d+[.,]?\d*[+-]?\d*:?\d*)',
            re.IGNORECASE
        )
        
        error_search_pattern = re.compile(
            r'\((\w+)\)\s+(ERROR|FAILED|exit\s+status\s+\d+)',
            re.IGNORECASE
        )
        
        user_events: Dict[str, List[Dict]] = {}
        
        for task in tasks:
            if task.user not in user_events:
                user_events[task.user] = []
        
        all_log_lines = []
        for log_file in log_sources:
            exit_code, content, _ = self.ssh_client.execute_command(
                f"tail -n 3000 {log_file} 2>/dev/null || echo ''"
            )
            if exit_code == 0 and content:
                all_log_lines.extend(content.strip().split('\n'))
        
        for line in all_log_lines:
            line = line.strip()
            if not line:
                continue
            
            cmd_match = cmd_pattern.match(line)
            if cmd_match:
                timestamp_str = cmd_match.group(1)
                pid = cmd_match.group(2)
                user = cmd_match.group(3)
                log_cmd = cmd_match.group(4)
                
                timestamp = self._parse_timestamp(timestamp_str)
                if timestamp and user in user_events:
                    user_events[user].append({
                        'timestamp': timestamp,
                        'pid': pid,
                        'type': 'cmd',
                        'command': log_cmd,
                        'is_error': False,
                        'raw_line': line
                    })
                continue
            
            if 'CRON' in line.upper():
                error_match = error_search_pattern.search(line)
                if error_match:
                    user = error_match.group(1)
                    error_type = error_match.group(2)
                    
                    ts_match = timestamp_pattern.match(line)
                    if ts_match and user in user_events:
                        timestamp = self._parse_timestamp(ts_match.group(1))
                        if timestamp:
                            pid_match = re.search(r'CRON\[(\d+)\]', line)
                            pid = pid_match.group(1) if pid_match else ""
                            
                            user_events[user].append({
                                'timestamp': timestamp,
                                'pid': pid,
                                'type': 'error',
                                'error_type': error_type,
                                'is_error': True,
                                'raw_line': line
                            })
        
        for task in tasks:
            user = task.user
            if user not in user_events:
                continue
            
            events = user_events[user]
            if not events:
                continue
            
            events.sort(key=lambda x: x['timestamp'])
            
            matching_events = self._find_matching_events(task, events)
            
            if not matching_events:
                continue
            
            last_event = matching_events[-1]
            task.last_run = last_event['timestamp']
            
            user_errors = [e for e in events if e['is_error']]
            
            task_failed = False
            
            if user_errors:
                for error in user_errors:
                    if error['pid'] and last_event['pid'] and error['pid'] == last_event['pid']:
                        task_failed = True
                        break
                    
                    time_diff = (error['timestamp'] - last_event['timestamp']).total_seconds()
                    if time_diff >= -5 and time_diff <= 30:
                        if self._commands_match(task.command, last_event.get('command', '')):
                            task_failed = True
                            break
            
            task.last_status = "failed" if task_failed else "success"
        
        return tasks

    def get_task_logs(self, user: str, command: str, lines: int = 100) -> List[Dict]:
        logs = []
        log_sources = ["/var/log/syslog", "/var/log/cron", "/var/log/messages"]
        
        for log_file in log_sources:
            exit_code, content, _ = self.ssh_client.execute_command(
                f"grep -iE '({user}|CRON.*{re.escape(user)})' {log_file} 2>/dev/null | tail -n {lines} || echo ''"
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
