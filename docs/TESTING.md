# Testing and evidence

The completed live deployment passed 32 checks. See [AWS_RESULTS.md](AWS_RESULTS.md) and [the raw report](evidence/aws-tests.json). The matrix below is a reproduction/evidence plan, including optional cases beyond the final live run.

Automated local tests are useful engineering checks, but **they are not AWS deployment evidence**. Record actual timestamps, expected/actual results, and screenshots/logs while the AWS session is still running. Hide Authorization headers, passwords, connection strings, private keys, temporary credentials, and LabIDEURL. Avoid exposing real personal account data in the demo.

## Local tests

```bash
python -m pytest -q
node --check stockroom/static/app.js
```

Tests cover validation, CRUD, duplicate constraints, literal search, pagination, stock totals, activity, authentication expiry/revocation, password hashing, per-user isolation including image endpoints, upload checks/limits, SQLite persistence across app instances, simulated database failure/recovery, and mocked S3 interactions. Mocked failures and S3 calls do not establish real AWS connectivity, PostgreSQL behavior, or infrastructure recovery.

## Required AWS tests

| ID | Steps | Expected result | Evidence |
| --- | --- | --- | --- |
| F1 | Register and login in browser/Postman | New account and working protected workspace | Browser and sanitized API status |
| F2 | POST a product, GET it, PATCH quantity, GET again | 201 then 200; fields match; activity and dashboard update | Request JSON plus response |
| F3 | Upload PNG, view product image, inspect S3 | Browser image works; private object exists | UI and S3 object list; no secret object URL needed |
| F4 | Search/filter products; create low/out-of-stock cases | Correct results and stock summary | UI screenshots |
| F5 | DELETE a disposable product and retrieve it | 204 then 404 | Response statuses |
| P1 | Create a uniquely named product; record ID/fields; query RDS using psql; restart app; retrieve product | Same ID/fields in RDS and API after restart | Before/after API and database SELECT |
| S1 | GET `/api/products` with no Authorization header | 401 | Response |
| S2 | Same request with fabricated token | 401 | Response |
| S3 | User B tries GET/PATCH/DELETE/image routes for user A's product | 404; A's data unchanged | Sanitized responses under both accounts |
| S4 | Logout; reuse that token | 401 | Response |
| S5 | Submit negative quantity, invalid price, fake image, >5 MB upload | 400 or 413 as appropriate | Responses |
| S6 | Inspect EC2 and RDS groups; inspect S3 Block Public Access | 5432 only from web SG; 8000 closed externally; S3 private | Console evidence |
| R1 | Stop app via systemd; call API; start app; call API and retrieve P1 product | nginx 502 while stopped; 200 and unchanged product after start | Timestamped stop/failure/start/recovery output |
| R2 | Kill main app process without `systemctl stop`; wait for systemd | Restart after configured delay; API recovers | Service logs/restart count and API response |
| O1 | Trigger successful and unauthorized API calls | Real request events arrive in CloudWatch | Log group and matching request IDs/statuses |

Use a disposable test product for delete tests. Keep the P1 persistence product until recording ends. For the RDS check, connect from EC2 using a PostgreSQL client and an interactive password prompt; never put the password on a command line. Example query inside psql:

```sql
SELECT id, sku, name, quantity, price FROM product ORDER BY id;
```

For P1 run on EC2:

```bash
sudo systemctl restart stockroom
curl http://127.0.0.1:8000/health/ready
```

For R1 run from the **SSH terminal**, then observe HTTPS from your client. A successful `systemctl` exit is not proof that the app is ready; poll the health endpoint.

```bash
date -u
sudo systemctl stop stockroom
curl --max-time 10 http://127.0.0.1:8000/health/ready
sudo systemctl start stockroom
curl --retry 5 --retry-connrefused --retry-delay 1 http://127.0.0.1:8000/health/ready
date -u
```

The stopped localhost service gives connection refused; the HTTPS nginx endpoint gives 502. Both are expected at their respective layers. A deliberate systemd stop does **not** trigger automatic recovery; the `start` command demonstrates manual recovery.

For R2, while the app is running:

```bash
sudo systemctl kill --kill-who=main --signal=SIGKILL stockroom
sudo systemctl status stockroom --no-pager
curl --retry 10 --retry-connrefused --retry-delay 1 http://127.0.0.1:8000/health/ready
sudo systemctl show stockroom -p NRestarts
```

Record observed recovery time rather than promising an exact number of seconds. Confirm the persistence product is still retrievable. These tests demonstrate application process recovery on a surviving EC2/RDS deployment, not recovery from EC2 loss, RDS loss, or whole-session deletion.

## Results template

| Test ID | UTC time | Expected | Actual | Pass/fail | Evidence filename |
| --- | --- | --- | --- | --- | --- |
| F1 | Pending | Account + login | Pending | Pending | Pending |

Complete a row for each performed test. Do not fill pass/fail based only on this plan. Evidence is excluded from Git by default; review/redact it before explicitly adding selected files.
