#!/usr/bin/env python3
import sys
import os

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))

from src.ssh_client import SSHClient
from src.crontab_parser import CrontabParser, CrontabTask
from src.log_analyzer import LogAnalyzer
from src.crontab_manager import CrontabManager


def test_ssh_connection():
    print("=" * 60)
    print("测试 1: SSH 连接测试")
    print("=" * 60)
    
    env_path = os.path.join(os.path.dirname(os.path.abspath(__file__)), ".env")
    ssh_client = SSHClient(env_path=env_path)
    
    print(f"\n服务器: {ssh_client.host}")
    print(f"用户名: {ssh_client.username}")
    
    if ssh_client.connect():
        print("状态: 连接成功 ✓")
        return ssh_client
    else:
        print("状态: 连接失败 ✗")
        return None


def test_crontab_parser(ssh_client):
    print("\n" + "=" * 60)
    print("测试 2: Crontab 解析器测试")
    print("=" * 60)
    
    parser = CrontabParser(ssh_client)
    tasks = parser.get_all_crontabs()
    
    print(f"\n解析到的任务数量: {len(tasks)}")
    
    if tasks:
        print("\n任务列表:")
        for i, task in enumerate(tasks, 1):
            print(f"\n  任务 {i}:")
            print(f"    用户: {task.user}")
            print(f"    调度: {task.schedule}")
            print(f"    频率: {task.frequency}")
            print(f"    命令: {task.command[:50]}{'...' if len(task.command) > 50 else ''}")
            print(f"    下次执行: {task.next_run}")
    else:
        print("\n警告: 未找到任何定时任务")
    
    return tasks


def test_log_analyzer(ssh_client, tasks):
    print("\n" + "=" * 60)
    print("测试 3: 日志分析器测试")
    print("=" * 60)
    
    log_analyzer = LogAnalyzer(ssh_client)
    analyzed_tasks = log_analyzer.analyze_cron_logs(tasks)
    
    print(f"\n分析的任务数量: {len(analyzed_tasks)}")
    
    if analyzed_tasks:
        print("\n任务状态:")
        for i, task in enumerate(analyzed_tasks, 1):
            status_color = "✓" if task.last_status == "success" else ("✗" if task.last_status == "failed" else "?")
            print(f"\n  任务 {i} [{status_color}]:")
            print(f"    用户: {task.user}")
            print(f"    命令: {task.command[:50]}{'...' if len(task.command) > 50 else ''}")
            print(f"    最后执行: {task.last_run}")
            print(f"    执行状态: {task.last_status} ({task._get_status_display()})")
    
    return analyzed_tasks


def test_crontab_manager(ssh_client):
    print("\n" + "=" * 60)
    print("测试 4: Crontab 管理器测试")
    print("=" * 60)
    
    manager = CrontabManager(ssh_client)
    
    test_exprs = [
        ("* * * * *", True),
        ("*/5 * * * *", True),
        ("0 * * * *", True),
        ("0 0 * * 0", True),
        ("@hourly", True),
        ("@daily", True),
        ("invalid", False),
        ("* * *", False),
    ]
    
    print("\n调度表达式验证测试:")
    for expr, expected in test_exprs:
        result = manager.validate_cron_expression(expr)
        status = "✓" if result == expected else "✗"
        print(f"  {status} '{expr}' -> 有效: {result} (预期: {expected})")
    
    print("\n获取当前用户crontab内容:")
    content = manager.get_user_crontab_content("ubuntu")
    if content:
        print(f"  内容长度: {len(content)} 字符")
        print(f"  行数: {len(content.splitlines())}")
    else:
        print("  无内容或读取失败")


def main():
    print("\n" + "=" * 60)
    print("  Crontab GUI 控制器 - 核心逻辑测试")
    print("=" * 60)
    
    ssh_client = test_ssh_connection()
    if not ssh_client:
        print("\n测试失败: 无法建立SSH连接")
        sys.exit(1)
    
    try:
        tasks = test_crontab_parser(ssh_client)
        analyzed_tasks = test_log_analyzer(ssh_client, tasks)
        test_crontab_manager(ssh_client)
        
        print("\n" + "=" * 60)
        print("  所有测试完成!")
        print("=" * 60)
        print("\n测试总结:")
        print("  ✓ SSH连接: 成功")
        print(f"  ✓ 解析任务数: {len(tasks)}")
        print(f"  ✓ 分析任务数: {len(analyzed_tasks)}")
        print("\n现在可以运行 'python3 main.py' 来启动GUI界面!")
        print("=" * 60)
        
    finally:
        ssh_client.disconnect()
        print("\n已断开SSH连接")


if __name__ == "__main__":
    main()
