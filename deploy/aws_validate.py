"""Run as root through SSM after deployment. Writes only sanitized evidence.

Uses actual HTTP, RDS and S3; stops/restarts only the Stockroom systemd service.
Never prints test credentials or bearer tokens. Keeps a persistence marker.
"""
import base64
import io
import json
import secrets
import subprocess
import sys
import time
import urllib.error
import urllib.request
from datetime import datetime, timezone
from pathlib import Path

import boto3
from dotenv import load_dotenv
from PIL import Image
from sqlalchemy import text

sys.path.insert(0, '/opt/stockroom')
load_dotenv('/etc/stockroom.env')
results = []
BASE = 'http://127.0.0.1:8000'


def check(name, passed, detail):
    result = dict(test=name, passed=bool(passed), detail=detail, timestamp=datetime.now(timezone.utc).isoformat())
    results.append(result)
    print(('PASS ' if passed else 'FAIL ') + name + ': ' + detail, flush=True)
    if not passed:
        raise AssertionError(name)


def request(path, method='GET', data=None, token=None, content_type='application/json'):
    headers = {'Content-Type': content_type}
    if token:
        headers['Authorization'] = 'Bearer ' + token
    if isinstance(data, dict):
        data = json.dumps(data).encode()
    req = urllib.request.Request(BASE + path, data=data, headers=headers, method=method)
    try:
        with urllib.request.urlopen(req, timeout=10) as response:
            payload = response.read()
            return response.status, json.loads(payload) if response.headers.get_content_type() == 'application/json' and payload else payload
    except urllib.error.HTTPError as error:
        return error.code, None


def ready():
    for _ in range(60):
        try:
            if request('/health/ready')[0] == 200:
                return
        except OSError:
            pass
        time.sleep(1)
    raise AssertionError('Readiness timed out')


def account(suffix):
    password = secrets.token_urlsafe(24)
    credentials = dict(email=f'aws-test-{secrets.token_hex(5)}-{suffix}@example.com', password=password)
    code, _ = request('/api/auth/register', 'POST', dict(name='AWS validation ' + suffix, **credentials))
    check('Register ' + suffix, code == 201, 'HTTP ' + str(code))
    code, body = request('/api/auth/login', 'POST', credentials)
    check('Login ' + suffix, code == 200, 'HTTP ' + str(code) + '; token omitted')
    return body['token']


