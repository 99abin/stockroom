import io
from datetime import timedelta
from decimal import Decimal
from unittest.mock import MagicMock

import pytest
from PIL import Image
from sqlalchemy.exc import OperationalError

from stockroom import create_app, storage
from stockroom.models import LoginSession, Product, User, db, utcnow
from conftest import account


def product(client, auth, **values):
    result = client.post('/api/products', headers=auth, json={
        'name': 'Canvas tote', 'sku': 'BAG-001', 'quantity': 12, 'price': '15.50', **values})
    assert result.status_code == 201, result.json
    return result.json['product']


def image_file():
    stream = io.BytesIO()
    Image.new('RGB', (32, 32), '#3478e4').save(stream, format='PNG')
    stream.seek(0)
    return stream


def test_page_and_health(client):
    assert client.get('/').status_code == 200
    assert client.get('/health/live').json == {'status': 'ok'}
    assert client.get('/health/ready').status_code == 200
    response = client.get('/api/products')
    assert response.status_code == 401
    assert response.headers['X-Content-Type-Options'] == 'nosniff'
    assert response.headers['Cache-Control'] == 'no-store'
    assert "script-src 'self'" in response.headers['Content-Security-Policy']


def test_auth_login_logout_and_password_hash(client, app, auth):
    with app.app_context():
        assert db.session.scalar(db.select(User)).password_hash.startswith('scrypt:')
        session = db.session.scalar(db.select(LoginSession))
        assert session.token_hash not in auth['Authorization']
    assert client.get('/api/auth/me', headers=auth).json['user']['name'] == 'Student'
    assert client.post('/api/auth/logout', headers=auth).status_code == 204
    assert client.get('/api/products', headers=auth).status_code == 401


def test_invalid_auth(client, auth, app):
    assert client.get('/api/products', headers={'Authorization': 'Bearer invalid'}).status_code == 401
    for email in ['student@example.com', 'unknown@example.com']:
        assert client.post('/api/auth/login', json={'email': email, 'password': 'wrong'}).status_code == 401
    with app.app_context():
        db.session.scalar(db.select(LoginSession)).expires_at = utcnow() - timedelta(seconds=1)
        db.session.commit()
    assert client.get('/api/products', headers=auth).status_code == 401


def test_register_validation_and_duplicate(client, auth):
    for email, password in [('bad', 'a long password'), ('x@y.com', 'short')]:
        assert client.post('/api/auth/register', json={'name': 'Test', 'email': email, 'password': password}).status_code == 400
    assert client.post('/api/auth/register', json={'name': 'Test', 'email': 'STUDENT@example.com', 'password': 'a long password'}).status_code == 409
    assert client.post('/api/auth/login', json=[]).status_code == 400


def test_full_crud_dashboard_activity(client, auth):
    p = product(client, auth)
    assert p['sku'] == 'BAG-001'
    assert p['stock_status'] == 'healthy'
    assert client.get(f'/api/products/{p["id"]}', headers=auth).json['product']['name'] == 'Canvas tote'
    updated = client.patch(f'/api/products/{p["id"]}', headers=auth, json={'quantity': 3, 'description': 'Durable bag'})
    assert updated.json['product']['stock_status'] == 'low'
    summary = client.get('/api/dashboard', headers=auth).json
    assert summary['total_units'] == 3
    assert Decimal(summary['inventory_value']) == Decimal('46.50')
    assert summary['low_stock'] == 1
    assert len(client.get('/api/activity', headers=auth).json['activity']) == 2
    assert client.delete(f'/api/products/{p["id"]}', headers=auth).status_code == 204
    assert client.get(f'/api/products/{p["id"]}', headers=auth).status_code == 404
    assert client.get('/api/dashboard', headers=auth).json['total_products'] == 0


def test_owner_isolation(client, auth):
    p = product(client, auth)
    other = account(client, 'other@example.com')
    path = f'/api/products/{p["id"]}'
    for response in [client.get(path, headers=other), client.patch(path, headers=other, json={'name': 'Stolen'}),
                     client.delete(path, headers=other), client.get(path + '/image', headers=other),
                     client.post(path + '/image', headers=other, data={'image': (image_file(), 'image.png')}),
                     client.delete(path + '/image', headers=other)]:
        assert response.status_code == 404
    assert client.get('/api/products', headers=other).json['total'] == 0
    assert client.get('/api/dashboard', headers=other).json['total_products'] == 0
    assert client.get('/api/activity', headers=other).json['activity'] == []
    product(client, other)  # Same SKU is allowed for a different owner.


@pytest.mark.parametrize('values', [
    {'quantity': -1}, {'quantity': True}, {'quantity': 1.5}, {'reorder_level': -1},
    {'price': '-1'}, {'price': 'NaN'}, {'price': 'Infinity'}, {'price': '1.001'},
    {'price': '1e100000'}, {'price': None}, {'price': True}, {'sku': '../oops'},
    {'name': ''}, {'name': 'x' * 101}, {'user_id': 123}, {'category': ''},
])
def test_product_validation(client, auth, values):
    response = client.post('/api/products', headers=auth, json={'name': 'Item', 'sku': 'SKU', **values})
    assert response.status_code == 400, response.json


