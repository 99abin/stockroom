# Stockroom — Inventory Management System

**Name:** M Bintang H M

**NIU:** 544012

**Course:** Cloud Computing

**Repository:** https://github.com/99abin/stockroom

**Video demonstration:** [Google Drive](https://drive.google.com/drive/folders/1cW_dcccAm2ZyWFZdL-8SSpBynonzY4iF?usp=sharing)

Stockroom is a cloud-based inventory application with user registration/login, product management, image uploads, search, stock alerts and activity history. Each user manages a separate inventory.

## AWS architecture

![AWS architecture](docs/architecture.svg)

| Component | Service | Purpose |
| --- | --- | --- |
| Application | EC2 t3.micro, Ubuntu 22.04 | Flask/Gunicorn behind nginx HTTPS |
| Database | RDS PostgreSQL 16.16, Single-AZ | Users, sessions, products and activity |
| Image storage | Private S3 bucket | Encrypted product image objects |
| Monitoring | CloudWatch Logs | Application requests and process events |
| Credentials | Existing LabInstanceProfile / LabRole | Temporary AWS credentials for EC2 |
| Management | Systems Manager | Server commands and recovery testing |

Region: **us-east-1**. The application uses the existing default VPC. RDS is not publicly accessible; its security group accepts PostgreSQL traffic only from the web security group. S3 public access is blocked. The database connection verifies TLS using the AWS RDS CA bundle. HTTPS uses a self-signed lab certificate.

The deployment was captured on **10 December 2026**. Its temporary AWS Academy session subsequently expired/was ended. The saved endpoint and resource IDs describe that deployment and are not a current availability guarantee.

## Results

**32 live AWS checks passed**, including functionality, authentication/ownership checks, real S3 image operations, RDS persistence after restart, manual recovery and automatic recovery after a process crash. **30 local automated tests passed** during development.

![AWS application dashboard](docs/evidence/aws-dashboard.png)

## Documentation and evidence

| Item | File |
| --- | --- |
| Final architecture, resources and trade-offs | [AS_BUILT.md](docs/AS_BUILT.md) |
| API endpoints and request examples | [API.md](docs/API.md) |
| AWS deployment instructions | [DEPLOYMENT.md](docs/DEPLOYMENT.md) |
| Testing procedures and results | [TESTING.md](docs/TESTING.md) |
| Resource cleanup | [CLEANUP.md](docs/CLEANUP.md) |
| Timestamped AWS test results | [aws-tests.json](docs/evidence/aws-tests.json) |
| Actual configuration and CloudWatch samples | [as-built.json](docs/evidence/as-built.json) |

The ZIP also includes `COMMIT_HISTORY.txt`. The full Git history is available through the repository link above.

## Run locally

Requires Python 3.10+.

```bash
python3 -m venv .venv
source .venv/bin/activate
pip install -r requirements-dev.txt
cp .env.example .env
python -m flask --app stockroom init-db
python -m flask --app stockroom run --host 127.0.0.1 --port 5080
```

Open http://127.0.0.1:5080 and register an account. Local mode uses SQLite and local image files; AWS mode uses PostgreSQL and S3. Dependency versions are listed in `requirements.txt` and `requirements-dev.txt`. `.env.example` describes configuration without credentials.

```bash
python -m pytest -q
node --check stockroom/static/app.js
```

The development server is for local use. AWS deployment uses the supplied nginx and systemd configuration. Database initialization creates missing tables; schema upgrades require a migration workflow. Secrets, local databases and private keys are excluded from the repository and submission.
