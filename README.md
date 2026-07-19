# AI-Powered SRE Incident Simulator

A CLI-based chaos engineering platform that provisions a remote Ubuntu EC2 instance,
injects realistic infrastructure failures, and trains you to investigate and resolve
them exactly like a real on-call SRE — without touching your local machine.

---

## How It Works

1. Run `python3 sre.py` on your local machine
2. A fresh Ubuntu EC2 instance (t3.micro) is automatically provisioned on AWS
3. Docker, Nginx, and a Flask web application are installed on that remote server
4. Amazon Nova (AWS Bedrock) analyzes the live infrastructure state and selects a realistic failure
5. You receive only a generic alert message — just like a real on-call page
6. SSH into the EC2 server and investigate using real Linux and Docker commands
7. Use `run <cmd>` in the simulator to capture command outputs for AI-contextual hints
8. The AI Mentor reasons from your actual investigation evidence to guide you
9. Once you fix it yourself, type `resolved` — the simulator verifies the full stack
10. A professional RCA report is generated and saved locally
11. The EC2 instance is automatically terminated — your local machine is never touched

---

## Prerequisites

- Python 3.11+
- AWS account with EC2, key pair, security group, and Bedrock (Nova Lite) permissions
- AWS credentials configured: `aws configure`

## Installation

```bash
git clone <repo-url>
cd AI-SRE-Incident-Simulator
pip install -r requirements.txt
```

## Running

```bash
python3 sre.py
```

No sudo required on your local machine.

---

## Simulator Commands

| Command       | What it does                                                      |
|---------------|-------------------------------------------------------------------|
| `run <cmd>`   | Runs a command on the EC2 server, shows output, logs for AI context |
| `hint`        | Get a progressive Socratic hint (3 levels, uses your command evidence) |
| `resolved`    | Full stack verification — checks HTTP, containers, and network    |
| `quit`        | Exit and auto-terminate the EC2 instance                          |

### The `run` command — Key Feature

Instead of just SSHing in, use `run` for commands you want the AI to reason from:

```
sre> run docker ps
sre> run docker logs sre_nginx
sre> run sudo iptables -L -n
sre> run docker network inspect sre_network
sre> hint
```

The AI Mentor sees your actual outputs and gives contextual guidance based on real evidence,
not generic hints.

---

## Available Incidents

| ID                   | Name                              | Category   | Difficulty |
|----------------------|-----------------------------------|------------|------------|
| nginx_misconfig      | Nginx Upstream Misconfiguration   | nginx      | easy       |
| docker_network_break | Docker Network Disconnected       | docker     | medium     |
| cpu_stress           | High CPU Utilization              | linux      | easy       |
| memory_stress        | Memory Exhaustion                 | linux      | medium     |
| disk_full            | Disk Space Exhaustion             | linux      | easy       |
| firewall_block       | Firewall Blocking HTTP Traffic    | networking | medium     |
| dns_spoof            | DNS Resolution Failure in Nginx   | networking | medium     |
| container_oom        | Container OOM Restart Loop        | docker     | hard       |

**Design principles:**
- No incident simply stops a container — user must diagnose and fix the real cause
- No incident permanently modifies files — all failures are injected safely and reversibly
- The user restores the infrastructure themselves — the simulator never auto-fixes it
- Verification checks the full stack (HTTP response, container health, network membership)

---

## Project Structure

```
AI-SRE-Incident-Simulator/
├── sre.py                      # Entry point
├── requirements.txt            # boto3, paramiko, requests
├── README.md
├── config/
│   └── settings.py             # AWS region, model ID, instance type, paths
├── aws/
│   └── provisioner.py          # EC2 lifecycle: AMI lookup, launch, terminate
├── remote/
│   ├── ssh_client.py           # Paramiko SSH wrapper with SFTP upload support
│   └── setup.py                # Installs Docker + uploads and starts infrastructure
├── scenarios/
│   └── registry.py             # 8 incidents with break commands and health checks
├── ai/
│   ├── chaos_engineer.py       # Calls Bedrock to select incident from live state
│   └── mentor.py               # Contextual hints from command evidence + RCA generation
├── incident_engine/
│   └── executor.py             # Injects incident via SSH, verifies resolution
├── reports/                    # RCA Markdown files saved here after each session
└── logs/
```

---

## Full Session Flow

```
python3 sre.py
    │
    ├── EC2Provisioner.provision()
    │     ├── Finds latest Ubuntu 22.04 AMI (Canonical filter)
    │     ├── Creates key pair → saves keys/sre-simulator-key.pem
    │     ├── Creates security group (ports 22 + 80)
    │     ├── Launches t3.micro, waits for running state
    │     └── Returns (public_ip, key_path)
    │
    ├── SSHClient.connect()
    │     └── Retries every 15s until SSH daemon is ready (paramiko)
    │
    ├── setup_remote_infrastructure(ssh)
    │     ├── apt-get: stress, stress-ng, curl, Docker
    │     ├── SFTP upload: app.py, Dockerfile, nginx.conf, docker-compose.yml
    │     └── sudo docker compose up -d --build
    │
    ├── get_infrastructure_state(ssh)
    │     └── Collects containers, network members, CPU%, memory%, disk%
    │
    ├── build_scenarios(ec2_ip, ssh)
    │     └── Creates 8 scenario dicts with closures for health checks
    │
    ├── ChaosEngineer.generate_incident(infra_state)
    │     ├── Sends live state + scenario list to Amazon Nova (Bedrock)
    │     └── Parses response to select incident ID → returns scenario dict
    │
    ├── IncidentExecutor.inject(incident)
    │     └── ssh.run(incident["break_cmd"]) — failure runs on remote EC2
    │
    ├── Alert + SSH command printed to user
    │
    ├── Main investigation loop:
    │     │
    │     ├── run <cmd>   → ssh.run(cmd) → print output → log {command, output}
    │     │
    │     ├── hint        → mentor.get_hint(incident, level, investigation_log)
    │     │                  AI reasons from actual command outputs in the log
    │     │                  Level 1: vague direction
    │     │                  Level 2: points to specific subsystem
    │     │                  Level 3: actionable based on evidence
    │     │
    │     ├── resolved    → executor.verify_resolution(incident)
    │     │                  Full stack check: HTTP 200 + both containers Up
    │     │                  + both on sre_network
    │     │                  On pass: generate RCA → save to reports/ → break
    │     │
    │     └── quit        → break
    │
    └── finally: ssh.disconnect() + provisioner.terminate()
          ├── EC2 terminated (instance_terminated waiter)
          ├── Security group deleted
          ├── Key pair deleted from AWS
          └── Local .pem file deleted
```

---

## AWS Costs

| Resource    | Cost           |
|-------------|----------------|
| t3.micro    | ~$0.0104/hour  |
| Typical session (30 min) | ~$0.005 |
| EBS (20GB gp3) | ~$0.001/session |
| **Per session total** | **~$0.01** |

The instance is terminated automatically at the end of every session.
