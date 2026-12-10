# Final as-built architecture

Deployed and tested in AWS Academy on **10 December 2026**. Metadata was captured at **12:50:45 UTC / 19:50:45 WIB**. [Raw sanitized AWS metadata](evidence/as-built.json) and [32 passing live checks](evidence/aws-tests.json) are committed as evidence.

**Recorded application endpoint:** https://54.234.140.107 — accessible only from the student's configured public IPv4 address during that deployment. The original session later displayed `00:00:00`, and the student reported ending the lab. This endpoint is historical and must not be assumed live. nginx uses a self-signed lab certificate, so a normal browser trust warning is expected. The [public certificate](evidence/stockroom.crt) can be supplied to curl with `--cacert`; its private key is not published.

**Deployed Git commit at evidence capture:** `88015e8ec19455e87272d5b4a4be2f450d83a1e9`. Subsequent repository commits add documentation, evidence and helper refinements. The application code itself is unchanged by those documentation updates.

```mermaid
flowchart TD
    U[Student browser / API client] -->|HTTPS 443; student IP only| N[nginx; self-signed lab certificate]
    subgraph V[Existing default VPC / us-east-1]
      subgraph E[EC2 t3.micro / Ubuntu 22.04 / us-east-1a]
        N -->|localhost 8000| A[Flask + Gunicorn; systemd service]
        A --> L[Application log file]
        L --> C[CloudWatch Agent]
      end
      A -->|PostgreSQL 5432; TLS verify-full; DB SG allows web SG only| D[(Private RDS PostgreSQL 16.16 / Single-AZ)]
    end
    A -->|HTTPS; temporary role credentials| S[Private S3; SSE-S3 encryption]
    S -.->|Private bootstrap configuration during installation| E
    C -->|HTTPS| W[CloudWatch Logs /stockroom/application]
    M[Systems Manager Run Command] -->|SSM Agent; no new inbound port| E
    R[Existing LabInstanceProfile / LabRole] -.-> E
```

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

## Observed tests

All **32** checks in the live AWS report passed at approximately 19:50 WIB. They include real HTTP CRUD/search/stock totals, registration/login, missing/fabricated/revoked token rejection, cross-user read/update/delete/image rejection, invalid quantity rejection, actual S3 upload/read/encryption/deletion, restricted RDS runtime user, PostgreSQL TLS, persistence after service stop/start, and automatic recovery after killing the Gunicorn master.

The persistence marker was product **ID 4**, quantity **3**; the same authenticated record remained available after both recovery checks. Test passwords and tokens are omitted from evidence. Browser testing separately created a signed-in demonstration account and sample products.

The raw metadata's original `request_events_observed: 8` field counted **eight sampled CloudWatch log entries**, including Gunicorn lifecycle lines and **two request events**. The messages themselves are preserved in the raw capture. The exporter has been corrected to distinguish total sampled log entries from request entries in future exports. This does not affect the app or the 32 test results.

The first AWS test attempt encountered an Ubuntu systemd compatibility issue: `--kill-whom=main` was not accepted. It was corrected to `--kill-who=main`, committed, and the full live run was repeated successfully. No failed result was relabelled as a pass.

## Trade-offs and limits

- One EC2 server and Single-AZ RDS provide no infrastructure high availability. The evidence demonstrates application process recovery, not recovery from EC2/RDS destruction.
- S3 stores images; PostgreSQL stores structured data. They do not share an atomic transaction; interrupted cleanup can leave an unused image object.
- LabRole is predefined and broader than an application-specific production role. No new IAM roles were created.
- In-memory throttling is suitable for the supplied single-worker lab deployment; counters reset on process restart.
- The self-signed certificate encrypts traffic but is not automatically trusted by browsers. It expires on 12 December 2026; the lab and endpoint are expected to disappear earlier.
- Session expiry deletes AWS resources. Exported evidence, the public repository and the video must remain available independently.

**Session/cleanup status:** the original session later displayed `00:00:00`, and the student reported ending the lab. The sandbox documentation specifies resource deletion at session end; deletion has not been independently rechecked. The evidence above records the running deployment at capture time. For any new deployment, follow [CLEANUP.md](CLEANUP.md) after recording and preserve lab-owned VPCs, subnets, roles and `vockey`.
