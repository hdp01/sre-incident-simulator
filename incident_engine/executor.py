import time


class IncidentExecutor:

    def __init__(self, ssh):
        self.ssh = ssh

    def inject(self, incident):
        print(f"[*] Injecting incident: {incident['name']}")
        self.ssh.run(incident["break_cmd"])
        time.sleep(3)
        print("[+] Incident injected.\n")

    def verify_resolution(self, incident):
        result = incident["health_check"]()
        if not result:
            details = self._get_failure_details()
            return False, details
        return True, "All checks passed."

    def _get_failure_details(self):
        checks = []

        out, _, _ = self.ssh.run(
            "sudo docker ps --format '{{.Names}} {{.Status}}'"
        )
        lines = out.splitlines()
        nginx_up = any("sre_nginx" in l and "Up" in l for l in lines)
        app_up   = any("sre_app"   in l and "Up" in l for l in lines)

        if not nginx_up:
            checks.append("sre_nginx container is not running or healthy")
        if not app_up:
            checks.append("sre_app container is not running or healthy")

        net_out, _, _ = self.ssh.run(
            "sudo docker network inspect sre_network "
            "--format '{{range .Containers}}{{.Name}} {{end}}' 2>/dev/null"
        )
        if "sre_app" not in net_out:
            checks.append("sre_app is not connected to sre_network")
        if "sre_nginx" not in net_out:
            checks.append("sre_nginx is not connected to sre_network")

        return checks if checks else ["HTTP health check still failing"]
