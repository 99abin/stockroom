"""Provision this assignment in the current Learner Lab, never a personal account.

Run in the authenticated Lab IDE/CloudShell. Private state goes outside the repo.
No credentials, database passwords, or user-data secrets are printed.
"""
import argparse
import ipaddress
import json
import os
import secrets
import string
from pathlib import Path

import boto3
from botocore.config import Config
from botocore.exceptions import ClientError

REGION = 'us-east-1'
ROOT = Path(__file__).resolve().parent
STATE_DIR = Path.home() / '.stockroom-deployment'
STATE_FILE = STATE_DIR / 'state.json'
STATE_DIR.mkdir(mode=0o700, exist_ok=True)
state = json.loads(STATE_FILE.read_text()) if STATE_FILE.exists() else {}
config = Config(connect_timeout=10, read_timeout=30, retries={'max_attempts': 3})
ec2 = boto3.client('ec2', region_name=REGION, config=config)
rds = boto3.client('rds', region_name=REGION, config=config)
s3 = boto3.client('s3', region_name=REGION, config=config)
ssm = boto3.client('ssm', region_name=REGION, config=config)
tags = [{'Key': 'Project', 'Value': 'stockroom'}]


def save():
    fd = os.open(STATE_FILE, os.O_WRONLY | os.O_CREAT | os.O_TRUNC, 0o600)
    with os.fdopen(fd, 'w') as file:
        json.dump(state, file)


def log(message):
    print(message, flush=True)


def inspect():
    identity = boto3.client('sts', region_name=REGION).get_caller_identity()
    if ':assumed-role/' not in identity['Arn'] and ':user/' not in identity['Arn']:
        raise RuntimeError('Unexpected identity type; use the lab session')
    vpcs = ec2.describe_vpcs(Filters=[{'Name': 'is-default', 'Values': ['true']}])['Vpcs']
    if len(vpcs) != 1:
        raise RuntimeError('Expected one existing default VPC')
    vpc = vpcs[0]['VpcId']
    subnets = ec2.describe_subnets(Filters=[{'Name': 'vpc-id', 'Values': [vpc]}])['Subnets']
    if len({s['AvailabilityZone'] for s in subnets}) < 2:
        raise RuntimeError('Two Availability Zones are required')
    routes = ec2.describe_route_tables(Filters=[{'Name': 'vpc-id', 'Values': [vpc]}])['RouteTables']
    main = next(t for t in routes if any(a.get('Main') for a in t['Associations']))
    if not any(r.get('DestinationCidrBlock') == '0.0.0.0/0' and r.get('GatewayId', '').startswith('igw-') and r['State'] == 'active' for r in main['Routes']):
        raise RuntimeError('Default route does not lead to an active internet gateway')
    profile = boto3.client('iam', region_name=REGION).get_instance_profile(InstanceProfileName='LabInstanceProfile')
    if not profile['InstanceProfile']['Roles']:
        raise RuntimeError('Lab instance profile has no role')
    options = rds.get_paginator('describe_orderable_db_instance_options').paginate(Engine='postgres', DBInstanceClass='db.t3.micro')
    versions = {o['EngineVersion'] for p in options for o in p['OrderableDBInstanceOptions']
                if o['StorageType'] == 'gp2' and o['EngineVersion'].startswith('16.') and all(v.isdigit() for v in o['EngineVersion'].split('.'))}
    if not versions:
        raise RuntimeError('No PostgreSQL 16 db.t3.micro gp2 option')
    version = max(versions, key=lambda s: tuple(map(int, s.split('.'))))
    images = ec2.describe_images(Owners=['099720109477'], Filters=[
        {'Name': 'name', 'Values': ['ubuntu/images/hvm-ssd/ubuntu-jammy-22.04-amd64-server-*']},
        {'Name': 'state', 'Values': ['available']}, {'Name': 'architecture', 'Values': ['x86_64']}])['Images']
    image = max(images, key=lambda i: i['CreationDate'])
    state.update(vpc=vpc, subnet_ids=[s['SubnetId'] for s in sorted(subnets, key=lambda s: s['AvailabilityZone'])],
                 ami=image['ImageId'], root_device=image['RootDeviceName'], engine_version=version)
    save()
    log(f'PASS default VPC {vpc}: {len(subnets)} subnets, active internet route, LabInstanceProfile, Ubuntu AMI, PostgreSQL {version}')


