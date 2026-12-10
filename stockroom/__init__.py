import logging
import os
import time
import uuid
from pathlib import Path

from dotenv import load_dotenv
from flask import Flask, g, jsonify, render_template, request
from flask_limiter import Limiter
from flask_limiter.util import get_remote_address
from sqlalchemy import text
from sqlalchemy.exc import IntegrityError, SQLAlchemyError
from werkzeug.exceptions import HTTPException
from werkzeug.middleware.proxy_fix import ProxyFix
from werkzeug.security import generate_password_hash

from .models import db

limiter = Limiter(key_func=get_remote_address, default_limits=['300 per minute'],
                  storage_uri='memory://')


def create_app(test_config=None):
    load_dotenv()
    app = Flask(__name__, instance_relative_config=True)
    Path(app.instance_path).mkdir(parents=True, exist_ok=True)
    app.config.update(
        SQLALCHEMY_DATABASE_URI=os.getenv('DATABASE_URL', 'sqlite:///stockroom.db'),
        SQLALCHEMY_TRACK_MODIFICATIONS=False,
        SQLALCHEMY_ENGINE_OPTIONS={'pool_pre_ping': True, 'pool_recycle': 300},
        STORAGE_BACKEND=os.getenv('STORAGE_BACKEND', 'local'),
        S3_BUCKET=os.getenv('S3_BUCKET', ''),
        UPLOAD_DIR=str(Path(app.instance_path) / 'uploads'),
        MAX_CONTENT_LENGTH=5 * 1024 * 1024,
        RATELIMIT_HEADERS_ENABLED=True,
        RATELIMIT_ENABLED=True,
        DUMMY_PASSWORD_HASH=generate_password_hash(uuid.uuid4().hex),
    )
    if test_config:
        app.config.update(test_config)
    if app.config['STORAGE_BACKEND'] not in ('local', 's3'):
        raise ValueError('STORAGE_BACKEND must be local or s3')
    if app.config['STORAGE_BACKEND'] == 's3' and not app.config['S3_BUCKET']:
        raise ValueError('S3_BUCKET is required for S3 storage')
    if os.getenv('TRUST_PROXY') == '1':
        app.wsgi_app = ProxyFix(app.wsgi_app, x_for=1, x_proto=1)
    logging.basicConfig(level=os.getenv('LOG_LEVEL', 'INFO'), format='%(asctime)s %(levelname)s %(message)s')
    db.init_app(app)
    limiter.init_app(app)

    @app.before_request
    def start_request():
        g.request_id = uuid.uuid4().hex
        g.started = time.monotonic()

    @app.after_request
    def headers(response):
        response.headers.update({
            'X-Content-Type-Options': 'nosniff', 'X-Frame-Options': 'DENY',
            'Referrer-Policy': 'no-referrer', 'Cache-Control': 'no-store',
            'Content-Security-Policy': "default-src 'self'; script-src 'self'; style-src 'self'; img-src 'self' blob: https://*.s3.amazonaws.com https://*.s3.us-east-1.amazonaws.com; connect-src 'self'; object-src 'none'; base-uri 'none'; frame-ancestors 'none'; form-action 'self'",
            'X-Request-ID': getattr(g, 'request_id', ''),
        })
        # Never log query strings, tokens, passwords, request bodies or database URLs.
        app.logger.info('request_id=%s method=%s path=%s status=%s duration_ms=%.1f',
                        getattr(g, 'request_id', ''), request.method, request.path,
                        response.status_code, (time.monotonic() - getattr(g, 'started', time.monotonic())) * 1000)
        return response

    @app.errorhandler(HTTPException)
    def http_error(error):
        response = error.get_response()
        response.data = app.json.dumps({'error': error.description, 'request_id': getattr(g, 'request_id', '')})
        response.content_type = 'application/json'
        return response

    @app.errorhandler(IntegrityError)
    def conflict(error):
        db.session.rollback()
        return jsonify(error='That email or SKU is already in use.'), 409

    @app.errorhandler(SQLAlchemyError)
    def database_error(error):
        db.session.rollback()
        app.logger.error('database_unavailable request_id=%s type=%s', getattr(g, 'request_id', ''), type(error).__name__)
        return jsonify(error='Database unavailable. Please try again shortly.'), 503

    @app.errorhandler(Exception)
    def unexpected_error(error):
        db.session.rollback()
        app.logger.error('request_failed request_id=%s type=%s', getattr(g, 'request_id', ''), type(error).__name__)
        return jsonify(error='The request could not be completed. Please try again.'), 500

    @app.get('/')
    @limiter.exempt
    def index():
        return render_template('index.html')

    @app.get('/health/live')
    @limiter.exempt
    def live():
        return jsonify(status='ok')

    @app.get('/health/ready')
    @limiter.exempt
    def ready():
        db.session.execute(text('SELECT 1'))
        return jsonify(status='ready')

    from .api import api
    app.register_blueprint(api, url_prefix='/api')

    @app.cli.command('init-db')
    def init_db():
        """Create missing tables without dropping existing data."""
        db.create_all()
        print('Database tables are ready.')

    @app.cli.command('prune-sessions')
    def prune_sessions():
        """Delete expired login sessions."""
        from .models import LoginSession, utcnow
        result = db.session.execute(db.delete(LoginSession).where(LoginSession.expires_at < utcnow()))
        db.session.commit()
        print(f'Removed {result.rowcount} expired sessions.')

    return app
