import time
import requests


def get_infrastructure_state(ssh):
    state = {}

    out, _, _ = ssh.run("sudo docker ps --format '{{.Names}}\t{{.Status}}\t{{.Ports}}'")
    containers = []
    for line in out.split("\n"):
        if line.strip():
            parts = line.split("\t")
            containers.append({
                "name": parts[0] if len(parts) > 0 else "",
                "status": parts[1] if len(parts) > 1 else "",
                "ports": parts[2] if len(parts) > 2 else ""
            })
    state["containers"] = containers

    out, _, _ = ssh.run("sudo docker network inspect sre_network --format '{{range .Containers}}{{.Name}} {{end}}' 2>/dev/null")
    state["network_members"] = out.strip().split() if out.strip() else []

    out, _, _ = ssh.run("vmstat 1 2 | tail -1 | awk '{print 100-$15}'")
    try:
        state["cpu_percent"] = float(out.strip())
    except Exception:
        state["cpu_percent"] = 0

    out, _, _ = ssh.run("free | awk '/^Mem:/{printf \"%.1f\", ($3/$2)*100}'")
    try:
        state["memory_percent"] = float(out.strip())
    except Exception:
        state["memory_percent"] = 0

    out, _, _ = ssh.run("df /tmp | awk 'NR==2{print $5}' | tr -d '%'")
    try:
        state["disk_percent"] = int(out.strip())
    except Exception:
        state["disk_percent"] = 0

    return state


def make_full_stack_http_check(ec2_ip, ssh):
    def check():
        try:
            r = requests.get(f"http://{ec2_ip}", timeout=5)
            if r.status_code != 200:
                return False
        except Exception:
            return False

        out, _, _ = ssh.run("sudo docker ps --format '{{.Names}} {{.Status}}'")
        lines = out.splitlines()
        nginx_up = any("sre_nginx" in l and "Up" in l for l in lines)
        app_up = any("sre_app" in l and "Up" in l for l in lines)
        if not nginx_up or not app_up:
            return False

        out, _, _ = ssh.run("sudo docker network inspect sre_network --format '{{range .Containers}}{{.Name}} {{end}}' 2>/dev/null")
        if "sre_app" not in out or "sre_nginx" not in out:
            return False

        return True
    return check


def make_cpu_check(ssh):
    def check():
        out, _, _ = ssh.run("vmstat 1 2 | tail -1 | awk '{print 100-$15}'")
        try:
            return float(out.strip()) < 75
        except Exception:
            return False
    return check


def make_memory_check(ssh):
    def check():
        out, _, _ = ssh.run("free | awk '/^Mem:/{printf \"%.1f\", ($3/$2)*100}'")
        try:
            return float(out.strip()) < 80
        except Exception:
            return False
    return check


def make_disk_check(ssh):
    def check():
        out, _, _ = ssh.run("df /tmp | awk 'NR==2{print $5}' | tr -d '%'")
        try:
            return int(out.strip()) < 85
        except Exception:
            return False
    return check


def make_container_stable_check(ec2_ip, ssh):
    def check():
        try:
            r = requests.get(f"http://{ec2_ip}", timeout=5)
            if r.status_code != 200:
                return False
        except Exception:
            return False

        time.sleep(4)

        out, _, _ = ssh.run("sudo docker inspect sre_app --format '{{.State.Status}}'")
        return out.strip() == "running"
    return check


