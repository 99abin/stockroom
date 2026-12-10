# 3–5 minute video plan

Target approximately 4 minutes. Record while the lab is active, after all required evidence has been exported. Use prepared browser/Console tabs; hide credentials, account menus, LabIDEURL, and terminal history containing secrets. Show the actual deployed app, not a local page labelled AWS.

| Time | Demonstration | Explanation |
| --- | --- | --- |
| 0:00–0:25 | Title, purpose, architecture diagram | Stockroom manages products and images; state real services deployed |
| 0:25–1:20 | Login, create product, upload image, edit quantity, filter, delete disposable product | Explain functionality, stock alerts, and separate user inventories |
| 1:20–2:10 | EC2, private RDS, private S3, CloudWatch events in Console | EC2 runs API; RDS stores relational records; S3 stores images; CloudWatch records requests |
| 2:10–2:45 | Missing token 401 and cross-user 404; show relevant SG rules | Authentication proves identity; authorization checks ownership; SGs control network access |
| 2:45–3:35 | Stop app, show failure, start app, retrieve same product | API process recovers; record survives in separate database; distinguish this from lab deletion |
| 3:35–4:15 | Diagram, trade-offs, repository/tests/evidence | One EC2 is a failure point; RDS Single-AZ is not highly available; private S3 requires role permissions; sandbox deletes everything |

Explain unfamiliar concepts in your own words. A REST API accepts HTTP requests such as POST to create a product. RDS stores structured rows and relationships; S3 stores file objects. An instance profile lets the server use temporary AWS credentials without embedding access keys. A security group is a network firewall; it does not replace login/ownership checks.

## Final grading check

- AWS deployment (25): real endpoint, EC2/RDS/S3/CloudWatch evidence, region and sandbox fit.
- Architecture (20): final as-built diagram, communication paths, networking, service choices/trade-offs.
- Functionality (20): actual CRUD, login, image upload, inventory summaries.
- Security/testing (15): functional, persistence, denied-access, failure/recovery results.
- Documentation (10): public repository, dependencies, API/deploy/cleanup instructions, sanitized evidence.
- Demo/understanding (10): 3–5 minute accessible video with clear explanation.

Submit according to the lecturer's format: `NIU_NamaLengkap_CC.pdf` or `.zip`, replacing NIU/name with your own. Include public repository/video links and verify both in a signed-out/incognito browser. Deadline from assignment: **10 December 2026, 23:59 WIB**. Keep exported evidence outside the temporary AWS environment, then clean up.

## Where to put the final video link

Upload the recording so the lecturer can access it without signing in. Replace the entire contents of the root `VIDEO_LINK.txt` file with that one public HTTPS URL. The submission cover links to this file, and `tools/build_submission.py` embeds the URL directly into the ZIP cover. Do not repeat the URL manually across multiple documents.
