import paramiko
from typing import Optional, Tuple
import os
from dotenv import load_dotenv


class SSHClient:
    def __init__(self, env_path: str = ".env"):
        self.env_path = env_path
        self.host: Optional[str] = None
        self.username: Optional[str] = None
        self.password: Optional[str] = None
        self.client: Optional[paramiko.SSHClient] = None
        self._load_env()

    def _load_env(self) -> None:
        load_dotenv(self.env_path)
        self.host = os.getenv("host")
        self.username = os.getenv("username")
        self.password = os.getenv("password")

    def connect(self) -> bool:
        try:
            self.client = paramiko.SSHClient()
            self.client.set_missing_host_key_policy(paramiko.AutoAddPolicy())
            self.client.connect(
                hostname=self.host,
                username=self.username,
                password=self.password,
                timeout=10
            )
            return True
        except Exception as e:
            print(f"SSH连接失败: {e}")
            return False

    def disconnect(self) -> None:
        if self.client:
            self.client.close()
            self.client = None

    def execute_command(self, command: str) -> Tuple[int, str, str]:
        if not self.client:
            if not self.connect():
                return -1, "", "未连接到服务器"
        
        stdin, stdout, stderr = self.client.exec_command(command)
        exit_code = stdout.channel.recv_exit_status()
        output = stdout.read().decode('utf-8', errors='ignore')
        error = stderr.read().decode('utf-8', errors='ignore')
        return exit_code, output, error

    def read_file(self, remote_path: str) -> Optional[str]:
        _, output, error = self.execute_command(f"cat {remote_path}")
        if error and not output:
            return None
        return output

    def write_file(self, remote_path: str, content: str) -> bool:
        exit_code, _, error = self.execute_command(
            f"cat > {remote_path} << 'EOF'\n{content}\nEOF"
        )
        return exit_code == 0

    def is_connected(self) -> bool:
        return self.client is not None and self.client.get_transport() is not None and self.client.get_transport().is_active()
