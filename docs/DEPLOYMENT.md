# AWS deployment

All resources use **us-east-1** in AWS Academy. The implementation below was used for the recorded deployment. The lab's temporary credentials must already be configured in its Lab IDE or CloudShell; do not use or commit personal access keys.

## Prerequisites

- Python 3, Boto3 and Git in the lab terminal.
- An existing default VPC with subnets across at least two Availability Zones and a working internet gateway route.
- Existing `LabInstanceProfile` / `LabRole` and `vockey`.
- Permission to create EC2, security groups, RDS/subnet groups, S3 objects/buckets and CloudWatch logs, and to use Systems Manager.

The inspection command checks the network, Ubuntu AMI and supported PostgreSQL version. EC2 validates the existing instance profile during launch. Successful inspection alone does not prove every create/data-plane permission.

## Provision

```bash
git clone https://github.com/99abin/stockroom.git
cd stockroom
git bundle create source.bundle main
python3 deploy/lab_deploy.py inspect
python3 deploy/lab_deploy.py provision --client-ip YOUR_PUBLIC_IPV4
python3 deploy/lab_deploy.py status
```

Replace `YOUR_PUBLIC_IPV4` with the browser user's public IPv4, not the CloudShell egress address. RDS creation and EC2 installation take several minutes.

The script provisions:

| Resource | Configuration |
| --- | --- |
| Web security group | Inbound 22/443 from the supplied IPv4 /32 |
| Database security group | Inbound 5432 from the web security group only |
| EC2 | Ubuntu 22.04 x86_64, t3.micro, 12 GB gp2, public IPv4, LabInstanceProfile, required IMDSv2 |
| RDS | Supported PostgreSQL 16 version, db.t3.micro, 20 GB gp2, encryption, Single-AZ, public access disabled, enhanced monitoring disabled |
| S3 | Private bucket, SSE-S3, all public-access blocks enabled |

`source.bundle` packages the committed application for transfer through the private S3 bucket. EC2 installs that bundle without contacting GitHub. `lab_bootstrap.sh` installs the application, nginx and dependencies. `instance_configure.py` waits for RDS, creates the schema and restricted runtime database user, verifies the RDS TLS certificate, and writes the protected runtime environment file. systemd starts Gunicorn on localhost:8000; nginx exposes HTTPS:443. The CloudWatch Agent forwards application logs to `/stockroom/application`.

Open `https://EC2_PUBLIC_IP` after installation. A browser warning is expected for the self-signed certificate generated for that IP. Register an account and exercise the application. The original public certificate is preserved in `evidence/stockroom.crt`; a new deployment generates a new certificate and endpoint.

## Credentials and configuration

Random database passwords remain in private encrypted S3 bootstrap storage and a mode-0600 state file at `~/.stockroom-deployment/state.json`, outside the repository. EC2 retrieves configuration through its instance role; startup data contains no database password. The runtime file is `/etc/stockroom.env`, restricted to root and the application group.

| Variable | AWS setting |
| --- | --- |
| `DATABASE_URL` | PostgreSQL runtime user URL with `sslmode=verify-full` and regional RDS CA path |
| `STORAGE_BACKEND` | `s3` |
| `S3_BUCKET` | Provisioned private bucket name |
| `AWS_DEFAULT_REGION` | `us-east-1` |
| `TRUST_PROXY` | `1`, only behind the supplied nginx proxy |

No AWS credentials are embedded in the app. Do not publish the recovery state, `.env`, private bootstrap configuration or private certificate key.

## Validate and export

Using Systems Manager Run Command, select only the Stockroom instance, choose `AWS-RunShellScript`, and run as root:

```bash
cd /opt/stockroom
.venv/bin/python deploy/aws_validate.py
.venv/bin/python deploy/export_evidence.py
```

Validation intentionally stops/restarts the Stockroom service. The exporter places a sanitized evidence ZIP under the private S3 bucket's `evidence/` prefix. Download it before ending the session. See [TESTING.md](TESTING.md) for results and test limits.

The deployment script saves progress after resource creation. If an action is denied, inspect the error and existing resources before retrying; partial success may require completion or cleanup. Never make RDS public to bypass a connection problem. After recording, follow [CLEANUP.md](CLEANUP.md). Session expiry deletes lab resources and requires redeployment.
