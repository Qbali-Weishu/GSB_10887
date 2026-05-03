#!/usr/bin/env python3
import sys
import os
from datetime import datetime

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))

from src.ssh_client import SSHClient
from src.crontab_manager import CrontabManager


def setup_test_tasks():
    print("=" * 60)
    print("  设置测试定时任务")
    print("=" * 60)
    
    env_path = os.path.join(os.path.dirname(os.path.abspath(__file__)), ".env")
    ssh_client = SSHClient(env_path=env_path)
    
    print(f"\n正在连接到服务器: {ssh_client.host}")
    
    if not ssh_client.connect():
        print("错误: 无法连接到服务器!")
        return False
    
    print("连接成功!")
    
    crontab_manager = CrontabManager(ssh_client)
    
    test_tasks = [
        {
            "user": "ubuntu",
            "schedule": "* * * * *",
            "command": "echo '每分钟任务执行' >> /tmp/cron_test.log 2>&1",
            "description": "每分钟执行"
        },
        {
            "user": "ubuntu",
            "schedule": "*/5 * * * *",
            "command": "echo '每5分钟任务执行' >> /tmp/cron_test.log 2>&1",
            "description": "每5分钟执行"
        },
        {
            "user": "root",
            "schedule": "0 * * * *",
            "command": "echo '每小时任务执行' >> /tmp/cron_test_root.log 2>&1",
            "description": "每小时执行"
        },
        {
            "user": "ubuntu",
            "schedule": "@daily",
            "command": "echo '每日任务执行' >> /tmp/cron_daily.log 2>&1",
            "description": "每天执行 (@daily)"
        }
    ]
    
    print("\n正在添加测试定时任务...")
    for task in test_tasks:
        print(f"\n  添加任务: {task['description']}")
        print(f"    用户: {task['user']}")
        print(f"    调度: {task['schedule']}")
        print(f"    命令: {task['command']}")
        
        success = crontab_manager.add_task(
            task['user'],
            task['schedule'],
            task['command']
        )
        
        if success:
            print(f"    状态: 成功")
        else:
            print(f"    状态: 失败 (可能需要更高权限或用户不存在)")
    
    print("\n" + "=" * 60)
    print("  手动产生失败日志")
    print("=" * 60)
    
    timestamp = datetime.now().strftime("%b %d %H:%M:%S")
    
    fake_logs = [
        f"{timestamp} server1 CRON[12345]: (ubuntu) CMD (echo '每分钟任务执行' >> /tmp/cron_test.log 2>&1)",
        f"{timestamp} server1 CRON[12346]: (ubuntu) ERROR (failed to execute command)",
        f"{timestamp} server1 CRON[12347]: (ubuntu) FAILED (exit status 1)",
    ]
    
    print("\n正在模拟失败日志到syslog...")
    
    for log in fake_logs:
        exit_code, _, error = ssh_client.execute_command(
            f"sudo logger -t CRON -p cron.err '{log}'"
        )
        if exit_code == 0:
            print(f"  已写入: {log}")
        else:
            print(f"  写入失败: {error}")
    
    echo_logs = [
        f"{timestamp} server1 CRON[12348]: (ubuntu) CMD (echo '每分钟任务执行' >> /tmp/cron_test.log 2>&1)",
        f"{timestamp} server1 CRON[12349]: (root) CMD (echo '每小时任务执行' >> /tmp/cron_test_root.log 2>&1)",
    ]
    
    print("\n正在模拟成功执行日志...")
    for log in echo_logs:
        exit_code, _, error = ssh_client.execute_command(
            f"sudo logger -t CRON -p cron.info '{log}'"
        )
        if exit_code == 0:
            print(f"  已写入: {log}")
        else:
            print(f"  写入失败: {error}")
    
    print("\n" + "=" * 60)
    print("  查看当前crontab内容")
    print("=" * 60)
    
    exit_code, output, error = ssh_client.execute_command("crontab -l 2>/dev/null || echo '无用户crontab'")
    print(f"\n当前用户crontab:\n{output}")
    
    exit_code, output, error = ssh_client.execute_command("sudo crontab -l 2>/dev/null || echo '无root crontab'")
    print(f"\nroot用户crontab:\n{output}")
    
    ssh_client.disconnect()
    
    print("\n" + "=" * 60)
    print("  测试任务设置完成!")
    print("=" * 60)
    print("\n已创建的测试任务:")
    for task in test_tasks:
        print(f"  - {task['description']}: {task['schedule']} ({task['user']})")
    
    print("\n已模拟:")
    print("  - 1个失败的任务执行日志")
    print("  - 2个成功的任务执行日志")
    
    print("\n现在可以运行 main.py 来查看 GUI 界面了!")
    print("=" * 60)
    
    return True


if __name__ == "__main__":
    setup_test_tasks()