def provision(client_ip):
    network = str(ipaddress.ip_network(client_ip + '/32'))
    inspect()
    if 'suffix' not in state:
        state.update(suffix=secrets.token_hex(4), master_password=secrets.token_urlsafe(30), app_password=secrets.token_urlsafe(30))
        save()
    suffix = state['suffix']
    for field, name in [('web_sg', 'stockroom-web'), ('db_sg', 'stockroom-db')]:
        if field not in state:
            group = ec2.create_security_group(GroupName=name, Description=f'Stockroom {field}', VpcId=state['vpc'],
                                               TagSpecifications=[{'ResourceType': 'security-group', 'Tags': tags}])
            state[field] = group['GroupId']; save()
    if not state.get('rules_configured'):
        ec2.authorize_security_group_ingress(GroupId=state['web_sg'], IpPermissions=[
            {'IpProtocol': 'tcp', 'FromPort': port, 'ToPort': port,
             'IpRanges': [{'CidrIp': network, 'Description': 'Student device only'}]} for port in [22, 443]])
        ec2.authorize_security_group_ingress(GroupId=state['db_sg'], IpPermissions=[
            {'IpProtocol': 'tcp', 'FromPort': 5432, 'ToPort': 5432, 'UserIdGroupPairs': [{'GroupId': state['web_sg']}]}])
        state['rules_configured'] = True; state['client_cidr'] = network; save()
        log('PASS security groups: 22/443 restricted to student IP; PostgreSQL only from web group')
    if 'bucket' not in state:
        bucket = 'stockroom-lab-' + suffix
        s3.create_bucket(Bucket=bucket)
        state['bucket'] = bucket; save()
        s3.put_public_access_block(Bucket=bucket, PublicAccessBlockConfiguration={
            'BlockPublicAcls': True, 'IgnorePublicAcls': True, 'BlockPublicPolicy': True, 'RestrictPublicBuckets': True})
        s3.put_bucket_encryption(Bucket=bucket, ServerSideEncryptionConfiguration={'Rules': [
            {'ApplyServerSideEncryptionByDefault': {'SSEAlgorithm': 'AES256'}}]})
        s3.put_bucket_tagging(Bucket=bucket, Tagging={'TagSet': tags})
        s3.put_object(Bucket=bucket, Key='bootstrap/permission-test', Body=b'ok', ServerSideEncryption='AES256')
        assert s3.get_object(Bucket=bucket, Key='bootstrap/permission-test')['Body'].read() == b'ok'
        s3.delete_object(Bucket=bucket, Key='bootstrap/permission-test')
        log('PASS private encrypted S3 bucket; real put/get/delete succeeded')
    bucket = state['bucket']
    if 'db_id' not in state:
        group = 'stockroom-subnets-' + suffix
        rds.create_db_subnet_group(DBSubnetGroupName=group, DBSubnetGroupDescription='Stockroom existing default VPC subnets',
                                   SubnetIds=state['subnet_ids'], Tags=tags)
        state['db_subnet_group'] = group; save()
        db_id = 'stockroom-db-' + suffix
        rds.create_db_instance(DBInstanceIdentifier=db_id, DBInstanceClass='db.t3.micro', Engine='postgres',
            EngineVersion=state['engine_version'], MasterUsername='stockroom_admin', MasterUserPassword=state['master_password'],
            DBName='stockroom', AllocatedStorage=20, StorageType='gp2', MultiAZ=False, PubliclyAccessible=False,
            VpcSecurityGroupIds=[state['db_sg']], DBSubnetGroupName=group, MonitoringInterval=0,
            BackupRetentionPeriod=0, StorageEncrypted=True, AutoMinorVersionUpgrade=True, DeletionProtection=False, Tags=tags)
        state['db_id'] = db_id; save(); log('STARTED private Single-AZ RDS PostgreSQL db.t3.micro / 20 GB gp2')
    payload = dict(db_id=state['db_id'], master_password=state['master_password'], app_password=state['app_password'])
    s3.put_object(Bucket=bucket, Key='bootstrap/config.json', Body=json.dumps(payload).encode(), ServerSideEncryption='AES256')
    bundle = ROOT.parent / 'source.bundle'
    if not bundle.is_file():
        raise RuntimeError('source.bundle is required for private S3 source installation')
    s3.upload_file(str(bundle), bucket, 'bootstrap/source.bundle', ExtraArgs={'ServerSideEncryption': 'AES256'})
    for filename in ['lab_bootstrap.sh', 'instance_configure.py']:
        s3.put_object(Bucket=bucket, Key='bootstrap/' + filename, Body=(ROOT / filename).read_bytes(), ServerSideEncryption='AES256')
    if 'instance_id' not in state:
        userdata = f'''#!/bin/bash
set -euo pipefail
export DEBIAN_FRONTEND=noninteractive
apt-get update
apt-get install -y python3-boto3
python3 - <<'PY'
import boto3
s3=boto3.client('s3',region_name='us-east-1')
for key,path in [('lab_bootstrap.sh','/tmp/stockroom-bootstrap.sh'),('instance_configure.py','/tmp/stockroom-instance-configure.py')]:
    s3.download_file('{bucket}','bootstrap/'+key,path)
PY
bash /tmp/stockroom-bootstrap.sh '{bucket}'
'''
        result = ec2.run_instances(ImageId=state['ami'], InstanceType='t3.micro', MinCount=1, MaxCount=1,
            KeyName='vockey', IamInstanceProfile={'Name': 'LabInstanceProfile'},
            NetworkInterfaces=[{'DeviceIndex': 0, 'SubnetId': state['subnet_ids'][0], 'Groups': [state['web_sg']],
                                'AssociatePublicIpAddress': True, 'DeleteOnTermination': True}],
            BlockDeviceMappings=[{'DeviceName': state['root_device'], 'Ebs': {'VolumeSize': 12, 'VolumeType': 'gp2', 'DeleteOnTermination': True}}],
            MetadataOptions={'HttpTokens': 'required', 'HttpEndpoint': 'enabled', 'HttpPutResponseHopLimit': 1},
            TagSpecifications=[{'ResourceType': 'instance', 'Tags': tags + [{'Key': 'Name', 'Value': 'stockroom-web'}]}], UserData=userdata)
        state['instance_id'] = result['Instances'][0]['InstanceId']; save()
        log('STARTED EC2 t3.micro / Ubuntu 22.04 / 12 GB gp2 / IMDSv2 / LabInstanceProfile')
    status()


