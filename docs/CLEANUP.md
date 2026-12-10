# Cleanup after evidence and video

Confirm screenshots/logs/video/source have been saved outside the lab before cleanup. Do not rely on a live endpoint for grading after the sandbox expires. Stop/delete only resources you created for this project; preserve lab-provided IAM roles, instance profiles, key pairs, VPCs, and subnets.

1. Delete the project RDS instance. Disable deletion protection if you enabled it. For this disposable lab choose **no final snapshot** and delete retained automated backups where available, after confirming the assignment evidence is exported. Stopping RDS alone is temporary and storage may still incur charges. Wait until deletion completes.
2. Terminate the project EC2 instance (stopping alone can retain billable EBS). Confirm its root volume is deleted and remove any project-created detached volumes/snapshots. Release only project-owned Elastic IPs if any were created (none are needed by this design).
3. Empty the project S3 bucket, then delete it. If versioning was enabled, remove all versions and delete markers, and abort incomplete multipart uploads; ordinary object deletion is insufficient.
4. Delete `/stockroom/application` in CloudWatch Logs if no longer needed. Delete only project-created alarms or extra logs. No custom alarm is required by this repository.
5. Delete project-created DB subnet groups and security groups after RDS/EC2 network interfaces are gone. If AWS reports dependencies, inspect the referencing resources; do not delete lab-owned networks to force removal.
6. Confirm EC2, RDS, S3, CloudWatch, EBS/snapshots, and any IP allocations have no remaining project resources. Record the cleanup UTC timestamp and Console evidence. Do not treat a failed delete operation as successful cleanup.
7. Stop/end the lab using its normal controls after the project resources and evidence are handled. Session deletion destroys data; database and image persistence do not extend past it.

The public GitHub repository and demo video should remain available to the lecturer. Never publish `.env`, private keys, database dumps containing tokens, or unredacted authentication evidence. If a real secret is accidentally published, rotate/revoke it and remove it from Git history; simply deleting the current file is insufficient.
