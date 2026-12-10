# Final as-built architecture

Deployed and tested in AWS Academy on **10 December 2026**. Metadata was captured at **12:50:45 UTC / 19:50:45 WIB**. [Raw sanitized AWS metadata](evidence/as-built.json) and [32 passing live checks](evidence/aws-tests.json) are committed as evidence.

**Recorded application endpoint:** https://54.234.140.107 — accessible only from the student's configured public IPv4 address during that deployment. The original lab session has ended. This endpoint is retained as a deployment record and must not be assumed live. nginx uses a self-signed lab certificate, so a normal browser trust warning is expected. The [public certificate](evidence/stockroom.crt) can be supplied to curl with `--cacert`; its private key is not published.

**Deployed Git commit at evidence capture:** `88015e8ec19455e87272d5b4a4be2f450d83a1e9`.

![As-built AWS architecture](architecture.svg)

## Actual resources

| Component | Observed configuration |
| --- | --- |
| Region | `us-east-1` |
| EC2 | `i-01d59c318b4aadcea`, `t3.micro`, Canonical Ubuntu 22.04, AMI `ami-055190852d0d98467` |
| EC2 location | `us-east-1a`, subnet `subnet-01ebd255af566cc71`, VPC `vpc-0ad7dcd7bfc026b09` |
| EC2 disk | Provisioned 12 GB gp2; root volume configured to delete on termination |
| Instance access | Existing `vockey`, `LabInstanceProfile`, IMDSv2 required; management through SSM verified |
| Web security group | `stockroom-web`, `sg-0744c8146fb4f724f`; inbound 22/443 from student's IPv4 /32 only |
| Database security group | `stockroom-db`, `sg-01d6bf9df22845ef7`; inbound 5432 only from the web SG |
| RDS | `stockroom-db-4bdf7db1`, PostgreSQL `16.16`, `db.t3.micro`, Available |
| RDS storage/access | 20 GB gp2, encrypted, Single-AZ, public accessibility false, enhanced monitoring interval 0 |
| DB subnet group | `stockroom-subnets-4bdf7db1`, using existing default VPC subnets |
| S3 | `stockroom-lab-4bdf7db1`, all four public-access blocks true, AES256 SSE-S3 |
| Database runtime identity | `stockroom_app`, limited table/sequence permissions, no public-schema CREATE privilege |
| Database connection | TLS with `verify-full` and AWS regional RDS CA bundle |
| CloudWatch | Agent active, `/stockroom/application`, one instance log stream, actual request/restart events observed |
| App process | One Gunicorn worker with four threads, localhost:8000, nginx:443, systemd restart on failure |

The default VPC and its six subnets/internet gateway were inspected. These are existing default subnets; this design does **not** claim that separate private subnets were created. The RDS instance has no public accessibility, and its security group restricts database traffic to the application group.

## Verification

All 32 live checks passed. See [TESTING.md](TESTING.md) for procedures, results and limitations, and [aws-tests.json](evidence/aws-tests.json) for the timestamped assertions.

## Trade-offs and limits

- One EC2 server and Single-AZ RDS provide no infrastructure high availability. The evidence demonstrates application process recovery, not recovery from EC2/RDS destruction.
- S3 stores images; PostgreSQL stores structured data. They do not share an atomic transaction; interrupted cleanup can leave an unused image object.
- LabRole is predefined and broader than an application-specific production role. No new IAM roles were created.
- In-memory throttling is suitable for the supplied single-worker lab deployment; counters reset on process restart.
- The self-signed certificate encrypts traffic but is not automatically trusted by browsers. It expires on 12 December 2026; the lab and endpoint are expected to disappear earlier.
- Session expiry deletes AWS resources. Exported evidence, the public repository and the video must remain available independently.

**Session/cleanup status:** the original lab session ended after evidence was exported. The sandbox specifies automatic resource deletion at session end; deletion was not independently rechecked. For a new deployment, follow [CLEANUP.md](CLEANUP.md) after recording and preserve lab-owned networks, roles and key pairs.
