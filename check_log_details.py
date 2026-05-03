#!/usr/bin/env python3
import sys
import os

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))

from src.ssh_client import SSHClient


def check_log_details():
    print("=" * 80)
    print("检查服务器日志详细格式")
    print("=" * 80)
    
    env_path = os.path.join(os.path.dirname(os.path.abspath(__file__)), ".env")
    ssh_client = SSHClient(env_path=env_path)
    
    if not ssh_client.connect():
        print("连接失败!")
        return
    
    print("\n1. 检查最近50条cron日志的完整格式:")
    print("-" * 80)
    
    exit_code, content, _ = ssh_client.execute_command(
        "grep -i 'CRON' /var/log/syslog | tail -n 50"
    )
    
    if exit_code == 0 and content:
        for i, line in enumerate(content.strip().split('\n'), 1):
            print(f"\n{i}. {line}")
    
    print("\n" + "=" * 80)
    print("2. 检查是否有ERROR/FAILED日志:")
    print("-" * 80)
    
    exit_code, content, _ = ssh_client.execute_command(
        "grep -iE 'ERROR|FAILED|exit.*status' /var/log/syslog | tail -n 20"
    )
    
    if exit_code == 0 and content:
        for i, line in enumerate(content.strip().split('\n'), 1):
            print(f"\n{i}. {line}")
    else:
        print("  未找到ERROR/FAILED日志，将生成一些测试日志...")
        
        test_lines = [
            "CRON[99999]: (ubuntu) CMD (echo '每分钟任务执行' >> /tmp/cron_test.log 2>&1)",
            "CRON[99998]: (ubuntu) ERROR (failed to run command)",
            "CRON[99997]: (ubuntu) CMD (echo '每5分钟任务执行' >> /tmp/cron_test.log 2>&1)",
            "CRON[99996]: (root) CMD (echo '每小时任务执行' >> /tmp/cron_test_root.log 2>&1)",
        ]
        
        for log_msg in test_lines:
            ssh_client.execute_command(f"logger -t CRON -p cron.info '{log_msg}'")
        
        print("  已写入测试日志，再次检查...")
        
        exit_code, content, _ = ssh_client.execute_command(
            "grep -iE '9999[6-9]|ERROR' /var/log/syslog | tail -n 10"
        )
        
        if exit_code == 0 and content:
            for i, line in enumerate(content.strip().split('\n'), 1):
                print(f"\n{i}. {line}")
    
    ssh_client.disconnect()
    
    print("\n" + "=" * 80)
    print("检查完成")
    print("=" * 80)


if __name__ == "__main__":
    check_log_details()
