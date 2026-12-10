# Evidence collection

AWS has not been deployed or tested yet. Do not submit local results as AWS evidence.

Capture real results following ../TESTING.md, before the sandbox expires. Store raw screenshots and logs privately first, redact credentials and personal data, then explicitly add only reviewed files to Git. This directory ignores evidence by default to prevent accidental disclosure.

Recommended files: architecture-as-built, EC2-running, RDS-private, S3-private, functional-create-read-update-delete, persistence-before-after, unauthorized-401, ownership-404, database-SG, failure-response, recovery-response, CloudWatch-request-logs. Screenshots should show a timestamp and enough context to identify the actual test.
