# Stockroom

A personal inventory manager built for an AWS Academy Cloud Computing final assignment. Register, sign in, manage products, upload images, monitor stock levels, and review recent changes through a responsive browser interface or REST API.

**Status:** application implemented; local validation is documented in [VALIDATION.md](docs/VALIDATION.md). AWS deployment, permission checks, and AWS evidence are still pending. The architecture below is a deployment design, not an as-built claim.

## Why this project

Product CRUD demonstrates functionality. A separate RDS database makes persistence easy to demonstrate after restarting EC2's application. S3 demonstrates object storage. Ownership checks and protected endpoints provide security tests. Stopping and restarting the application provides a clear failure/recovery demonstration. CloudWatch makes application requests observable. The scope stays manageable for one student.

## Features

- Registration, hashed passwords, eight-hour bearer sessions, and server-side logout revocation.
- Separate inventories for different users; ownership checks on every product and image operation.
- Product name, unique SKU per owner, category, description, USD unit price, quantity, and reorder level.
- Search, category/status filters, and pagination.
- Product/unit totals, inventory value, and low/out-of-stock alerts.
- Validated JPEG/PNG/WebP uploads, re-encoded to JPEG, with a 5 MB request limit.
- Private S3 image storage for AWS; local storage for development.
- Recent activity history, health endpoints, request IDs, and application logs.

## Run locally

Requires Python 3.10+; tested locally with Python 3.10. Node is needed only for the JavaScript syntax check. No AWS account or credentials are needed for local mode.

```bash
python3 -m venv .venv
source .venv/bin/activate
pip install -r requirements-dev.txt
cp .env.example .env
python -m flask --app stockroom init-db
python -m flask --app stockroom run --host 127.0.0.1 --port 5080
```

Open **http://127.0.0.1:5080**, choose **Create an account**, and use a password of at least 12 characters. No shared demo account or preset password is included. The development server is for local use. Use Gunicorn behind nginx for EC2 deployment, following [DEPLOYMENT.md](docs/DEPLOYMENT.md).

The default SQLite database and uploaded images live in `instance/`, which Git ignores. `init-db` creates missing tables and preserves data; it does not perform schema migrations. This initial project has no schema upgrade workflow: introduce migrations before evolving an existing deployed database.

```bash
python -m pytest -q
node --check stockroom/static/app.js
```

## Proposed AWS architecture

```mermaid
flowchart TD
    U[Browser / API client] -->|HTTPS 443| N[nginx on EC2 t3.micro]
    N -->|localhost 8000| A[Flask / Gunicorn / systemd]
    A -->|PostgreSQL TLS 5432| D[(RDS PostgreSQL / Single-AZ)]
    A -->|HTTPS / instance-role credentials| S[Private S3 bucket]
    A --> L[Local application log]
    L --> C[CloudWatch Agent]
    C -->|HTTPS / instance-role credentials| W[CloudWatch Logs]
    R[LabInstanceProfile / LabRole] -.-> A
    R -.-> C
```

All AWS resources must be in **us-east-1**. EC2 and RDS must have compatible VPC/subnet networking. VPC permissions, subnet availability, security group editing, instance-profile attachment, RDS options, S3 data access, and CloudWatch permissions must be verified in the actual sandbox. The read-only preflight script helps inspect availability; successful reads do not prove write permissions.

| Service/component | Purpose | Trade-off |
| --- | --- | --- |
| EC2, t3.micro, Ubuntu 22.04 LTS, 12 GB gp2 | Web/API server | Simple and visible in Console; one server is a failure point |
| RDS PostgreSQL, supported micro class, 20 GB gp2, Single-AZ | Users, sessions, products, activity | Managed database; extra startup time and cost, no Multi-AZ here |
| Private S3 bucket | Product image objects | Durable object storage; independent permissions and possible orphan cleanup |
| CloudWatch Logs and EC2 metrics | Requests and operational evidence | Agent installation and permissions must work; EC2 metrics alone do not include application logs |
| LabRole via LabInstanceProfile | EC2 AWS API access | Predefined lab policy cannot be freely narrowed; verify actual permissions |
| nginx + Gunicorn + systemd | TLS, application serving, restart management | OS configuration and certificates need maintenance |

No load balancer, autoscaling, domain registration, or multi-region setup is required. This design demonstrates manual application recovery, not high availability. Whole-session deletion requires complete redeployment and evidence captured before expiry.

## Project map

| Path | Contents |
| --- | --- |
| `stockroom/` | Flask app, models, REST endpoints, image adapters, browser interface |
| `tests/` | Functional, authentication, isolation, upload, persistence, failure and adapter tests |
| `deploy/` | Read-only preflight, nginx/systemd configuration, CloudWatch Agent configuration |
| `docs/DEPLOYMENT.md` | Sandbox verification and EC2/RDS/S3 setup |
| `docs/API.md` | Endpoints, request shapes, examples, status codes |
| `docs/TESTING.md` | Assignment testing and AWS evidence checklist |
| `docs/DEMO.md` | 3–5 minute video outline and grading checklist |
| `docs/CLEANUP.md` | Resource removal instructions |
| `docs/AS_BUILT.md` | Template to complete after actual AWS deployment |

## Configuration

| Variable | Local default | AWS value |
| --- | --- | --- |
| `DATABASE_URL` | `sqlite:///stockroom.db` | `postgresql+psycopg://...?...sslmode=require` (see deployment instructions) |
| `STORAGE_BACKEND` | `local` | `s3` |
| `S3_BUCKET` | Empty | Your private bucket name |
| `AWS_DEFAULT_REGION` | `us-east-1` | `us-east-1` |
| `TRUST_PROXY` | `0` | `1` behind the supplied nginx config only |
| `LOG_LEVEL` | `INFO` | `INFO` |

Do not commit `.env`, database files, passwords, AWS credentials, private keys, authentication tokens, or LabIDEURL. AWS SDK credentials come from the EC2 instance profile; no access key is required in the app. Browser bearer tokens are kept in sessionStorage; this avoids cookie-based CSRF but makes XSS prevention important. The app uses textContent for untrusted values and a restrictive content security policy. Tokens expire after eight hours and are hashed in the database. Logout revokes the current session.

Login/register throttling uses process memory. The supplied deployment uses **one Gunicorn worker with four threads**, so throttling is shared within that process. Counters reset on restart and are not a distributed security control. This is a class project, with no email verification, password reset, shared-team roles, backups across lab deletion, or automatic database failover.

Database transactions and S3 writes are separate operations. Best-effort image cleanup is implemented, but a crash or storage failure can leave unreferenced image objects. Failed cleanup is logged without exposing object content. Deleting all resources at lab cleanup removes those objects.

## Documentation sources

- [Flask: Gunicorn deployment](https://flask.palletsprojects.com/en/stable/deploying/gunicorn/)
- [Flask: proxy configuration](https://flask.palletsprojects.com/en/stable/deploying/proxy_fix/)
- [Flask: security considerations](https://flask.palletsprojects.com/en/stable/web-security/)
- [Boto3: S3 reference](https://docs.aws.amazon.com/boto3/latest/reference/services/s3.html)

Before submission: finish the as-built diagram, collect real AWS evidence, verify the public GitHub/video links in an incognito browser, and clean up paid resources after recording.
