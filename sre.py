#!/usr/bin/env python3
import os
import sys
import datetime
from pathlib import Path

from config.settings import REPORTS_DIR, EC2_USER
from aws.provisioner import EC2Provisioner
from remote.ssh_client import SSHClient
from remote.setup import setup_remote_infrastructure
from scenarios.registry import get_infrastructure_state, build_scenarios
from ai.chaos_engineer import ChaosEngineer
from ai.mentor import Mentor
from incident_engine.executor import IncidentExecutor


def print_banner():
    print("""
╔══════════════════════════════════════════════════════════════╗
║          AI-POWERED SRE INCIDENT SIMULATOR                   ║
║          On-Call Training Platform — Remote EC2 Mode         ║
╚══════════════════════════════════════════════════════════════╝
    """)


def print_alert(message, ec2_ip, key_path):
    width = 64
    ssh_cmd = f"ssh -i {key_path} {EC2_USER}@{ec2_ip}"
    print("\n┌" + "─" * width + "┐")
    print("│  🚨  PRODUCTION ALERT" + " " * (width - 22) + "│")
    print("│" + "─" * width + "│")
    print(f"│  {message:<{width - 3}}│")
    print("│" + " " * width + "│")
    print(f"│  {'SSH into the server to investigate:':<{width - 3}}│")
    print(f"│  {ssh_cmd:<{width - 3}}│")
    print("└" + "─" * width + "┘\n")


def print_commands():
    print("Simulator commands:")
    print("  run <cmd>  → Run a command on the remote server (captured for AI context)")
    print("  hint       → Get a progressive hint from your AI mentor")
    print("  resolved   → Check if the full stack is healthy (status check only)")
    print("  explain    → You fixed it — describe what you did and generate the RCA")
    print("  quit       → Exit and terminate the EC2 instance")
    print()
    print("Tip: Use 'run <cmd>' so hints are based on real evidence.")
    print("     Use 'explain' once fixed — the RCA is built from your description.")
    print()


def collect_explanation():
    print("\n" + "─" * 60)
    print("Describe what you found and what you did to fix it.")
    print("Press Enter twice when done.")
    print("─" * 60 + "\n")

    lines = []
    empty_count = 0
    while True:
        try:
            line = input()
            if line == "":
                empty_count += 1
                if empty_count >= 2:
                    break
                lines.append(line)
            else:
                empty_count = 0
                lines.append(line)
        except (KeyboardInterrupt, EOFError):
            break

    return "\n".join(lines).strip()


def save_rca_report(rca_text, incident_id):
    Path(REPORTS_DIR).mkdir(exist_ok=True)
    timestamp = datetime.datetime.now().strftime("%Y%m%d_%H%M%S")
    filename = f"RCA_{incident_id}_{timestamp}.md"
    filepath = os.path.join(REPORTS_DIR, filename)
    with open(filepath, "w") as f:
        f.write(rca_text)
    return filepath


