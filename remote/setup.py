APP_PY = """from flask import Flask, jsonify

app = Flask(__name__)

@app.route("/")
def home():
    return jsonify({"status": "ok", "message": "SRE Training Application"})

@app.route("/health")
def health():
    return jsonify({"status": "healthy"})

if __name__ == "__main__":
    app.run(host="0.0.0.0", port=5000)
"""

DOCKERFILE = """FROM python:3.11-slim
WORKDIR /app
RUN pip install flask
COPY app.py .
EXPOSE 5000
CMD ["python", "app.py"]
"""

NGINX_CONF = """events {
    worker_connections 1024;
}

http {
    upstream app_backend {
        server app:5000;
    }

    server {
        listen 80;

        location / {
            proxy_pass http://app_backend;
            proxy_set_header Host $host;
            proxy_set_header X-Real-IP $remote_addr;
            proxy_connect_timeout 5s;
            proxy_read_timeout 10s;
        }
    }
}
"""

COMPOSE_YML = """version: "3.8"

services:
  app:
    build: ./app
    container_name: sre_app
    networks:
      - sre_network
    restart: unless-stopped

  nginx:
    image: nginx:alpine
    container_name: sre_nginx
    ports:
      - "80:80"
    volumes:
      - ./nginx/nginx.conf:/etc/nginx/nginx.conf:ro
    depends_on:
      - app
    networks:
      - sre_network
    restart: unless-stopped

networks:
  sre_network:
    name: sre_network
    driver: bridge
"""

INFRA_DIR = "/home/ubuntu/sre_infra"


def setup_remote_infrastructure(ssh):
    print("[*] Installing Docker and tools (this takes 1-2 minutes)...")

    steps = [
        "sudo apt-get update -y",
        "sudo apt-get install -y stress stress-ng curl",
        "curl -fsSL https://get.docker.com | sudo sh",
        f"mkdir -p {INFRA_DIR}/app {INFRA_DIR}/nginx",
    ]
    for cmd in steps:
        ssh.run(cmd)

    print("[*] Uploading infrastructure files...")
    ssh.upload_file(APP_PY,      f"{INFRA_DIR}/app/app.py")
    ssh.upload_file(DOCKERFILE,  f"{INFRA_DIR}/app/Dockerfile")
    ssh.upload_file(NGINX_CONF,  f"{INFRA_DIR}/nginx/nginx.conf")
    ssh.upload_file(COMPOSE_YML, f"{INFRA_DIR}/docker-compose.yml")

    print("[*] Starting Docker infrastructure...")
    ssh.run(f"cd {INFRA_DIR} && sudo docker compose up -d --build")

    import time
    time.sleep(8)
    print("[+] Infrastructure is ready on the remote server.\n")
