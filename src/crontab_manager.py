import re
from typing import List, Optional
from .ssh_client import SSHClient
from .crontab_parser import CrontabTask


class CrontabManager:
    def __init__(self, ssh_client: SSHClient):
        self.ssh_client = ssh_client

    def get_user_crontab_content(self, user: str) -> str:
        if user == 'root':
            exit_code, output, error = self.ssh_client.execute_command(
                "sudo -n crontab -l 2>/dev/null || crontab -l 2>/dev/null"
            )
        else:
            exit_code, output, error = self.ssh_client.execute_command(
                f"sudo -n -u {user} crontab -l 2>/dev/null || echo ''"
            )
        
        if exit_code == 0 and output:
            return output
        return ""

    def parse_crontab_lines(self, content: str) -> List[str]:
        lines = []
        for line in content.split('\n'):
            lines.append(line)
        return lines

    def reconstruct_crontab(self, lines: List[str], task_to_update: Optional[CrontabTask] = None, 
                              new_task: Optional[CrontabTask] = None, 
                              task_to_remove: Optional[CrontabTask] = None) -> str:
        new_lines = []
        
        for line in lines:
            stripped = line.strip()
            
            if task_to_remove:
                if stripped == task_to_remove.raw_line or \
                   (task_to_remove.raw_line and stripped in task_to_remove.raw_line):
                    continue
            
            if task_to_update and new_task:
                if stripped == task_to_update.raw_line or \
                   (task_to_update.raw_line and stripped in task_to_update.raw_line):
                    new_lines.append(new_task.raw_line if new_task.raw_line else f"{new_task.schedule} {new_task.command}")
                    continue
            
            new_lines.append(line)
        
        if new_task and not task_to_update:
            new_lines.append(f"{new_task.schedule} {new_task.command}")
        
        return '\n'.join(new_lines).strip() + '\n'

    def update_user_crontab(self, user: str, new_content: str) -> bool:
        temp_file = f"/tmp/crontab_{user}_{hash(new_content)}"
        
        self.ssh_client.execute_command(f"cat > {temp_file} << 'EOF'\n{new_content}\nEOF")
        
        if user == 'root':
            exit_code, _, error = self.ssh_client.execute_command(
                f"sudo -n crontab {temp_file} 2>&1"
            )
        else:
            exit_code, _, error = self.ssh_client.execute_command(
                f"sudo -n -u {user} crontab {temp_file} 2>&1"
            )
        
        self.ssh_client.execute_command(f"rm -f {temp_file}")
        
        return exit_code == 0

    def add_task(self, user: str, schedule: str, command: str) -> bool:
        content = self.get_user_crontab_content(user)
        lines = self.parse_crontab_lines(content)
        
        new_task = CrontabTask(
            user=user,
            schedule=schedule,
            command=command,
            raw_line=f"{schedule} {command}"
        )
        
        new_content = self.reconstruct_crontab(lines, new_task=new_task)
        
        return self.update_user_crontab(user, new_content)

    def update_task(self, old_task: CrontabTask, new_schedule: str, new_command: str) -> bool:
        content = self.get_user_crontab_content(old_task.user)
        lines = self.parse_crontab_lines(content)
        
        new_task = CrontabTask(
            user=old_task.user,
            schedule=new_schedule,
            command=new_command,
            raw_line=f"{new_schedule} {new_command}"
        )
        
        new_content = self.reconstruct_crontab(
            lines, 
            task_to_update=old_task, 
            new_task=new_task
        )
        
        return self.update_user_crontab(old_task.user, new_content)

    def delete_task(self, task: CrontabTask) -> bool:
        content = self.get_user_crontab_content(task.user)
        lines = self.parse_crontab_lines(content)
        
        new_content = self.reconstruct_crontab(lines, task_to_remove=task)
        
        return self.update_user_crontab(task.user, new_content)

    def validate_cron_expression(self, expression: str) -> bool:
        if expression.startswith('@'):
            valid_shortcuts = ['@yearly', '@annually', '@monthly', '@weekly', 
                              '@daily', '@hourly', '@reboot']
            return expression in valid_shortcuts
        
        parts = expression.split()
        if len(parts) < 5:
            return False
        
        minute, hour, day, month, weekday = parts[:5]
        
        def is_valid_field(field: str, min_val: int, max_val: int) -> bool:
            if field == '*':
                return True
            
            if field.startswith('*/'):
                try:
                    step = int(field[2:])
                    return step > 0 and step <= max_val
                except ValueError:
                    return False
            
            for part in field.split(','):
                if '-' in part:
                    try:
                        start, end = map(int, part.split('-'))
                        if not (min_val <= start <= end <= max_val):
                            return False
                    except ValueError:
                        return False
                else:
                    try:
                        val = int(part)
                        if not (min_val <= val <= max_val):
                            return False
                    except ValueError:
                        return False
            
            return True
        
        return (is_valid_field(minute, 0, 59) and
                is_valid_field(hour, 0, 23) and
                is_valid_field(day, 1, 31) and
                is_valid_field(month, 1, 12) and
                is_valid_field(weekday, 0, 7))
