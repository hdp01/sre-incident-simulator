import os
import stat
import time
import boto3
from config.settings import AWS_REGION, EC2_INSTANCE_TYPE, EC2_USER, KEY_NAME, SG_NAME, KEYS_DIR


class EC2Provisioner:

    def __init__(self):
        self.ec2 = boto3.client("ec2", region_name=AWS_REGION)
        self.instance_id = None
        self.sg_id = None
        self.key_path = None
        self.public_ip = None

    def provision(self):
        print("[*] Creating SSH key pair...")
        self.key_path = self._create_key_pair()

        print("[*] Configuring security group...")
        self.sg_id = self._create_security_group()

        print("[*] Launching EC2 instance (Ubuntu 22.04)...")
        ami_id = self._get_ubuntu_ami()
        self.instance_id = self._launch_instance(ami_id)

        print("[*] Waiting for instance to be running...")
        self._wait_for_running()
        self.public_ip = self._get_public_ip()

        print(f"[+] EC2 instance running at: {self.public_ip}")
        return self.public_ip, self.key_path

    def terminate(self):
        if self.instance_id:
            print("[*] Terminating EC2 instance...")
            self.ec2.terminate_instances(InstanceIds=[self.instance_id])
            waiter = self.ec2.get_waiter("instance_terminated")
            waiter.wait(InstanceIds=[self.instance_id])

        if self.sg_id:
            try:
                self.ec2.delete_security_group(GroupId=self.sg_id)
            except Exception:
                pass

        try:
            self.ec2.delete_key_pair(KeyName=KEY_NAME)
        except Exception:
            pass

        if self.key_path and os.path.exists(self.key_path):
            os.remove(self.key_path)

        print("[+] AWS resources cleaned up.")

    def _get_ubuntu_ami(self):
        response = self.ec2.describe_images(
            Owners=["099720109477"],
            Filters=[
                {"Name": "name", "Values": ["ubuntu/images/hvm-ssd/ubuntu-jammy-22.04-amd64-server-*"]},
                {"Name": "state", "Values": ["available"]},
                {"Name": "architecture", "Values": ["x86_64"]},
            ]
        )
        images = sorted(response["Images"], key=lambda x: x["CreationDate"], reverse=True)
        return images[0]["ImageId"]

    def _create_key_pair(self):
        os.makedirs(KEYS_DIR, exist_ok=True)
        key_path = os.path.join(KEYS_DIR, f"{KEY_NAME}.pem")

        try:
            self.ec2.delete_key_pair(KeyName=KEY_NAME)
        except Exception:
            pass

        response = self.ec2.create_key_pair(KeyName=KEY_NAME)
        with open(key_path, "w") as f:
            f.write(response["KeyMaterial"])
        os.chmod(key_path, stat.S_IRUSR)
        return key_path

    def _create_security_group(self):
        try:
            existing = self.ec2.describe_security_groups(
                Filters=[{"Name": "group-name", "Values": [SG_NAME]}]
            )
            if existing["SecurityGroups"]:
                return existing["SecurityGroups"][0]["GroupId"]
        except Exception:
            pass

        response = self.ec2.create_security_group(
            GroupName=SG_NAME,
            Description="SRE Incident Simulator - temporary training SG"
        )
        sg_id = response["GroupId"]

        self.ec2.authorize_security_group_ingress(
            GroupId=sg_id,
            IpPermissions=[
                {
                    "IpProtocol": "tcp",
                    "FromPort": 22,
                    "ToPort": 22,
                    "IpRanges": [{"CidrIp": "0.0.0.0/0"}]
                },
                {
                    "IpProtocol": "tcp",
                    "FromPort": 80,
                    "ToPort": 80,
                    "IpRanges": [{"CidrIp": "0.0.0.0/0"}]
                }
            ]
        )
        return sg_id

    def _launch_instance(self, ami_id):
        response = self.ec2.run_instances(
            ImageId=ami_id,
            InstanceType=EC2_INSTANCE_TYPE,
            KeyName=KEY_NAME,
            SecurityGroupIds=[self.sg_id],
            MinCount=1,
            MaxCount=1,
            BlockDeviceMappings=[
                {
                    "DeviceName": "/dev/sda1",
                    "Ebs": {"VolumeSize": 20, "VolumeType": "gp3"}
                }
            ],
            TagSpecifications=[{
                "ResourceType": "instance",
                "Tags": [{"Key": "Name", "Value": "sre-simulator-training"}]
            }]
        )
        return response["Instances"][0]["InstanceId"]

    def _wait_for_running(self):
        waiter = self.ec2.get_waiter("instance_running")
        waiter.wait(InstanceIds=[self.instance_id])
        time.sleep(15)

    def _get_public_ip(self):
        response = self.ec2.describe_instances(InstanceIds=[self.instance_id])
        return response["Reservations"][0]["Instances"][0]["PublicIpAddress"]