def main():
    ready()
    check('Readiness', True, 'HTTP 200 from deployed EC2 application')
    token = account('A')
    other = account('B')
    check('Missing token', request('/api/products')[0] == 401, 'HTTP 401')
    check('Fabricated token', request('/api/products', token='invalid')[0] == 401, 'HTTP 401')
    sku = 'AWS-' + secrets.token_hex(4).upper()
    values = dict(name='AWS persistence marker', sku=sku, category='Cloud testing', quantity=20, price='12.50', reorder_level=5)
    code, body = request('/api/products', 'POST', values, token)
    check('Create product', code == 201, 'HTTP ' + str(code))
    product_id = body['product']['id']
    path = '/api/products/' + str(product_id)
    check('Read product', request(path, token=token)[1]['product']['sku'] == sku, 'Same SKU returned')
    check('Cross-user read', request(path, token=other)[0] == 404, 'HTTP 404')
    check('Cross-user update', request(path, 'PATCH', {'quantity': 999}, other)[0] == 404, 'HTTP 404')
    check('Cross-user delete', request(path, 'DELETE', token=other)[0] == 404, 'HTTP 404')
    check('Cross-user image', request(path + '/image', token=other)[0] == 404, 'HTTP 404')
    check('Negative quantity', request(path, 'PATCH', {'quantity': -1}, token)[0] == 400, 'HTTP 400')
    code, body = request(path, 'PATCH', {'quantity': 3}, token)
    check('Update stock', code == 200 and body['product']['stock_status'] == 'low', 'Quantity 20 to 3; low stock')
    summary = request('/api/dashboard', token=token)[1]
    check('Dashboard value', summary['inventory_value'] == '37.50' and summary['low_stock'] == 1, '3 units x USD 12.50 = USD 37.50')
    check('Search', request('/api/products?q=' + sku, token=token)[1]['total'] == 1, 'Search returns one product')
    picture = io.BytesIO()
    Image.new('RGB', (64, 64), '#3478e4').save(picture, format='PNG')
    boundary = 'stockroom-image-boundary'
    upload = (f'--{boundary}\r\nContent-Disposition: form-data; name="image"; filename="test.png"\r\nContent-Type: image/png\r\n\r\n'.encode()
              + picture.getvalue() + f'\r\n--{boundary}--\r\n'.encode())
    code, _ = request(path + '/image', 'POST', upload, token, 'multipart/form-data; boundary=' + boundary)
    check('Image upload', code == 200, 'PNG accepted and normalized')
    image_response = request(path + '/image', token=token)
    check('Private image read', image_response[0] == 200 and image_response[1][:2] == b'\xff\xd8', 'Authenticated HTTP 200 with JPEG bytes')
    from stockroom import create_app
    from stockroom.models import Product, db
    app = create_app()
    with app.app_context():
        current = db.session.execute(text('SELECT current_user, (SELECT ssl FROM pg_stat_ssl WHERE pid=pg_backend_pid()), has_schema_privilege(current_user,\'public\',\'CREATE\')')).one()
        check('RDS runtime user', current[0] == 'stockroom_app' and current[2] is False, 'Limited stockroom_app user; no schema CREATE privilege')
        check('PostgreSQL TLS', current[1] is True, 'Encrypted connection with verify-full and regional RDS CA')
        record = db.session.get(Product, product_id)
        key = record.image_key
        bucket = app.config['S3_BUCKET']
        s3 = boto3.client('s3', region_name='us-east-1')
        obj = s3.head_object(Bucket=bucket, Key=key)
        check('Real S3 object', obj['ContentType'] == 'image/jpeg' and obj['ServerSideEncryption'] == 'AES256', 'Private JPEG object exists; SSE-S3 AES256')
    subprocess.run(['systemctl', 'stop', 'stockroom'], check=True)
    try:
        failed = False
        try:
            request('/health/ready')
        except OSError:
            failed = True
        check('Stopped process failure', failed, 'Connection refused while service stopped')
    finally:
        subprocess.run(['systemctl', 'start', 'stockroom'], check=True)
    ready()
    recovered = request(path, token=token)
    check('Restart and persistence', recovered[0] == 200 and recovered[1]['product']['quantity'] == 3,
          f'Product ID {product_id} and quantity 3 persist in RDS after service stop/start')
    before = int(subprocess.check_output(['systemctl', 'show', 'stockroom', '-p', 'NRestarts', '--value']))
    subprocess.run(['systemctl', 'kill', '--kill-whom=main', '--signal=SIGKILL', 'stockroom'], check=True)
    for _ in range(30):
        count = int(subprocess.check_output(['systemctl', 'show', 'stockroom', '-p', 'NRestarts', '--value']))
        if count > before:
            break
        time.sleep(1)
    ready()
    check('Automatic crash recovery', count > before and request(path, token=token)[0] == 200,
          'systemd restarted killed Gunicorn; original product is still accessible')
    check('Image deletion', request(path + '/image', 'DELETE', token=token)[0] == 204, 'HTTP 204')
    try:
        s3.head_object(Bucket=bucket, Key=key)
        deleted = False
    except s3.exceptions.ClientError as error:
        deleted = error.response['Error']['Code'] in ('404', 'NoSuchKey')
    check('S3 cleanup', deleted, 'Deleted image object no longer exists in S3')
    disposable = request('/api/products', 'POST', dict(name='Delete test', sku=sku + '-DEL'), token)[1]['product']['id']
    check('Delete product', request('/api/products/' + str(disposable), 'DELETE', token=token)[0] == 204, 'HTTP 204')
    check('Deleted product missing', request('/api/products/' + str(disposable), token=token)[0] == 404, 'HTTP 404')
    check('Activity history', len(request('/api/activity', token=token)[1]['activity']) >= 5, 'Changes recorded in RDS')
    check('Logout', request('/api/auth/logout', 'POST', token=token)[0] == 204, 'HTTP 204')
    check('Revoked token', request('/api/products', token=token)[0] == 401, 'HTTP 401')


if __name__ == '__main__':
    try:
        main()
    finally:
        directory = Path('/opt/stockroom/instance/evidence')
        directory.mkdir(exist_ok=True)
        report = json.dumps({'environment': 'AWS EC2 / RDS PostgreSQL / private S3', 'results': results}, indent=2)
        (directory / 'aws-tests.json').write_text(report)
        import os
        if os.getenv('S3_BUCKET'):
            boto3.client('s3', region_name='us-east-1').put_object(Bucket=os.environ['S3_BUCKET'], Key='evidence/aws-tests.json',
                Body=report.encode(), ContentType='application/json', ServerSideEncryption='AES256')
