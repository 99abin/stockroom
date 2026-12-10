# Testing and results

## Live AWS results

**32/32 checks passed** on real EC2, RDS PostgreSQL and S3 on **10 December 2026, approximately 19:50 WIB**. Individual UTC timestamps and assertions are preserved in [aws-tests.json](evidence/aws-tests.json). Actual network/storage settings and sampled CloudWatch messages are in [as-built.json](evidence/as-built.json).

| Area | Observed result |
| --- | --- |
| Functionality | Registration/login, product CRUD, search, dashboard totals and activity history passed |
| Persistence | Product ID 4, quantity 3 remained available after an actual service stop/start and master-process crash |
| Authentication | Missing, fabricated and revoked tokens returned 401 |
| Authorization | Another user received 404 on read, update, delete and image access |
| Input validation | Negative quantity returned 400 |
| S3 | PNG accepted and normalized to JPEG; authenticated image read succeeded; real AES256-encrypted object observed and removed on deletion |
| Database security | Connection used restricted stockroom_app, without public-schema CREATE privilege; TLS observed with verify-full configuration |
| Manual recovery | Connection refused while service stopped; readiness and the same record returned after restart |
| Automatic recovery | Gunicorn master killed; systemd restart count increased; application and original record recovered |
| Monitoring | CloudWatch Agent active; actual request and Gunicorn lifecycle messages observed |

The dashboard screenshot is [aws-dashboard.png](evidence/aws-dashboard.png). Evidence contains no passwords, access keys, bearer tokens or private keys. `stockroom.crt` is a public certificate.

## Reproduce on AWS

Run through Systems Manager on the deployed EC2 instance as root:

```bash
cd /opt/stockroom
.venv/bin/python deploy/aws_validate.py
.venv/bin/python deploy/export_evidence.py
```

The test script creates separate test users and a persistence marker. It uses HTTP requests, actual database queries and S3 operations. It stops only the Stockroom application service, restarts it, then kills its master process to check systemd recovery. Reports are written to `instance/evidence/aws-tests.json` and private S3. Export evidence outside the sandbox before ending the session.

## Local validation

Development validation on Python 3.10.12, SQLite and local image storage passed **30 automated tests**:

```bash
pip install -r requirements-dev.txt
python -m pytest -q
node --check stockroom/static/app.js
```

The suite covers CRUD, authentication expiry/revocation, password hashing, per-user ownership including images, duplicate constraints, product validation, search/pagination, upload validation/size limits, persistence across application instances, simulated database outages and mocked S3 calls. Browser checks covered registration/login, image upload, quantity editing, page reload, activity, deletion, logout/re-login and desktop/mobile layout. A separate local Gunicorn stop/restart check preserved the same product.

## Interpretation and limits

- Local mocked tests are not substitutes for live AWS evidence. Large-upload rejection, rate limits and token expiry were checked locally; not every local case was repeated against AWS.
- Security-group and storage configuration evidence is not an external penetration test.
- Recovery demonstrates application process recovery on surviving EC2/RDS resources. Whole-session deletion, EC2 loss and RDS destruction were not recovery-tested.
- The original as-built capture labels eight sampled CloudWatch entries as request_events_observed. Two entries contain request IDs; the others are lifecycle logs. Raw messages are preserved, and later exporter code counts request entries separately.
- The original session subsequently ended. The saved evidence describes the running deployment at capture time; resource deletion after session end has not been independently rechecked.