def test_unique_sku_search_pagination(client, auth):
    p = product(client, auth)
    assert client.post('/api/products', headers=auth, json={'name': 'Other', 'sku': 'bag-001'}).status_code == 409
    product(client, auth, sku='CASE-002', name='100% case', quantity=0, category='Cases')
    assert client.get('/api/products?q=%25', headers=auth).json['total'] == 1
    assert client.get('/api/products?q=%27%20OR%201%3D1--', headers=auth).json['total'] == 0
    assert client.get('/api/products?category=Cases&status=out', headers=auth).json['total'] == 1
    assert client.get('/api/products?per_page=1&page=2', headers=auth).json['pages'] == 2
    assert client.get('/api/products?page=oops', headers=auth).status_code == 400
    assert client.get('/api/products?status=invalid', headers=auth).status_code == 400
    assert client.patch(f'/api/products/{p["id"]}', headers=auth, json={}).status_code == 400


def test_image_lifecycle(client, auth):
    p = product(client, auth)
    path = f'/api/products/{p["id"]}/image'
    assert client.get(path, headers=auth).status_code == 404
    assert client.post(path, headers=auth, data={}).status_code == 400
    assert client.post(path, headers=auth, data={'image': (io.BytesIO(b'<script>bad</script>'), 'x.png')}).status_code == 400
    response = client.post(path, headers=auth, data={'image': (image_file(), '../../unsafe.png')})
    assert response.status_code == 200
    assert response.json['product']['has_image'] is True
    assert client.get(path).status_code == 401
    assert client.get(path, headers=auth).content_type == 'image/jpeg'
    assert client.delete(path, headers=auth).status_code == 204
    assert client.get(path, headers=auth).status_code == 404


def test_upload_size_limit(client, auth):
    p = product(client, auth)
    response = client.post(f'/api/products/{p["id"]}/image', headers=auth,
                           data={'image': (io.BytesIO(b'x' * (5 * 1024 * 1024)), 'large.png')})
    assert response.status_code == 413


def test_persistence_across_app_recreation(client, auth, app):
    p = product(client, auth)
    second_app = create_app({key: app.config[key] for key in [
        'SQLALCHEMY_DATABASE_URI', 'TESTING', 'RATELIMIT_ENABLED', 'STORAGE_BACKEND', 'UPLOAD_DIR']})
    result = second_app.test_client().get(f'/api/products/{p["id"]}', headers=auth)
    assert result.status_code == 200
    assert result.json['product']['quantity'] == 12


def test_failure_recovery(client, auth, monkeypatch):
    p = product(client, auth)
    with monkeypatch.context() as patch:
        patch.setattr(db.session, 'execute', MagicMock(side_effect=OperationalError('SELECT 1', {}, Exception('offline'))))
        assert client.get('/health/live').status_code == 200
        assert client.get('/health/ready').status_code == 503
    assert client.get('/health/ready').status_code == 200
    assert client.get(f'/api/products/{p["id"]}', headers=auth).status_code == 200


def test_s3_adapter_and_outage(client, auth, app, monkeypatch):
    p = product(client, auth)
    app.config.update(STORAGE_BACKEND='s3', S3_BUCKET='unit-test-private-bucket')
    fake = MagicMock()
    monkeypatch.setattr(storage, 's3', lambda: fake)
    path = f'/api/products/{p["id"]}/image'
    assert client.post(path, headers=auth, data={'image': (image_file(), 'x.png')}).status_code == 200
    assert fake.put_object.call_args.kwargs['ServerSideEncryption'] == 'AES256'
    fake.get_object.return_value = {'Body': io.BytesIO(b'image bytes')}
    assert client.get(path, headers=auth).data == b'image bytes'
    fake.put_object.side_effect = RuntimeError('unavailable')
    assert client.post(path, headers=auth, data={'image': (image_file(), 'x.png')}).status_code == 503
    assert client.get(f'/api/products/{p["id"]}', headers=auth).status_code == 200
    assert client.delete(path, headers=auth).status_code == 204
    fake.delete_object.assert_called_once()


def test_login_rate_limit(tmp_path):
    app = create_app({'TESTING': True, 'SQLALCHEMY_DATABASE_URI': f'sqlite:///{tmp_path / "limits.db"}'})
    with app.app_context():
        db.create_all()
    client = app.test_client()
    statuses = [client.post('/api/auth/login', json={'email': 'missing@example.com', 'password': 'wrong'}).status_code for _ in range(11)]
    assert statuses[:10] == [401] * 10
    assert statuses[10] == 429


def test_cli_init_preserves_data(app, client, auth):
    product(client, auth)
    runner = app.test_cli_runner()
    assert runner.invoke(args=['init-db']).exit_code == 0
    assert client.get('/api/products', headers=auth).json['total'] == 1
