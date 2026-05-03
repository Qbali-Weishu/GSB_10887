import re
from typing import List, Dict, Optional, Tuple
from datetime import datetime
from .ssh_client import SSHClient
from .crontab_parser import CrontabTask


class LogAnalyzer:
    def __init__(self, ssh_client: SSHClient):
        self.ssh_client = ssh_client

    def _parse_syslog_timestamp(self, timestamp_str: str) -> Optional[datetime]:
        current_year = datetime.now().year
        formats = [
            "%b %d %H:%M:%S",
            "%Y-%m-%d %H:%M:%S",
            "%b  %d %H:%M:%S",
        ]
        
        for fmt in formats:
            try:
                parsed = datetime.strptime(timestamp_str, fmt)
                if fmt.startswith("%b"):
                    parsed = parsed.replace(year=current_year)
                return parsed
            except ValueError:
                continue
        return None

    def analyze_cron_logs(self, tasks: List[CrontabTask]) -> List[CrontabTask]:
        log_sources = [
            "/var/log/syslog",
            "/var/log/cron",
            "/var/log/messages",
        ]
        
        log_patterns = [
            re.compile(r'(\w+\s+\d+\s+\d+:\d+:\d+).*CRON\[\d+\].*\((\w+)\)\s+CMD\s*\((.*?)\)'),
            re.compile(r'(\d{4}-\d{2}-\d{2}T\d{2}:\d{2}:\d+).*cron.*\((\w+)\)\s+CMD\s*\((.*?)\)'),
        ]
        
        error_patterns = [
            re.compile(r'(\w+\s+\d+\s+\d+:\d+:\d+).*CRON\[\d+\].*\((\w+)\)\s+ERROR.*'),
            re.compile(r'(\w+\s+\d+\s+\d+:\d+:\d+).*CRON\[\d+\].*\((\w+)\)\s+FAILED.*'),
            re.compile(r'(\d{4}-\d{2}-\d{2}T\d{2}:\d{2}:\d+).*cron.*error.*', re.IGNORECASE),
        ]
        
        task_map: Dict[Tuple[str, str], Dict] = {}
        for task in tasks:
            key = (task.user, task.command.strip())
            if key not in task_map:
                task_map[key] = {'task': task, 'runs': [], 'errors': []}
        
        for log_file in log_sources:
            exit_code, content, _ = self.ssh_client.execute_command(
                f"tail -n 1000 {log_file} 2>/dev/null || echo ''"
            )
            if exit_code != 0 or not content:
                continue
            
            for line in content.split('\n'):
                line = line.strip()
                if not line:
                    continue
                
                for pattern in log_patterns:
                    match = pattern.search(line)
                    if match:
                        timestamp_str = match.group(1)
                        user = match.group(2)
                        command = match.group(3).strip() if len(match.groups()) >= 3 else ""
                        
                        timestamp = self._parse_syslog_timestamp(timestamp_str)
                        
                        key = (user, command)
                        if key in task_map:
                            task_map[key]['runs'].append(timestamp)
                            if 'ERROR' in line.upper() or 'FAILED' in line.upper():
                                task_map[key]['errors'].append(timestamp)
                        
                        break
                
                for error_pattern in error_patterns:
                    match = error_pattern.search(line)
                    if match:
                        timestamp_str = match.group(1)
                        user = match.group(2) if len(match.groups()) >= 2 else ""
                        
                        timestamp = self._parse_syslog_timestamp(timestamp_str)
                        
                        for key, info in task_map.items():
                            if key[0] == user:
                                info['errors'].append(timestamp)
        
        for key, info in task_map.items():
            task = info['task']
            
            if info['runs']:
                valid_runs = [t for t in info['runs'] if t]
                if valid_runs:
                    task.last_run = max(valid_runs)
            
            if info['errors']:
                valid_errors = [t for t in info['errors'] if t]
                if valid_errors:
                    last_error = max(valid_errors)
                    if task.last_run:
                        if last_error >= task.last_run:
                            task.last_status = "failed"
                        else:
                            task.last_status = "success"
                    else:
                        task.last_status = "failed"
            elif task.last_run:
                task.last_status = "success"
            else:
                task.last_status = "unknown"
        
        return tasks

    def get_task_logs(self, user: str, command: str, lines: int = 100) -> List[Dict]:
        logs = []
        log_sources = ["/var/log/syslog", "/var/log/cron", "/var/log/messages"]
        
        for log_file in log_sources:
            exit_code, content, _ = self.ssh_client.execute_command(
                f"grep -E '({user}|{re.escape(command)})' {log_file} | tail -n {lines} 2>/dev/null || echo ''"
            )
            if exit_code != 0 or not content:
                continue
            
            for line in content.split('\n'):
                line = line.strip()
                if not line:
                    continue
                
                timestamp = None
                status = "info"
                
                if 'ERROR' in line.upper() or 'FAILED' in line.upper():
                    status = "error"
                elif 'CMD' in line.upper():
                    status = "success"
                
                log_match = re.match(r'^(\w+\s+\d+\s+\d+:\d+:\d+|\d{4}-\d{2}-\d{2}T\d{2}:\d{2}:\d+)', line)
                if log_match:
                    timestamp_str = log_match.group(1)
                    timestamp = self._parse_syslog_timestamp(timestamp_str)
                
                logs.append({
                    'timestamp': timestamp.strftime('%Y-%m-%d %H:%M:%S') if timestamp else '未知',
                    'status': status,
                    'message': line
                })
        
        logs.sort(key=lambda x: x['timestamp'], reverse=True)
        return logs[:lines]
