# AWS Learner Lab deployment

The actual deployment used the [automated workflow](AUTOMATED_DEPLOYMENT.md); the observed result is documented in [AS_BUILT.md](AS_BUILT.md). The steps below remain a manual deployment alternative; not every Console click or manual command was used verbatim. Work in `us-east-1` and collect evidence before the session timer expires. An AWS service being listed does not guarantee each action is allowed. Do not begin by creating resources blindly.

## 1. Verify the lab

Start the lab, open its Console and Lab IDE, note remaining time, and clone this repository. Use the IDE's configured credentials, not personal AWS keys. In the repository run:

```bash
python3 deploy/preflight.py
```

The script needs Boto3 (provided by the lab IDE). It performs read-only queries and prints neither credentials nor account IDs. If it cannot inspect networking, use the EC2/RDS Console networking selectors. Record denied actions. Do not print or share the LabIDEURL.

Check all of the following before committing to the architecture:

1. EC2 can select a usable VPC and public subnet. A VPC is the network containing resources; a subnet is a section of that network. A public subnet needs a route to an internet gateway and EC2 needs a public IPv4 address for this design. Inspect routes; a subnet's name alone proves nothing.
2. RDS can select a DB subnet group spanning at least two Availability Zones in the **same VPC**, even though the database is Single-AZ. A subnet group is RDS's list of eligible network locations. If none exists, verify permission to create one from existing subnets. Do not assume VPC/subnet creation is permitted.
3. Security groups can be created/edited. A security group is a network firewall attached to resources. RDS must accept port 5432 from the **EC2 security group**, not from the internet.
4. EC2 can attach `LabInstanceProfile`, which supplies `LabRole` credentials. IAM read access alone does not prove `PassRole`/attachment works.
5. Supported RDS PostgreSQL engine/version and micro instance combination is available with gp2, 20 GB storage, Single-AZ, and enhanced monitoring disabled. Use the smallest supported option shown, not a hardcoded unavailable version. Disable optional features that require creating roles (enhanced monitoring, optional integration exports).
6. S3 creation and object upload/get/delete work with LabRole; CloudWatch Logs creation and event writes work with LabRole.

If a required capability is denied, stop that deployment stage and adjust the documented design using the actual error. Do not open the database to the internet as a workaround. SQLite on EC2 is a possible fallback only if RDS is unavailable, but it changes the architecture and persistence claims and must be discussed and documented explicitly.

## 2. Create resources through Console

Create a private S3 bucket in us-east-1 with a unique name. Keep **all Block Public Access options enabled**, default SSE-S3 encryption, and no public policy or ACL. Do not enable versioning for this short lab unless you intend to test and clean up versions. The app proxies image downloads, so S3 CORS is unnecessary.

Create two security groups in the chosen VPC:

| Group | Inbound | Outbound |
| --- | --- | --- |
| `stockroom-web` | TCP 22 from your current IP/32; TCP 443 from your current IP/32 | Allow database access and HTTPS for packages, S3, CloudWatch; default outbound is acceptable for this lab |
| `stockroom-db` | TCP 5432 from the `stockroom-web` group ID only | Default |

To demonstrate from another network, update only the web/SSH source address as needed. A publicly accessible repository/video does not require leaving a live app open after the lab. Do not expose port 8000.

Create RDS PostgreSQL using standard create, Single-AZ DB instance, permitted micro class, 20 GB gp2, storage autoscaling off, **public access No**, `stockroom-db`, and the verified subnet group. Set initial database name `stockroom`. Set a unique master username and password; do not use real account passwords. Enter the password manually, and do not screenshot it. Disable enhanced monitoring. Choose password authentication rather than a Secrets Manager integration not verified in this lab. Wait until Available and record the endpoint privately.

Launch EC2 **Ubuntu Server 22.04 LTS, x86_64**, `t3.micro` (or permitted `t2.micro`), 12 GB gp2 root disk, chosen public subnet, public IPv4 enabled, `stockroom-web`, existing key pair `vockey`, and `LabInstanceProfile`. Require IMDSv2 in instance metadata options. Verify it can reach the internet and RDS through the actual route tables and security groups.

## 3. Install the app on EC2

SSH using the lab's documented `vockey` procedure. Do not copy the private key into this repository. These commands run **on the EC2 Ubuntu instance**, not your own machine. Replace the repository URL if you forked it.

```bash
sudo apt-get update
sudo apt-get install -y python3-venv python3-pip git nginx openssl
sudo useradd --system --home /opt/stockroom --shell /usr/sbin/nologin stockroom
sudo git clone https://github.com/99abin/stockroom.git /opt/stockroom
sudo python3 -m venv /opt/stockroom/.venv
sudo /opt/stockroom/.venv/bin/pip install -r /opt/stockroom/requirements.txt
sudo mkdir -p /opt/stockroom/instance /var/log/stockroom
sudo chown stockroom:stockroom /opt/stockroom/instance /var/log/stockroom
sudo touch /etc/stockroom.env
sudo chown root:stockroom /etc/stockroom.env
sudo chmod 640 /etc/stockroom.env
sudo nano /etc/stockroom.env
```

In that environment file enter:

