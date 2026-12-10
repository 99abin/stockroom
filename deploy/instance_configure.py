"""EC2-only configuration. Secrets stay in private storage and protected files."""
import json
import os
import subprocess
import sys
import time
import urllib.request
from pathlib import Path
from urllib.parse import quote

import boto3
import psycopg
from psycopg import sql

sys.path.insert(0, '/opt/stockroom')


def main(bucket):
    s3 = boto3.client('s3', region_name='us-east-1')
    config = json.loads(s3.get_object(Bucket=bucket, Key='bootstrap/config.json')['Body'].read())
    db_id = config['db_id']
    rds = boto3.client('rds', region_name='us-east-1')
    print('Waiting for RDS availability; credentials are not logged.', flush=True)
    for _ in range(120):
        database = rds.describe_db_instances(DBInstanceIdentifier=db_id)['DBInstances'][0]
        if database['DBInstanceStatus'] == 'available':
            break
        time.sleep(15)
    else:
        raise RuntimeError('RDS did not become available')
    endpoint = database['Endpoint']['Address']
    # Verify the RDS hostname and certificate against the AWS regional CA bundle.
    ca = Path('/opt/stockroom/instance/rds-ca.pem')
    urllib.request.urlretrieve('https://truststore.pki.rds.amazonaws.com/us-east-1/us-east-1-bundle.pem', ca)
    params = dict(host=endpoint, port=5432, dbname='stockroom', user='stockroom_admin',
                  password=config['master_password'], sslmode='verify-full', sslrootcert=str(ca), connect_timeout=10)
    master_url = (f'postgresql+psycopg://stockroom_admin:{quote(config["master_password"], safe="")}@{endpoint}:5432/'
                  f'stockroom?sslmode=verify-full&sslrootcert={ca}&connect_timeout=5')
    os.environ['DATABASE_URL'] = master_url
    os.environ['STORAGE_BACKEND'] = 's3'
    os.environ['S3_BUCKET'] = bucket
    from stockroom import create_app
    from stockroom.models import db
    app = create_app()
    with app.app_context():
        db.create_all()
    with psycopg.connect(**params, autocommit=True) as connection:
        exists = connection.execute("SELECT 1 FROM pg_roles WHERE rolname = 'stockroom_app'").fetchone()
        if exists:
            connection.execute(sql.SQL('ALTER ROLE stockroom_app PASSWORD {}').format(sql.Literal(config['app_password'])))
        else:
            connection.execute(sql.SQL('CREATE ROLE stockroom_app LOGIN PASSWORD {}').format(sql.Literal(config['app_password'])))
        connection.execute('GRANT CONNECT ON DATABASE stockroom TO stockroom_app')
        connection.execute('GRANT USAGE ON SCHEMA public TO stockroom_app')
        connection.execute('GRANT SELECT, INSERT, UPDATE, DELETE ON ALL TABLES IN SCHEMA public TO stockroom_app')
        connection.execute('GRANT USAGE, SELECT ON ALL SEQUENCES IN SCHEMA public TO stockroom_app')
    url = (f'postgresql+psycopg://stockroom_app:{quote(config["app_password"], safe="")}@{endpoint}:5432/'
           f'stockroom?sslmode=verify-full&sslrootcert={ca}&connect_timeout=5')
    # Create with restrictive permissions before writing any secret bytes.
    fd = os.open('/etc/stockroom.env', os.O_WRONLY | os.O_CREAT | os.O_TRUNC, 0o600)
    with os.fdopen(fd, 'w') as file:
        file.write(f"DATABASE_URL='{url}'\nSTORAGE_BACKEND=s3\nS3_BUCKET={bucket}\nAWS_DEFAULT_REGION=us-east-1\nTRUST_PROXY=1\nLOG_LEVEL=INFO\n")
    # IMDSv2 provides the actual public IP without a third-party lookup.
    request = urllib.request.Request('http://169.254.169.254/latest/api/token', method='PUT',
                                     headers={'X-aws-ec2-metadata-token-ttl-seconds': '60'})
    metadata_token = urllib.request.urlopen(request, timeout=5).read().decode()
    request = urllib.request.Request('http://169.254.169.254/latest/meta-data/public-ipv4',
                                     headers={'X-aws-ec2-metadata-token': metadata_token})
    public_ip = urllib.request.urlopen(request, timeout=5).read().decode().strip()
    subprocess.run(['openssl', 'req', '-x509', '-nodes', '-days', '2', '-newkey', 'rsa:2048',
                    '-keyout', '/etc/nginx/stockroom.key', '-out', '/etc/nginx/stockroom.crt',
                    '-subj', '/CN=Stockroom Lab', '-addext', f'subjectAltName=IP:{public_ip}'],
                   check=True, stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL)
    os.chmod('/etc/nginx/stockroom.key', 0o600)
    print('Database initialized, limited runtime user configured, HTTPS certificate created.', flush=True)


if __name__ == '__main__':
    main(sys.argv[1])
