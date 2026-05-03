#!/usr/bin/env python3
import sys
import os
import re

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))

from src.ssh_client import SSHClient


def check_error_logs():
    print("=" * 80)
    print("检查ERROR日志解析")
    print("=" * 80)
    
    env_path = os.path.join(os.path.dirname(os.path.abspath(__file__)), ".env")
    ssh_client = SSHClient(env_path=env_path)
    
    if not ssh_client.connect():
        print("连接失败!")
        return
    
    print("\n1. 查找所有ERROR/FAILED日志:")
    print("-" * 80)
    
    exit_code, content, _ = ssh_client.execute_command(
        "grep -iE 'ERROR|FAILED' /var/log/syslog | tail -n 20"
    )
    
    if exit_code == 0 and content:
        for i, line in enumerate(content.strip().split('\n'), 1):
            print(f"\n{i}. {line}")
    else:
        print("  未找到ERROR/FAILED日志，将生成一些...")
        
        test_errors = [
            "CRON[88888]: (ubuntu) ERROR (failed to execute command)",
            "CRON[88887]: (ubuntu) FAILED (exit status 1)",
        ]
        
        for err in test_errors:
            ssh_client.execute_command(f"logger -t CRON -p cron.err '{err}'")
        
        print("  已写入测试ERROR日志")
        
        exit_code, content, _ = ssh_client.execute_command(
            "grep -iE '8888[7-8]|ERROR|FAILED' /var/log/syslog | tail -n 10"
        )
        
        if exit_code == 0 and content:
            for i, line in enumerate(content.strip().split('\n'), 1):
                print(f"\n{i}. {line}")
    
    print("\n" + "=" * 80)
    print("2. 测试正则表达式匹配:")
    print("-" * 80)
    
    test_lines = [
        "2026-05-03T13:38:01.339430+08:00 localhost CRON: May 03 13:38:00 server1 CRON[12346]: (ubuntu) ERROR (failed to execute command)",
        "2026-05-03T13:38:01.712622+08:00 localhost CRON: May 03 13:38:00 server1 CRON[12347]: (ubuntu) FAILED (exit status 1)",
        "2026-05-03T16:30:01.123456+08:00 localhost CRON[99999]: (ubuntu) CMD (echo 'test' >> /tmp/test.log)",
    ]
    
    error_pattern = re.compile(
        r'^(\d{4}-\d{2}-\d{2}T\d{2}:\d{2}:\d+[.,]?\d*[+-]?\d*:?\d*)\s+\S+\s+CRON(\[\d+\])?:\s+.*?\((\w+)\)\s+(ERROR|FAILED)\s+.*$',
        re.IGNORECASE
    )
    
    error_pattern_v2 = re.compile(
        r'^(\d{4}-\d{2}-\d{2}T\d{2}:\d{2}:\d+[.,]?\d*[+-]?\d*:?\d*)\s+\S+\s+CRON\[\d+\]:\s+\((\w+)\)\s+(ERROR|FAILED)\s+',
        re.IGNORECASE
    )
    
    nested_error_pattern = re.compile(
        r'^(\d{4}-\d{2}-\d{2}T\d{2}:\d{2}:\d+[.,]?\d*[+-]?\d*:?\d*)\s+\S+\s+CRON.*?\((\w+)\)\s+(ERROR|FAILED)\s+',
        re.IGNORECASE
    )
    
    for i, line in enumerate(test_lines, 1):
        print(f"\n测试行 {i}: {line[:80]}...")
        
        match1 = error_pattern.match(line)
        match2 = error_pattern_v2.match(line)
        match3 = nested_error_pattern.search(line)
        
        if match1:
            print(f"  正则1匹配成功: timestamp={match1.group(1)}, user={match1.group(3)}, error={match1.group(4)}")
        else:
            print("  正则1匹配失败")
        
        if match2:
            print(f"  正则2匹配成功: timestamp={match2.group(1)}, user={match2.group(2)}, error={match2.group(3)}")
        else:
            print("  正则2匹配失败")
        
        if match3:
            print(f"  正则3(搜索)匹配成功: timestamp={match3.group(1)}, user={match3.group(2)}, error={match3.group(3)}")
        else:
            print("  正则3匹配失败")
    
    ssh_client.disconnect()
    
    print("\n" + "=" * 80)
    print("检查完成")
    print("=" * 80)


if __name__ == "__main__":
    check_error_logs()
