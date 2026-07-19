import json
import random
import boto3
from config.settings import AWS_REGION, BEDROCK_MODEL_ID


class ChaosEngineer:

    def __init__(self, scenarios):
        self.scenarios = scenarios
        self.client = boto3.client("bedrock-runtime", region_name=AWS_REGION)

    def generate_incident(self, infra_state):
        prompt = self._build_prompt(infra_state)
        response_text = self._call_bedrock(prompt)
        incident_id = self._parse_incident_id(response_text)
        return self.scenarios[incident_id]

    def _build_prompt(self, infra_state):
        scenario_list = "\n".join([
            f"- {sid}: {s['name']} (category: {s['category']}, difficulty: {s['difficulty']})"
            for sid, s in self.scenarios.items()
        ])
        return f"""You are an AI Chaos Engineer for a Linux infrastructure training platform.

Current infrastructure state on the remote Ubuntu server:
{json.dumps(infra_state, indent=2)}

Available incident scenarios:
{scenario_list}

Select ONE incident that is realistic given the current infrastructure state.
Consider the running containers, network topology, and current resource usage.

Respond with ONLY the scenario ID. Nothing else.
Example: nginx_misconfig"""

    def _call_bedrock(self, prompt):
        body = {
            "messages": [
                {
                    "role": "user",
                    "content": [{"text": prompt}]
                }
            ],
            "inferenceConfig": {
                "maxTokens": 50,
                "temperature": 0.9
            }
        }
        response = self.client.invoke_model(
            modelId=BEDROCK_MODEL_ID,
            body=json.dumps(body)
        )
        result = json.loads(response["body"].read())
        return result["output"]["message"]["content"][0]["text"].strip()

    def _parse_incident_id(self, response_text):
        cleaned = response_text.strip().lower().replace(" ", "_")
        if cleaned in self.scenarios:
            return cleaned
        for sid in self.scenarios:
            if sid in response_text.lower():
                return sid
        return random.choice(list(self.scenarios.keys()))