def build_scenarios(ec2_ip, ssh):
    http_check        = make_full_stack_http_check(ec2_ip, ssh)
    cpu_check         = make_cpu_check(ssh)
    memory_check      = make_memory_check(ssh)
    disk_check        = make_disk_check(ssh)
    container_check   = make_container_stable_check(ec2_ip, ssh)

    return {
        "nginx_misconfig": {
            "id": "nginx_misconfig",
            "name": "Nginx Upstream Misconfiguration",
            "alert": "502 Bad Gateway — Nginx cannot reach the backend service.",
            "symptom": "All HTTP requests return 502. Nginx is running but its upstream port is wrong.",
            "break_cmd": (
                "sudo docker exec sre_nginx sh -c "
                "\"sed -i 's/server app:5000/server app:9999/' /etc/nginx/nginx.conf\" "
                "&& sudo docker exec sre_nginx nginx -s reload"
            ),
            "difficulty": "easy",
            "category": "nginx",
            "health_check": http_check,
        },
        "docker_network_break": {
            "id": "docker_network_break",
            "name": "Docker Network Disconnected",
            "alert": "502 Bad Gateway — Backend container is unreachable over the Docker network.",
            "symptom": "Nginx is running but cannot reach the application container. The Docker bridge network is broken.",
            "break_cmd": "sudo docker network disconnect sre_network sre_app",
            "difficulty": "medium",
            "category": "docker",
            "health_check": http_check,
        },
        "cpu_stress": {
            "id": "cpu_stress",
            "name": "High CPU Utilization",
            "alert": "CRITICAL — CPU usage is at 100%. Server performance is severely degraded.",
            "symptom": "A runaway process is consuming all CPU cores. The server is unresponsive.",
            "break_cmd": (
                "nohup sudo stress --cpu $(nproc) --timeout 300 > /dev/null 2>&1 & "
                "echo $! | sudo tee /tmp/sre_cpu.pid"
            ),
            "difficulty": "easy",
            "category": "linux",
            "health_check": cpu_check,
        },
        "memory_stress": {
            "id": "memory_stress",
            "name": "Memory Exhaustion",
            "alert": "CRITICAL — Memory usage is critically high. OOM risk is imminent.",
            "symptom": "System memory is nearly exhausted. Processes are being starved of RAM.",
            "break_cmd": (
                "TOTAL=$(free -m | awk '/^Mem:/{print $2}'); "
                "MB=$(( TOTAL * 80 / 100 )); "
                "nohup sudo stress-ng --vm 1 --vm-bytes ${MB}M --timeout 300s > /dev/null 2>&1 & "
                "echo $! | sudo tee /tmp/sre_mem.pid"
            ),
            "difficulty": "medium",
            "category": "linux",
            "health_check": memory_check,
        },
        "disk_full": {
            "id": "disk_full",
            "name": "Disk Space Exhaustion",
            "alert": "CRITICAL — Disk is full. All write operations are failing.",
            "symptom": "The filesystem is at 100% capacity. No new data can be written to the server.",
            "break_cmd": (
                "AVAIL=$(df /tmp | awk 'NR==2{print $4}'); "
                "FILL=$(( AVAIL * 90 / 100 )); "
                "sudo dd if=/dev/zero of=/tmp/sre_disk_fill bs=1K count=${FILL} 2>/dev/null"
            ),
            "difficulty": "easy",
            "category": "linux",
            "health_check": disk_check,
        },
        "firewall_block": {
            "id": "firewall_block",
            "name": "Firewall Blocking HTTP Traffic",
            "alert": "Connection Refused — Port 80 is unreachable from all clients.",
            "symptom": "All incoming HTTP traffic on port 80 is being silently dropped by an iptables rule.",
            "break_cmd": "sudo iptables -I INPUT 1 -p tcp --dport 80 -j DROP",
            "difficulty": "medium",
            "category": "networking",
            "health_check": http_check,
        },
        "dns_spoof": {
            "id": "dns_spoof",
            "name": "DNS Resolution Failure in Nginx Container",
            "alert": "502 Bad Gateway — Nginx cannot resolve the backend hostname.",
            "symptom": "Nginx fails to resolve the 'app' hostname. A bad DNS entry has been injected into the container.",
            "break_cmd": (
                "sudo docker exec sre_nginx sh -c "
                "\"echo '1.2.3.4 app' >> /etc/hosts\""
            ),
            "difficulty": "medium",
            "category": "networking",
            "health_check": http_check,
        },
        "container_oom": {
            "id": "container_oom",
            "name": "Container OOM Restart Loop",
            "alert": "Service Unstable — Application container is crash-looping due to memory limit.",
            "symptom": "The sre_app container keeps getting OOM-killed and restarting. Memory limit is set too low.",
            "break_cmd": (
                "sudo docker update --memory 10m --memory-swap 10m sre_app "
                "&& sudo docker restart sre_app"
            ),
            "difficulty": "hard",
            "category": "docker",
            "health_check": container_check,
        },
    }
