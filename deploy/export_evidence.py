"""EC2/SSM-only: export sanitized as-built metadata and tests to private S3."""
import json
import os
import subprocess
import sys
import urllib.request
import zipfile
from datetime import datetime, timezone
from pathlib import Path

import boto3
from dotenv import load_dotenv

load_dotenv('/etc/stockroom.env')
REGION = 'us-east-1'
directory = Path('/opt/stockroom/instance/evidence')
directory.mkdir(exist_ok=True)
s3 = boto3.client('s3', region_name=REGION)
ec2 = boto3.client('ec2', region_name=REGION)
rds = boto3.client('rds', region_name=REGION)
logs = boto3.client('logs', region_name=REGION)


def metadata(path):
    req = urllib.request.Request('http://169.254.169.254/latest/api/token', method='PUT',
                                 headers={'X-aws-ec2-metadata-token-ttl-seconds': '60'})
    token = urllib.request.urlopen(req, timeout=5).read().decode()
    req = urllib.request.Request('http://169.254.169.254/latest/meta-data/' + path,
                                 headers={'X-aws-ec2-metadata-token': token})
    return urllib.request.urlopen(req, timeout=5).read().decode()


def main():
    instance_id = metadata('instance-id')
    instance = ec2.describe_instances(InstanceIds=[instance_id])['Reservations'][0]['Instances'][0]
    database = next(d for d in rds.describe_db_instances()['DBInstances'] if d['DBInstanceIdentifier'].startswith('stockroom-db-'))
    groups = ec2.describe_security_groups(GroupIds=[g['GroupId'] for g in instance['SecurityGroups']]
        + [g['VpcSecurityGroupId'] for g in database['VpcSecurityGroups']])['SecurityGroups']
    safe_groups = []
    for group in groups:
        inbound = []
        for rule in group['IpPermissions']:
            inbound.append(dict(protocol=rule['IpProtocol'], from_port=rule.get('FromPort'), to_port=rule.get('ToPort'),
                                # Do not publish the student's home IP address.
                                ipv4_sources=['student public IPv4 /32' for _ in rule.get('IpRanges', [])],
                                source_groups=[g['GroupId'] for g in rule.get('UserIdGroupPairs', [])]))
        safe_groups.append(dict(id=group['GroupId'], name=group['GroupName'], inbound=inbound))
    bucket = os.environ['S3_BUCKET']
    block = s3.get_public_access_block(Bucket=bucket)['PublicAccessBlockConfiguration']
    encryption = s3.get_bucket_encryption(Bucket=bucket)['ServerSideEncryptionConfiguration']
    agent = subprocess.check_output(['systemctl', 'is-active', 'amazon-cloudwatch-agent'], text=True).strip()
    log_streams = logs.describe_log_streams(logGroupName='/stockroom/application', logStreamNamePrefix=instance_id)['logStreams']
    samples = []
    if log_streams:
        events = logs.get_log_events(logGroupName='/stockroom/application', logStreamName=log_streams[0]['logStreamName'],
                                     limit=8, startFromHead=False)['events']
        samples = [dict(timestamp=e['timestamp'], message=e['message']) for e in events]
    commit = subprocess.check_output(['git', '-C', '/opt/stockroom', 'rev-parse', 'HEAD'], text=True).strip()
    details = dict(
        captured_at=datetime.now(timezone.utc).isoformat(), region=REGION, application_commit=commit,
        ec2=dict(instance_id=instance_id, instance_type=instance['InstanceType'], ami=instance['ImageId'],
                 vpc=instance['VpcId'], subnet=instance['SubnetId'], availability_zone=instance['Placement']['AvailabilityZone'],
                 public_ip=instance.get('PublicIpAddress'), metadata_tokens=instance['MetadataOptions']['HttpTokens'],
                 instance_profile=instance['IamInstanceProfile']['Arn'].rsplit('/', 1)[-1],
                 root_volume_delete_on_termination=all(v['Ebs']['DeleteOnTermination'] for v in instance['BlockDeviceMappings'])),
        rds={k: database[k] for k in ['DBInstanceIdentifier', 'DBInstanceClass', 'Engine', 'EngineVersion', 'DBInstanceStatus',
                                      'AllocatedStorage', 'StorageType', 'StorageEncrypted', 'MultiAZ', 'PubliclyAccessible', 'MonitoringInterval']},
        db_subnet_group=database['DBSubnetGroup']['DBSubnetGroupName'],
        security_groups=safe_groups, s3=dict(bucket=bucket, block_public_access=block, encryption=encryption),
        cloudwatch=dict(agent_status=agent, group='/stockroom/application', stream_count=len(log_streams),
                        sampled_log_events=len(samples),
                        request_events_observed=sum('request_id=' in e['message'] for e in samples), sample_events=samples),
        https=dict(certificate_type='self-signed lab certificate', listener=443,
                   certificate_details=subprocess.check_output(['openssl', 'x509', '-in', '/etc/nginx/stockroom.crt',
                                                               '-noout', '-dates', '-fingerprint', '-sha256'], text=True).strip()),
    )
    (directory / 'as-built.json').write_text(json.dumps(details, indent=2))
    cert = Path('/etc/nginx/stockroom.crt').read_bytes()
    (directory / 'stockroom.crt').write_bytes(cert)
    archive = directory / 'stockroom-aws-evidence.zip'
    with zipfile.ZipFile(archive, 'w', zipfile.ZIP_DEFLATED) as output:
        for name in ['aws-tests.json', 'as-built.json', 'stockroom.crt']:
            output.write(directory / name, name)
    s3.upload_file(str(archive), bucket, 'evidence/stockroom-aws-evidence.zip', ExtraArgs={'ServerSideEncryption': 'AES256'})
    s3.upload_file(str(directory / 'as-built.json'), bucket, 'evidence/as-built.json', ExtraArgs={'ServerSideEncryption': 'AES256'})
    print('Sanitized evidence export complete.')
    print('Private bucket:', bucket)
    print('Download object: evidence/stockroom-aws-evidence.zip')
    print('CloudWatch agent:', agent, '; real request events observed:', len(samples))
    print('Application commit:', commit)
    print('No AWS credentials, passwords, bearer tokens or private keys are included.')


if __name__ == '__main__':
    main()
