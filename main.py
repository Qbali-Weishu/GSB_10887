#!/usr/bin/env python3
import sys
import os

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))

from src.ssh_client import SSHClient
from src.main_window import run_gui


def main():
    print("=" * 60)
    print("  Crontab GUI 控制器")
    print("=" * 60)
    
    env_path = os.path.join(os.path.dirname(os.path.abspath(__file__)), ".env")
    
    print(f"\n正在加载配置文件: {env_path}")
    
    ssh_client = SSHClient(env_path=env_path)
    
    print(f"\n正在连接到服务器: {ssh_client.host}")
    print(f"用户名: {ssh_client.username}")
    
    if not ssh_client.connect():
        print("\n错误: 无法连接到服务器!")
        print("请检查 .env 文件中的连接信息是否正确。")
        sys.exit(1)
    
    print("\n连接成功! 正在启动 GUI 界面...")
    print("提示: 在 GUI 中可以查看、添加、编辑和删除定时任务。")
    print("=" * 60)
    
    try:
        run_gui(ssh_client)
    finally:
        ssh_client.disconnect()
        print("\n已断开与服务器的连接。")


if __name__ == "__main__":
    main()
