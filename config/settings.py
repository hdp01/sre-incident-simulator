import os

AWS_REGION = os.getenv("AWS_REGION", "us-east-1")
BEDROCK_MODEL_ID = os.getenv("BEDROCK_MODEL_ID", "amazon.nova-lite-v1:0")
EC2_INSTANCE_TYPE = os.getenv("EC2_INSTANCE_TYPE", "t3.micro")
EC2_USER = "ubuntu"
KEY_NAME = "sre-simulator-key"
SG_NAME = "sre-simulator-sg"

BASE_DIR = os.path.dirname(os.path.abspath(__file__))
PROJECT_DIR = os.path.dirname(BASE_DIR)
KEYS_DIR = os.path.join(PROJECT_DIR, "keys")
REPORTS_DIR = os.path.join(PROJECT_DIR, "reports")
LOGS_DIR = os.path.join(PROJECT_DIR, "logs")
