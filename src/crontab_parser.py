import re
from typing import List, Dict, Any, Optional
from datetime import datetime
from croniter import croniter
from .ssh_client import SSHClient


class CrontabTask:
    def __init__(
        self,
        user: str,
        schedule: str,
        command: str,
        last_run: Optional[datetime] = None,
        last_status: str = "unknown",
        raw_line: str = ""
    ):
        self.user = user
        self.schedule = schedule
        self.command = command
        self.last_run = last_run
        self.last_status = last_status
        self.raw_line = raw_line
        self.frequency = self._calculate_frequency()
        self.next_run = self._calculate_next_run()

    def _calculate_frequency(self) -> str:
        try:
            if re.match(r'^@(yearly|annually)$', self.schedule):
                return "每年"
            elif re.match(r'^@monthly$', self.schedule):
                return "每月"
            elif re.match(r'^@weekly$', self.schedule):
                return "每周"
            elif re.match(r'^@daily$', self.schedule):
                return "每天"
            elif re.match(r'^@hourly$', self.schedule):
                return "每小时"
            elif re.match(r'^@reboot$', self.schedule):
                return "启动时"
            else:
                parts = self.schedule.split()
                if len(parts) >= 5:
                    minute, hour, day, month, weekday = parts[:5]
                    
                    if minute == '*' and hour == '*' and day == '*' and month == '*' and weekday == '*':
                        return "每分钟"
                    elif minute == '*/5' and hour == '*' and day == '*' and month == '*' and weekday == '*':
                        return "每5分钟"
                    elif minute == '*/10' and hour == '*' and day == '*' and month == '*' and weekday == '*':
                        return "每10分钟"
                    elif minute == '*/15' and hour == '*' and day == '*' and month == '*' and weekday == '*':
                        return "每15分钟"
                    elif minute == '*/30' and hour == '*' and day == '*' and month == '*' and weekday == '*':
                        return "每30分钟"
                    elif minute == '0' and hour == '*' and day == '*' and month == '*' and weekday == '*':
                        return "每小时"
                    elif minute == '0' and hour == '*/6' and day == '*' and month == '*' and weekday == '*':
                        return "每6小时"
                    elif minute == '0' and hour == '0' and day == '*' and month == '*' and weekday == '*':
                        return "每天"
                    elif minute == '0' and hour == '0' and day == '1' and month == '*' and weekday == '*':
                        return "每月"
                    else:
                        return "自定义"
        except:
            pass
        return "未知"

    def _calculate_next_run(self) -> Optional[datetime]:
        try:
            schedule = self.schedule
            if schedule.startswith('@'):
                if schedule == '@yearly':
                    schedule = '0 0 1 1 *'
                elif schedule == '@monthly':
                    schedule = '0 0 1 * *'
                elif schedule == '@weekly':
                    schedule = '0 0 * * 0'
                elif schedule == '@daily':
                    schedule = '0 0 * * *'
                elif schedule == '@hourly':
                    schedule = '0 * * * *'
                elif schedule == '@reboot':
                    return None
            
            cron = croniter(schedule, datetime.now())
            return cron.get_next(datetime)
        except:
            return None

    def _get_status_display(self) -> str:
        status_map = {
            "success": "成功",
            "failed": "失败",
            "unknown": "未知"
        }
        return status_map.get(self.last_status, self.last_status)

    def to_dict(self) -> Dict[str, Any]:
        return {
            'user': self.user,
            'schedule': self.schedule,
            'command': self.command,
            'frequency': self.frequency,
            'last_run': self.last_run.strftime('%Y-%m-%d %H:%M:%S') if self.last_run else '未知',
            'last_status': self.last_status,
            'next_run': self.next_run.strftime('%Y-%m-%d %H:%M:%S') if self.next_run else '未知',
            'raw_line': self.raw_line
        }


class CrontabParser:
    def __init__(self, ssh_client: SSHClient):
        self.ssh_client = ssh_client

    def get_all_users(self) -> List[str]:
        users = []
        exit_code, output, _ = self.ssh_client.execute_command("cut -d: -f1 /etc/passwd")
        if exit_code == 0:
            users = output.strip().split('\n')
        return users

    def get_user_crontab(self, user: str) -> str:
        if user == 'root':
            exit_code, output, error = self.ssh_client.execute_command("sudo -n crontab -l 2>/dev/null || crontab -l 2>/dev/null")
        else:
            exit_code, output, error = self.ssh_client.execute_command(f"sudo -n -u {user} crontab -l 2>/dev/null || echo ''")
        
        if exit_code == 0 and output:
            return output
        return ""

    def parse_crontab_line(self, line: str, user: str) -> Optional[CrontabTask]:
        line = line.strip()
        
        if not line or line.startswith('#'):
            return None
        
        cron_match = re.match(
            r'^(@(yearly|annually|monthly|weekly|daily|hourly|reboot)|(?:[^\s]+\s){4}[^\s]+)\s+(.*)$',
            line
        )
        
        if cron_match:
            schedule = cron_match.group(1)
            command = cron_match.group(3)
            return CrontabTask(
                user=user,
                schedule=schedule,
                command=command,
                raw_line=line
            )
        
        return None

    def get_all_crontabs(self) -> List[CrontabTask]:
        tasks = []
        
        system_crontabs = [
            '/etc/crontab',
        ]
        
        cron_dirs = [
            '/etc/cron.d',
        ]
        
        for cron_file in system_crontabs:
            content = self.ssh_client.read_file(cron_file)
            if content:
                for line in content.split('\n'):
                    line = line.strip()
                    if line and not line.startswith('#'):
                        system_match = re.match(
                            r'^(@(yearly|annually|monthly|weekly|daily|hourly)|(?:[^\s]+\s){4}[^\s]+)\s+(\S+)\s+(.*)$',
                            line
                        )
                        if system_match:
                            schedule = system_match.group(1)
                            user = system_match.group(3)
                            command = system_match.group(4)
                            tasks.append(CrontabTask(
                                user=user,
                                schedule=schedule,
                                command=command,
                                raw_line=line
                            ))
        
        for cron_dir in cron_dirs:
            exit_code, files, _ = self.ssh_client.execute_command(f"ls -1 {cron_dir} 2>/dev/null")
            if exit_code == 0 and files:
                for filename in files.strip().split('\n'):
                    if filename:
                        content = self.ssh_client.read_file(f"{cron_dir}/{filename}")
                        if content:
                            for line in content.split('\n'):
                                line = line.strip()
                                if line and not line.startswith('#'):
                                    system_match = re.match(
                                        r'^(@(yearly|annually|monthly|weekly|daily|hourly)|(?:[^\s]+\s){4}[^\s]+)\s+(\S+)\s+(.*)$',
                                        line
                                    )
                                    if system_match:
                                        schedule = system_match.group(1)
                                        user = system_match.group(3)
                                        command = system_match.group(4)
                                        tasks.append(CrontabTask(
                                            user=user,
                                            schedule=schedule,
                                            command=command,
                                            raw_line=line
                                        ))
        
        users = self.get_all_users()
        for user in users:
            crontab_content = self.get_user_crontab(user)
            if crontab_content:
                for line in crontab_content.split('\n'):
                    task = self.parse_crontab_line(line, user)
                    if task:
                        tasks.append(task)
        
        return tasks
