# Reviewed AWS evidence

Captured on 10 December 2026 and exported outside the temporary Learner Lab.

- `aws-tests.json`: 32 passing real EC2/RDS/S3 checks with UTC timestamps.
- `as-built.json`: actual AWS resource/network/storage configuration and sampled CloudWatch events. Its original request-events field counts eight total log entries; two contain request IDs. See ../AS_BUILT.md for the distinction.
- `stockroom.crt`: public self-signed HTTPS certificate; no private key.
- `aws-dashboard.png`: application-only capture of the live EC2 dashboard, with three sample products; browser chrome and personal tabs excluded.

These files were reviewed before being explicitly added to Git. No access keys, passwords, bearer tokens, private keys, LabIDEURL or student's public source IP are included. Newly captured evidence remains ignored by default until reviewed.

See ../AWS_RESULTS.md and ../AS_BUILT.md for interpretation and limitations. The original downloaded archive remains in the student's local Downloads folder as `stockroom-aws-evidence.zip`.
