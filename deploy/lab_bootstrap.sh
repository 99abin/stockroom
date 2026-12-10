#!/usr/bin/env bash
# Invoked by EC2 cloud-init. Takes a private S3 bucket name, never a password.
set -euo pipefail
export DEBIAN_FRONTEND=noninteractive
apt-get update
apt-get install -y python3-venv python3-pip git nginx openssl curl
id stockroom >/dev/null 2>&1 || useradd --system --home /opt/stockroom --shell /usr/sbin/nologin stockroom
if [ ! -d /opt/stockroom/.git ]; then
  python3 - "$1" <<'BOOTSTRAP_SOURCE'
import boto3,sys
boto3.client('s3',region_name='us-east-1').download_file(sys.argv[1],'bootstrap/source.bundle','/tmp/stockroom-source.bundle')
BOOTSTRAP_SOURCE
  git clone -b main /tmp/stockroom-source.bundle /opt/stockroom
fi
python3 -m venv /opt/stockroom/.venv
/opt/stockroom/.venv/bin/pip install -r /opt/stockroom/requirements.txt
mkdir -p /opt/stockroom/instance /var/log/stockroom
chown stockroom:stockroom /opt/stockroom/instance /var/log/stockroom
# The private encrypted bootstrap object is fetched using LabInstanceProfile.
# Neither cloud-init user data nor this public script contains a credential.
/opt/stockroom/.venv/bin/python /tmp/stockroom-instance-configure.py "$1"
chmod 640 /etc/stockroom.env
chown root:stockroom /etc/stockroom.env
cp /opt/stockroom/deploy/stockroom.service /etc/systemd/system/stockroom.service
cp /opt/stockroom/deploy/nginx.conf /etc/nginx/sites-available/stockroom
ln -sf /etc/nginx/sites-available/stockroom /etc/nginx/sites-enabled/stockroom
if [ -L /etc/nginx/sites-enabled/default ]; then unlink /etc/nginx/sites-enabled/default; fi
nginx -t
systemctl daemon-reload
systemctl enable --now stockroom
systemctl restart nginx
curl -fSLo /tmp/amazon-cloudwatch-agent.deb https://amazoncloudwatch-agent.s3.amazonaws.com/ubuntu/amd64/latest/amazon-cloudwatch-agent.deb
dpkg -i /tmp/amazon-cloudwatch-agent.deb
/opt/aws/amazon-cloudwatch-agent/bin/amazon-cloudwatch-agent-ctl \
  -a fetch-config -m ec2 -c file:/opt/stockroom/deploy/cloudwatch-agent.json -s
echo STOCKROOM_BOOTSTRAP_COMPLETE
