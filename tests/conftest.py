import pytest
from stockroom import create_app
from stockroom.models import db


@pytest.fixture
def app(tmp_path):
    app = create_app({'TESTING': True, 'RATELIMIT_ENABLED': False,
                      'SQLALCHEMY_DATABASE_URI': f'sqlite:///{tmp_path / "test.db"}',
                      'STORAGE_BACKEND': 'local', 'UPLOAD_DIR': str(tmp_path / 'uploads')})
    with app.app_context():
        db.create_all()
    return app


@pytest.fixture
def client(app):
    return app.test_client()


def account(client, email='student@example.com'):
    credentials = {'email': email, 'password': 'A long testing passphrase!'}
    result = client.post('/api/auth/register', json={**credentials, 'name': 'Student'})
    assert result.status_code == 201
    result = client.post('/api/auth/login', json=credentials)
    assert result.status_code == 200
    return {'Authorization': 'Bearer ' + result.json['token']}


@pytest.fixture
def auth(client):
    return account(client)
