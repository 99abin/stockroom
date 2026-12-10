# Learner Lab automation

These scripts were added while deploying the assignment through the student's authenticated AWS Console. They do not contain AWS keys, database passwords or application login details.

Run only in the AWS Academy Lab IDE or CloudShell with the lab's configured session and the `us-east-1` region. `lab_deploy.py provision` creates real, billable lab resources. The browser user's public IPv4 address must be supplied; the CloudShell egress address is not the student's address.

```bash
python3 deploy/lab_deploy.py inspect
python3 deploy/lab_deploy.py provision --client-ip YOUR_PUBLIC_IPV4
python3 deploy/lab_deploy.py status
```

The script verifies the existing default VPC, subnets in multiple Availability Zones, the main internet route, LabInstanceProfile, a Canonical Ubuntu 22.04 x86_64 AMI, and a currently orderable PostgreSQL 16 micro/gp2 version. It creates:

- `stockroom-web`: inbound 22 and 443 from the supplied IPv4 /32 only.
- `stockroom-db`: inbound 5432 from the web group only.
- A private S3 bucket with public access blocked and SSE-S3 encryption.
- An encrypted, private Single-AZ RDS PostgreSQL `db.t3.micro` with 20 GB gp2 and enhanced monitoring disabled.
- A public-subnet EC2 `t3.micro` with 12 GB gp2, the existing `vockey` key pair, LabInstanceProfile and required IMDSv2.

Public EC2 startup data contains only installer code and a bucket name. Random master/runtime database passwords are kept in a private encrypted S3 bootstrap object and a mode-0600 recovery-state file outside the repository (`~/.stockroom-deployment/state.json`). Never publish or download that file into the repository. Keep the CloudShell home directory and the bootstrap prefix private.

EC2 downloads the installer through its instance role, installs the app, waits for RDS, verifies its TLS certificate using the AWS regional CA bundle, creates the schema and a restricted `stockroom_app` runtime database user, and writes `/etc/stockroom.env` with restricted permissions. nginx receives a short-lived self-signed certificate for the EC2 public IP. systemd starts Gunicorn; the CloudWatch Agent forwards application logs.

`deploy/aws_validate.py` runs **on EC2 as root**, normally through Systems Manager Run Command, after initialization finishes. It uses actual HTTP, RDS and S3 operations and deliberately stops/restarts only the Stockroom service. It writes sanitized results to `instance/evidence/aws-tests.json` and the private bucket's `evidence/aws-tests.json`; it never prints bearer tokens or test passwords. It retains a persistence marker and test accounts for evidence. See the final as-built/testing report for observed results rather than assuming every scripted check passed.

If an operation is denied, progress is saved and the failed action/code is printed without credential values. Inspect actual AWS state before retrying: partial success can leave resources that need manual completion or cleanup. The scripts are intentionally specific to this short-lived lab; they are not a general production deployment or migration system.

Cleanup must include the private bootstrap objects, evidence objects after export, the S3 bucket, EC2/EBS, RDS, project subnet/security groups and CloudWatch log group. Do not delete lab-owned networks, roles, instance profiles or `vockey`. Follow CLEANUP.md after recording the video.
