#!/usr/bin/env python3
"""Read-only Learner Lab checks. No credentials or account IDs are printed."""
import boto3
from botocore.config import Config
from botocore.exceptions import BotoCoreError, ClientError

REGION = 'us-east-1'
session = boto3.Session(region_name=REGION)
config = Config(connect_timeout=5, read_timeout=10, retries={'max_attempts': 1})


def check(label, service, method, **kwargs):
    try:
        result = getattr(session.client(service, config=config), method)(**kwargs)
        print(f'PASS {label}')
        return result
    except ClientError as error:
        print(f'UNVERIFIED {label}: {error.response["Error"]["Code"]}')
    except BotoCoreError as error:
        print(f'UNVERIFIED {label}: {type(error).__name__}')
    return None


if __name__ == '__main__':
    print('Stockroom sandbox preflight — us-east-1 — read-only')
    check('AWS session', 'sts', 'get_caller_identity')
    vpcs = check('VPC inspection', 'ec2', 'describe_vpcs')
    if vpcs:
        print(f'  Visible VPCs: {len(vpcs["Vpcs"])}; defaults: {sum(v.get("IsDefault", False) for v in vpcs["Vpcs"])}')
    check('Subnet inspection', 'ec2', 'describe_subnets')
    check('Route table inspection', 'ec2', 'describe_route_tables')
    check('Internet gateway inspection', 'ec2', 'describe_internet_gateways')
    check('Security group inspection', 'ec2', 'describe_security_groups')
    check('Existing key pair', 'ec2', 'describe_key_pairs', KeyNames=['vockey'])
    check('Lab instance profile', 'iam', 'get_instance_profile', InstanceProfileName='LabInstanceProfile')
    check('RDS engine inspection', 'rds', 'describe_db_engine_versions', Engine='postgres', MaxRecords=20)
    check('RDS instance option inspection', 'rds', 'describe_orderable_db_instance_options',
          Engine='postgres', DBInstanceClass='db.t3.micro', MaxRecords=20)
    check('S3 listing', 's3', 'list_buckets')
    check('CloudWatch Logs inspection', 'logs', 'describe_log_groups', logGroupNamePrefix='/stockroom', limit=5)
    print('PASS means this read action worked. It does NOT prove create, attach-role, networking, or data-plane permissions.')
    print('Next: inspect Console networking and perform controlled deployment checks described in docs/DEPLOYMENT.md.')