```dotenv
DATABASE_URL='postgresql+psycopg://APP_USER:URL_ENCODED_PASSWORD@RDS_ENDPOINT:5432/stockroom?sslmode=require&connect_timeout=5'
STORAGE_BACKEND=s3
S3_BUCKET=YOUR_PRIVATE_BUCKET
AWS_DEFAULT_REGION=us-east-1
TRUST_PROXY=1
LOG_LEVEL=INFO
```

Substitute values; URL-encode special characters in the database password. `sslmode=require` encrypts the PostgreSQL connection but does not verify the server hostname. For stronger identity verification use `sslmode=verify-full` with the current RDS CA bundle and `sslrootcert` path after verifying support. Keep the full connection string out of shell history, Git, and evidence.

For this lab you can initialize with the RDS master database user, then switch to a separate app user for runtime. The runtime user needs CONNECT on `stockroom`, USAGE on public schema, SELECT/INSERT/UPDATE/DELETE on the four application tables, and USAGE/SELECT on their sequences. In `psql`, create its password interactively with `\password`; do not put it in a committed SQL script. Running as the master is a lab shortcut with broader database privileges; document it if used.

Initialize tables using the environment file (contains secrets, so disable shell tracing):

```bash
sudo -u stockroom bash -c 'set -a; source /etc/stockroom.env; set +a; cd /opt/stockroom; .venv/bin/python -m flask --app stockroom init-db'
```

Environment-file values above have no spaces, so both systemd and bash can read them. Do not paste unescaped shell metacharacters into the connection URL; percent-encode credentials. This command creates missing tables, never drops them. If connection fails, verify SG source, endpoint, subnet/VPC compatibility, credentials, and actual RDS availability.

## 4. Configure HTTPS and process management

An IP-address lab has no registered domain. Use a self-signed certificate for the demonstration, acknowledge its trust limitation, and distribute the public certificate privately to your test client. Never distribute its private key. Replace `EC2_PUBLIC_IP` below with the actual public IP; after stop/start EC2 it may change and require regenerating the certificate.

```bash
sudo openssl req -x509 -nodes -days 2 -newkey rsa:2048 \
  -keyout /etc/nginx/stockroom.key -out /etc/nginx/stockroom.crt \
  -subj '/CN=Stockroom Lab' -addext 'subjectAltName=IP:EC2_PUBLIC_IP'
sudo chmod 600 /etc/nginx/stockroom.key
sudo cp /opt/stockroom/deploy/stockroom.service /etc/systemd/system/stockroom.service
sudo cp /opt/stockroom/deploy/nginx.conf /etc/nginx/sites-available/stockroom
sudo ln -s /etc/nginx/sites-available/stockroom /etc/nginx/sites-enabled/stockroom
sudo unlink /etc/nginx/sites-enabled/default
sudo nginx -t
sudo systemctl daemon-reload
sudo systemctl enable --now stockroom
sudo systemctl restart nginx
sudo systemctl status stockroom --no-pager
curl http://127.0.0.1:8000/health/ready
```

The `unlink` command removes Ubuntu nginx's default site symlink; run it only if that default symlink exists. nginx listens on 443; Gunicorn listens only on localhost:8000. systemd runs the app as an unprivileged dedicated user and restarts it after a crash. One worker keeps in-memory throttling consistent across threads. `TRUST_PROXY=1` trusts only the single supplied proxy, which overwrites forwarded headers.

Open `https://EC2_PUBLIC_IP` in the browser, inspect and accept the expected self-signed certificate for your lab endpoint, then register and exercise the app. For curl use `--cacert stockroom.crt` with the copied **public** certificate, rather than disabling TLS verification. Verify `/health/ready`, image upload, image read, and image deletion with the real bucket. Confirm objects appear/disappear in S3 Console and the bucket stays private. A successful initialization is not proof of S3 permissions.

## 5. Send logs to CloudWatch

The app writes request status, path, latency, and request IDs to `/var/log/stockroom/application.log`. It deliberately omits tokens, passwords, query strings, and request bodies. EC2 basic CloudWatch metrics exist independently of application-log delivery.

Verify the current CloudWatch Agent download instructions in AWS documentation, then on this Ubuntu amd64 EC2 instance:

```bash
curl -fSLo /tmp/amazon-cloudwatch-agent.deb https://amazoncloudwatch-agent.s3.amazonaws.com/ubuntu/amd64/latest/amazon-cloudwatch-agent.deb
sudo dpkg -i /tmp/amazon-cloudwatch-agent.deb
sudo /opt/aws/amazon-cloudwatch-agent/bin/amazon-cloudwatch-agent-ctl \
  -a fetch-config -m ec2 \
  -c file:/opt/stockroom/deploy/cloudwatch-agent.json -s
```

LabRole must permit relevant Logs writes and retention changes (`logs:CreateLogGroup`, `CreateLogStream`, `PutLogEvents`, `PutRetentionPolicy`). If retention permission is denied, remove the `retention_in_days` setting and set retention manually if permitted. Do not claim CloudWatch log integration until you see real request events in `/stockroom/application`. Record denied actions and the actual fallback (local logs) if unavailable.

## 6. Finish the assignment

Follow TESTING.md, capture the actual deployed network/services in AS_BUILT.md, record the video using DEMO.md, then follow CLEANUP.md. Export evidence outside the sandbox before the timer ends. Lab expiry deletes resources; application/database persistence only applies while the lab exists.