def status():
    if 'db_id' in state:
        database = rds.describe_db_instances(DBInstanceIdentifier=state['db_id'])['DBInstances'][0]
        log(f'RDS {state["db_id"]}: {database["DBInstanceStatus"]}; public={database["PubliclyAccessible"]}; encrypted={database["StorageEncrypted"]}')
    if 'instance_id' in state:
        instance = ec2.describe_instances(InstanceIds=[state['instance_id']])['Reservations'][0]['Instances'][0]
        log(f'EC2 {state["instance_id"]}: {instance["State"]["Name"]}; IP={instance.get("PublicIpAddress", "pending")}')
        state['public_ip'] = instance.get('PublicIpAddress'); save()
        managed = ssm.describe_instance_information(Filters=[{'Key': 'InstanceIds', 'Values': [state['instance_id']]}])['InstanceInformationList']
        log('SSM: ' + (managed[0]['PingStatus'] if managed else 'not registered yet'))
    log('Private recovery state: ~/.stockroom-deployment/state.json (never publish this file)')


if __name__ == '__main__':
    parser = argparse.ArgumentParser()
    parser.add_argument('action', choices=['inspect', 'provision', 'status'])
    parser.add_argument('--client-ip')
    args = parser.parse_args()
    try:
        if args.action == 'inspect': inspect()
        elif args.action == 'status': status()
        else:
            if not args.client_ip: raise RuntimeError('--client-ip is required')
            provision(args.client_ip)
    except ClientError as error:
        log('AWS ACTION FAILED: ' + error.operation_name + ' / ' + error.response['Error']['Code'])
        log('Progress is saved; inspect the permission/configuration issue before retrying. No secrets were printed.')
        raise SystemExit(1)
