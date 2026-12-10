# Cloud Computing Final Assignment — Stockroom

**Public repository:** https://github.com/99abin/stockroom

**Video:** [Open the demonstration](<https://drive.google.com/drive/folders/1cW_dcccAm2ZyWFZdL-8SSpBynonzY4iF?usp=sharing>)

The video URL is maintained in one place: `VIDEO_LINK.txt`. Replace its entire contents with your public 3–5 minute video URL. No other link placeholders need editing. The ZIP builder embeds that URL directly in the submission cover.

For an offline cover and readable architecture image, open [START_HERE.html](START_HERE.html) in a browser. Application source, configuration, documentation and testing evidence are included in this repository.

## Deliverables

| Required item | Included location |
| --- | --- |
| Public repository link | This page and START_HERE.html |
| Complete application source | `stockroom/` |
| Dependency lists | `requirements.txt`, `requirements-dev.txt` |
| Setup and configuration files | `.env.example`, `deploy/`, `.github/workflows/tests.yml` |
| Commit history | Public GitHub history; submission ZIP additionally includes `COMMIT_HISTORY.txt` and `repository-history.bundle` |
| README and service choices/trade-offs | [README.md](README.md) |
| Final as-built architecture | [AS_BUILT.md](docs/AS_BUILT.md), [offline SVG diagram](docs/architecture.svg), [raw AWS metadata](docs/evidence/as-built.json) |
| API endpoint documentation | [API.md](docs/API.md) |
| Deployment/redeployment instructions | [Automated deployment](docs/AUTOMATED_DEPLOYMENT.md), [manual alternative](docs/DEPLOYMENT.md) |
| Cleanup instructions | [CLEANUP.md](docs/CLEANUP.md) |
| Actual AWS test results | [AWS_RESULTS.md](docs/AWS_RESULTS.md), [32 passing live checks with timestamps](docs/evidence/aws-tests.json) |
| Application screenshot | [AWS dashboard](docs/evidence/aws-dashboard.png) |
| CloudWatch/network/storage evidence | [Sanitized as-built capture](docs/evidence/as-built.json) |
| Local test suite and validation | `tests/`, [VALIDATION.md](docs/VALIDATION.md) |
| Video demonstration link | [VIDEO_LINK.txt](VIDEO_LINK.txt) |
| Video plan | [DEMO.md](docs/DEMO.md) |

## Deployment and evidence context

The application was deployed to real EC2, RDS PostgreSQL, private S3 and CloudWatch in `us-east-1` on 10 December 2026. The final live run passed 32 checks, including functional operations, authentication/ownership rejection, RDS persistence, actual S3 file operations and application failure/recovery. Thirty local automated tests also passed during development.

The original AWS Academy session later displayed `00:00:00`, and the student reported ending the lab. The recorded endpoint and resource IDs are **historical deployment evidence**, not a promise of a currently running service. Resource deletion after session end has not been independently rechecked. A live endpoint is not needed to inspect the exported tests, screenshot and architecture in this ZIP.

The 3–5 minute video must demonstrate an active AWS deployment. If recording in a new session, redeploy first and explain any changed endpoint/resource IDs; retain the original timestamped evidence as evidence of the original session. Do not present the expired endpoint as live.

## Create the submission ZIP

1. Replace the contents of `VIDEO_LINK.txt` with the public video URL.
2. Run `python3 tools/build_submission.py` from the repository root. It checks the required files, video URL, evidence results and common credential patterns, then builds `dist/Stockroom_CC.zip`.
3. Rename the finished ZIP to the lecturer's required `NIU_NamaLengkap_CC.zip`, using your actual NIU and full name. These identity details have not been supplied and are not invented in this package.

A preview can be created before recording with `python3 tools/build_submission.py --allow-placeholder`; it is named `Stockroom_CC_PREVIEW.zip` so it is not mistaken for the final package. GitHub's Download ZIP includes the repository files and video-link file, but omits Git history metadata; the supplied ZIP builder adds a portable history bundle and readable log.

The builder copies tracked project files and the saved evidence, not `.git` configuration, `.env`, credentials, private keys, virtual environments, local databases or temporary browser files. It validates URL format but cannot prove the video is public or 3–5 minutes long: check the video in a signed-out browser before submitting.

## Inspect the preserved Git history

Inside the generated ZIP, `COMMIT_HISTORY.txt` is a readable log. To restore a repository with its commit history from the included bundle:

```bash
git clone repository-history.bundle stockroom-history
```

The history bundle is generated when packaging; it is not committed back into itself. The bundle records committed history. If `VIDEO_LINK.txt` has uncommitted edits when packaging, the archive includes that edited URL file and marks the working-tree status in `PACKAGE_MANIFEST.json`.
