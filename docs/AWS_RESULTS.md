# Live AWS testing results

**32/32 checks passed on real AWS**, 10 December 2026, approximately 19:50 WIB. [Machine-readable report](evidence/aws-tests.json). This is separate from the 30 local automated tests in VALIDATION.md.

| Area | Observed result |
| --- | --- |
| Functional | Register/login, create/read/update/delete, search, stock summary and activity history passed |
| Persistence | Product ID 4, quantity 3 survived an actual systemd service stop/start and a master-process crash |
| Authentication | Missing, fabricated and revoked tokens returned 401 |
| Authorization | Another user received 404 on read, update, delete and image access |
| Validation | Negative stock quantity returned 400 |
| S3 | PNG uploaded, normalized JPEG retrieved through authenticated API, real encrypted object observed, object removed on image deletion |
| Database security | Actual connection used restricted `stockroom_app`; no schema CREATE privilege; TLS connection observed |
| Manual recovery | Application unavailable while stopped; same authenticated record returned after restart |
| Automatic recovery | Gunicorn master killed; systemd restart count increased; readiness and original record returned |
| Logging | Active CloudWatch Agent and actual request/Gunicorn lifecycle events found in the instance log stream |

The raw JSON records individual UTC timestamps and assertions. The infrastructure capture records database non-public accessibility, SG source restrictions, S3 public-access blocks and encryption. Those configuration checks are not represented as an external internet penetration test. Large-upload rejection, rate-limit checks, expiry and mocked outage scenarios are covered locally; no claim is made that every local case was repeated against AWS.

The first AWS attempt passed through manual recovery but encountered an unsupported `systemctl --kill-whom` option at the automatic recovery step. The command was corrected for Ubuntu to `--kill-who`, and the final full run passed. The original failed SSM command remains in the lab's command history; the final evidence corresponds to the successful rerun.

Evidence archive exported from private S3 to the student's local Downloads folder: `stockroom-aws-evidence.zip`. It contains only sanitized tests, as-built metadata and the public HTTPS certificate. Passwords, access keys, bearer tokens and private certificate keys are excluded.
