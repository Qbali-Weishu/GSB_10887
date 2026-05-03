#!/usr/bin/env python3
import sys
import os

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))

from src.ssh_client import SSHClient


def check_log_formats():
    print("=" * 60)
    print("检查服务器日志格式")
    print("=" * 60)
    
    env_path = os.path.join(os.path.dirname(os.path.abspath(__file__)), ".env")
    ssh_client = SSHClient(env_path=env_path)
    
    print(f"\n连接到服务器: {ssh_client.host}")
    
    if not ssh_client.connect():
        print("连接失败!")
        return
    
    log_sources = [
        "/var/log/syslog",
        "/var/log/cron",
        "/var/log/messages",
    ]
    
    for log_file in log_sources:
        print(f"\n{'='*60}")
        print(f"检查文件: {log_file}")
        print("=" * 60)
        
        exit_code, exists, _ = ssh_client.execute_command(f"ls -la {log_file} 2>/dev/null || echo 'NOT_EXIST'")
        if exists.strip() == "NOT_EXIST":
            print(f"  文件不存在")
            continue
        
        print(f"  文件信息: {exists.strip()}")
        
        exit_code, content, _ = ssh_client.execute_command(
            f"grep -i 'cron' {log_file} | tail -n 20 2>/dev/null || echo 'NO_CRON_LOGS'"
        )
        
        if content.strip() == "NO_CRON_LOGS":
            print(f"  未找到cron相关日志")
            continue
        
        print(f"\n  最近20条cron相关日志:")
        lines = content.strip().split('\n')
        for i, line in enumerate(lines[-20:], 1):
            print(f"    {i}. {line[:100]}")
    
    print("\n" + "=" * 60)
    print("检查logger生成的消息格式")
    print("=" * 60)
    
    test_msg = "TEST_CRON_LOG: May 03 13:38:00 server1 CRON[12345]: (ubuntu) CMD (echo 'test')"
    ssh_client.execute_command(f"logger -t CRON -p cron.info '{test_msg}'")
    
    exit_code, content, _ = ssh_client.execute_command(
        f"grep 'TEST_CRON_LOG' /var/log/syslog 2>/dev/null || grep 'TEST_CRON_LOG' /var/log/cron 2>/dev/null || echo 'NOT_FOUND'"
    )
    
    print(f"\n  测试消息写入结果: {content.strip()}")
    
    ssh_client.disconnect()
    
    print("\n" + "=" * 60)
    print("检查完成")
    print("=" * 60)


if __name__ == "__main__":
    check_log_formats()
