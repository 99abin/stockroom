# Local validation report

Date: 10 December 2026. Environment: Python 3.10.12, SQLite, local file storage, Linux, Chrome through Playwright. These are local checks, not AWS evidence.

| Check | Actual result |
| --- | --- |
| `python -m pytest -q` | 30 passed |
| `node --check stockroom/static/app.js` | Passed |
| `python -m pip check` | No broken requirements |
| Python compile check | Passed for application, deployment preflight and tests |
| Browser registration/login | Passed with disposable local account |
| Browser product creation + PNG upload | Passed; JPEG thumbnail displayed |
| Browser quantity update | Passed; quantity 12 → 3, status changed to low stock, value $186.00 → $46.50 |
| Browser page reload | Product and authentication persisted |
| Browser activity | Product creation, image upload and quantity change recorded |
| Browser deletion and logout/re-login | Passed; deleted product disappears and account can sign in again |
| Desktop visual inspection | Inspected screenshot at 1280px width |
| Mobile visual inspection | Inspected screenshot at 390px width; no document overflow after fix; product table scrolls within its container |
| Real Gunicorn stop/restart | Endpoint unavailable while stopped; same product ID/SKU/quantity accessible with existing session after restart |

The browser check identified and corrected a modern HTML pattern incompatibility in the SKU field and an offscreen accessibility label causing mobile page overflow. Screenshots/traces contain local test state and are excluded from Git by default.

Subsequently, the app was deployed to real EC2, RDS PostgreSQL, private S3 and CloudWatch. The separate live run passed 32 checks; see [AWS_RESULTS.md](AWS_RESULTS.md) and [AS_BUILT.md](AS_BUILT.md). The local mocked tests remain local engineering checks and are not used as substitutes for AWS evidence. Whole-session destruction/redeployment was not tested.