def run_session():
    print_banner()

    provisioner = EC2Provisioner()
    ssh = None

    try:
        ec2_ip, key_path = provisioner.provision()

        ssh = SSHClient(ec2_ip, EC2_USER, key_path)
        if not ssh.connect():
            print("[!] Could not establish SSH connection. Terminating.")
            sys.exit(1)

        setup_remote_infrastructure(ssh)

        print("[*] Collecting live infrastructure state...")
        infra_state = get_infrastructure_state(ssh)
        scenarios = build_scenarios(ec2_ip, ssh)

        print("[*] AI Chaos Engineer is analyzing your infrastructure...")
        chaos_engineer = ChaosEngineer(scenarios)
        incident = chaos_engineer.generate_incident(infra_state)
        print(f"[+] Incident selected: {incident['name']}")

        executor = IncidentExecutor(ssh)
        executor.inject(incident)

        mentor = Mentor()
        start_time = datetime.datetime.now()
        investigation_log = []
        hint_level = 0

        print_alert(incident["alert"], ec2_ip, key_path)
        print_commands()

        while True:
            try:
                user_input = input("sre> ").strip()
            except (KeyboardInterrupt, EOFError):
                print("\n[*] Exiting...")
                break

            if not user_input:
                continue

            lower_input = user_input.lower()

            if lower_input == "quit":
                print("\n[*] Session ended. Keep practicing!")
                break

            elif lower_input.startswith("run "):
                remote_cmd = user_input[4:].strip()
                if not remote_cmd:
                    print("[!] Usage: run <command>\n")
                    continue

                print(f"\n[ubuntu@{ec2_ip}]$ {remote_cmd}")
                print("─" * 50)
                out, err, _ = ssh.run(remote_cmd)
                output = out if out else err if err else "(no output)"
                print(output)
                print()

                investigation_log.append({
                    "timestamp": datetime.datetime.now().isoformat(),
                    "type": "remote_cmd",
                    "command": remote_cmd,
                    "output": output
                })

            elif lower_input == "hint":
                hint_level = min(hint_level + 1, 3)
                print(f"\n[AI Mentor — Hint Level {hint_level}/3]")
                print("─" * 50)
                print(mentor.get_hint(incident, hint_level, investigation_log))
                print()

                investigation_log.append({
                    "timestamp": datetime.datetime.now().isoformat(),
                    "type": "simulator_cmd",
                    "input": f"hint (level {hint_level})"
                })

            elif lower_input == "resolved":
                print("[*] Running full stack health check...")
                ok, details = executor.verify_resolution(incident)
                if ok:
                    print("\n[+] All checks passed — the stack looks healthy.")
                    print("[+] When you are ready to document your fix, type: explain\n")
                else:
                    print("\n[!] The incident is not fully resolved yet.")
                    print("[!] Failing checks:")
                    for d in details:
                        print(f"    • {d}")
                    print("\n[!] Keep investigating and try 'resolved' again once fixed.\n")

                investigation_log.append({
                    "timestamp": datetime.datetime.now().isoformat(),
                    "type": "simulator_cmd",
                    "input": f"resolved (health check: {'passed' if ok else 'failed'})"
                })

            elif lower_input == "explain":
                print("[*] Running full stack health check before accepting explanation...")
                ok, details = executor.verify_resolution(incident)

                if not ok:
                    print("\n[!] The stack is not healthy yet — please fix the issue first.")
                    print("[!] Failing checks:")
                    for d in details:
                        print(f"    • {d}")
                    print("\n[!] Fix the issue, then type 'explain' again.\n")

                    investigation_log.append({
                        "timestamp": datetime.datetime.now().isoformat(),
                        "type": "simulator_cmd",
                        "input": "explain (blocked — health check failed)"
                    })
                    continue

                user_explanation = collect_explanation()

                if not user_explanation:
                    print("\n[!] No explanation provided. Please describe what you did.\n")
                    continue

                investigation_log.append({
                    "timestamp": datetime.datetime.now().isoformat(),
                    "type": "fix_explanation",
                    "input": "explain",
                    "explanation": user_explanation
                })

                end_time = datetime.datetime.now()
                duration = int((end_time - start_time).total_seconds())
                minutes = duration // 60
                seconds = duration % 60

                print(f"\n[+] Fix verified and explanation recorded.")
                print(f"[+] Resolution time : {minutes}m {seconds}s")
                print(f"[+] Hints used      : {hint_level}/3")
                print("\n[*] Generating Root Cause Analysis from your investigation...\n")

                rca = mentor.generate_rca(
                    incident=incident,
                    investigation_log=investigation_log,
                    duration_seconds=duration,
                    hints_used=hint_level,
                    user_explanation=user_explanation
                )
                print(rca)

                report_path = save_rca_report(rca, incident["id"])
                print(f"\n[+] RCA saved to: {report_path}")
                break

            else:
                print(f"[!] Unknown command: '{user_input}'")
                print("[!] Valid commands: run <cmd>, hint, resolved, explain, quit\n")

    finally:
        if ssh:
            ssh.disconnect()
        provisioner.terminate()


if __name__ == "__main__":
    run_session()
