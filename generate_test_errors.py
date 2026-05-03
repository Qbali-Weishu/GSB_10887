#!/usr/bin/env python3
import sys
import os
import time

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))

from src.ssh_client import SSHClient
from src.crontab_parser import CrontabParser
from src.log_analyzer import LogAnalyzer


def generate_test_errors():
    print("=" * 80)
    print("生成测试错误日志")
    print("=" * 80)
    
    env_path = os.path.join(os.path.dirname(os.path.abspath(__file__)), ".env")
    ssh_client = SSHClient(env_path=env_path)
    
    if not ssh_client.connect():
        print("连接失败!")
        return
    
    print("\n1. 首先获取当前的任务列表:")
    print("-" * 80)
    
    parser = CrontabParser(ssh_client)
    tasks = parser.get_all_crontabs()
    
    ubuntu_tasks = [t for t in tasks if t.user == 'ubuntu']
    print(f"\n找到 {len(ubuntu_tasks)} 个 ubuntu 用户的任务:")
    for i, task in enumerate(ubuntu_tasks, 1):
        print(f"  {i}. {task.schedule} - {task.command[:60]}")
    
    if not ubuntu_tasks:
        print("没有找到 ubuntu 用户的任务!")
        ssh_client.disconnect()
        return
    
    target_task = ubuntu_tasks[0]
    print(f"\n\n2. 选择目标任务: {target_task.schedule} - {target_task.command[:60]}")
    
    print("\n\n3. 生成模拟的错误日志 (使用与任务相同的用户和相似的时间戳):")
    print("-" * 80)
    
    error_logs = [
        f"CRON[99999]: (ubuntu) CMD ({target_task.command})",
        f"CRON[99999]: (ubuntu) ERROR (failed to execute command)",
        f"CRON[99998]: (ubuntu) CMD ({target_task.command})",
        f"CRON[99998]: (ubuntu) FAILED (exit status 1)",
    ]
    
    for log in error_logs:
        ssh_client.execute_command(f"logger -t CRON -p cron.err '{log}'")
        print(f"  写入: {log}")
        time.sleep(0.2)
    
    print("\n\n4. 等待日志写入...")
    time.sleep(1)
    
    print("\n\n5. 验证日志已写入:")
    print("-" * 80)
    
    exit_code, content, _ = ssh_client.execute_command(
        "grep -iE '9999[8-9]|ERROR|FAILED' /var/log/syslog | tail -n 10"
    )
    
    if exit_code == 0 and content:
        for i, line in enumerate(content.strip().split('\n'), 1):
            print(f"\n{i}. {line}")
    
    print("\n\n6. 测试日志分析器:")
    print("-" * 80)
    
    log_analyzer = LogAnalyzer(ssh_client)
    analyzed_tasks = log_analyzer.analyze_cron_logs(tasks)
    
    analyzed_ubuntu_tasks = [t for t in analyzed_tasks if t.user == 'ubuntu']
    for i, task in enumerate(analyzed_ubuntu_tasks, 1):
        status_color = "✓ 成功" if task.last_status == "success" else ("✗ 失败" if task.last_status == "failed" else "? 未知")
        print(f"\n  任务 {i}: {task.schedule}")
        print(f"    命令: {task.command[:80]}")
        print(f"    最后执行: {task.last_run}")
        print(f"    状态: {status_color} ({task.last_status})")
    
    ssh_client.disconnect()
    
    print("\n" + "=" * 80)
    print("测试完成")
    print("=" * 80)


if __name__ == "__main__":
    generate_test_errors()
