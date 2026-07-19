import json
import boto3
from config.settings import AWS_REGION, BEDROCK_MODEL_ID


class Mentor:

    def __init__(self):
        self.client = boto3.client("bedrock-runtime", region_name=AWS_REGION)

    def get_hint(self, incident, hint_level, investigation_log=None):
        prompt = self._build_hint_prompt(incident, hint_level, investigation_log)
        return self._call_bedrock(prompt, max_tokens=400)

    def generate_rca(self, incident, investigation_log, duration_seconds,
                     hints_used, user_explanation=None):
        prompt = self._build_rca_prompt(
            incident, investigation_log, duration_seconds,
            hints_used, user_explanation
        )
        return self._call_bedrock(prompt, max_tokens=2000)

    def _build_hint_prompt(self, incident, hint_level, investigation_log=None):
        instructions = {
            1: (
                "Give a very general directional hint only. "
                "Point toward the category of the problem without naming the specific issue. "
                "Two sentences maximum. Do not reveal the root cause."
            ),
            2: (
                "Be more specific about which subsystem to investigate: "
                "OS, Docker, Nginx, or networking. "
                "If the engineer has already run commands, reason about their outputs and "
                "guide them toward what they are missing. Three sentences. Do not reveal the fix."
            ),
            3: (
                "Give actionable guidance based on the evidence gathered so far. "
                "Name the specific component and suggest the next concrete investigation step. "
                "If command outputs are visible, interpret them and explain what they indicate. "
                "Do not give the solution directly but get the engineer very close. Four sentences."
            )
        }

        cmd_history = ""
        if investigation_log:
            remote_cmds = [e for e in investigation_log if e.get("type") == "remote_cmd"]
            if remote_cmds:
                cmd_history = "\n\nEvidence gathered so far (commands run on the server):\n"
                for entry in remote_cmds[-8:]:
                    output_preview = entry["output"][:600]
                    cmd_history += f"\n$ {entry['command']}\n{output_preview}\n"

        return f"""You are a senior SRE mentor guiding a junior engineer through a live production incident on a remote Ubuntu server.

Incident category: {incident['category']}
Incident name (do not reveal): {incident['name']}
Alert the engineer sees: {incident['alert']}
Symptom description: {incident['symptom']}
Infrastructure: Ubuntu EC2 instance running Docker, Nginx reverse proxy, Flask web application.
{cmd_history}
Hint level requested: {hint_level}/3
Instruction: {instructions[hint_level]}

Reason from the actual command outputs above if available.
Do not suggest commands that AI generates itself. Only guide the engineer's thinking.
Do not reveal the root cause or the exact fix."""

    def _build_rca_prompt(self, incident, investigation_log, duration_seconds,
                          hints_used, user_explanation=None):
        minutes = duration_seconds // 60
        seconds = duration_seconds % 60

        timeline = ""
        for entry in investigation_log:
            if entry.get("type") == "remote_cmd":
                output_preview = entry["output"][:400]
                timeline += f"\n[{entry['timestamp']}] $ {entry['command']}\n{output_preview}\n"
            elif entry.get("type") == "simulator_cmd":
                timeline += f"\n[{entry['timestamp']}] [simulator] {entry['input']}\n"
            elif entry.get("type") == "fix_attempt_failed":
                timeline += (
                    f"\n[{entry['timestamp']}] [failed fix attempt] "
                    f"{entry.get('explanation', '')}\n"
                )

        fix_section = ""
        if user_explanation:
            fix_section = f"""
Engineer's own explanation of what they found and how they fixed it:
\"\"\"{user_explanation}\"\"\"

Use this explanation as the primary source for the Resolution Steps section.
Make sure the RCA reflects exactly what the engineer did, not a generic fix.
"""

        return f"""You are a senior SRE writing a professional Root Cause Analysis after a resolved production incident.

Incident Details:
- Name       : {incident['name']}
- Category   : {incident['category']}
- Difficulty : {incident['difficulty']}
- Alert      : {incident['alert']}
- Symptom    : {incident['symptom']}

Session Stats:
- Resolution time : {minutes}m {seconds}s
- Hints used      : {hints_used}/3
{fix_section}
Full investigation timeline (commands and outputs):
{timeline}

Write a professional RCA in Markdown with exactly these sections:

# Root Cause Analysis Report

## Incident Summary

## Symptoms Observed

## Investigation Timeline

## Root Cause

## Resolution Steps

## Prevention Strategies

## Lessons Learned

Be detailed, technical, and educational. Base the Resolution Steps on the engineer's
own explanation above. Reference actual commands and outputs from the investigation."""

    def _call_bedrock(self, prompt, max_tokens=500):
        body = {
            "messages": [
                {
                    "role": "user",
                    "content": [{"text": prompt}]
                }
            ],
            "inferenceConfig": {
                "maxTokens": max_tokens,
                "temperature": 0.7
            }
        }
        response = self.client.invoke_model(
            modelId=BEDROCK_MODEL_ID,
            body=json.dumps(body)
        )
        result = json.loads(response["body"].read())
        return result["output"]["message"]["content"][0]["text"].strip()
