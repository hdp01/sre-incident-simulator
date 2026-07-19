import time
import paramiko


class SSHClient:

    def __init__(self, host, username, key_path):
        self.host = host
        self.username = username
        self.key_path = key_path
        self.client = None

    def connect(self, max_retries=20, retry_delay=15):
        print("[*] Waiting for SSH to become available...")
        for attempt in range(max_retries):
            try:
                client = paramiko.SSHClient()
                client.set_missing_host_key_policy(paramiko.AutoAddPolicy())
                client.connect(
                    hostname=self.host,
                    username=self.username,
                    key_filename=self.key_path,
                    timeout=10,
                    banner_timeout=30
                )
                self.client = client
                print("[+] SSH connection established.")
                return True
            except Exception:
                if attempt < max_retries - 1:
                    time.sleep(retry_delay)
        return False

    def run(self, command):
        stdin, stdout, stderr = self.client.exec_command(command, timeout=180)
        out = stdout.read().decode("utf-8", errors="replace").strip()
        err = stderr.read().decode("utf-8", errors="replace").strip()
        exit_code = stdout.channel.recv_exit_status()
        return out, err, exit_code

    def upload_file(self, content, remote_path):
        import io
        sftp = self.client.open_sftp()
        sftp.putfo(io.BytesIO(content.encode("utf-8")), remote_path)
        sftp.close()

    def disconnect(self):
        if self.client:
            self.client.close()
