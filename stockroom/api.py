import hashlib
import re
import secrets
from datetime import timedelta
from decimal import Decimal, InvalidOperation
from functools import wraps

from flask import Blueprint, abort, current_app, g, jsonify, request, send_file
from werkzeug.security import check_password_hash, generate_password_hash

from . import limiter
from .models import Activity, LoginSession, Product, User, db, utcnow
from . import storage

api = Blueprint('api', __name__)


def body():
    value = request.get_json()
    if not isinstance(value, dict):
        abort(400, 'Send a JSON object.')
    return value


def string(value, label, maximum, minimum=0):
    if not isinstance(value, str) or not minimum <= len(value.strip()) <= maximum:
        abort(400, f'{label} must contain {minimum}–{maximum} characters.')
    return value.strip()


def authenticated(view):
    @wraps(view)
    def wrapped(*args, **kwargs):
        header = request.headers.get('Authorization', '')
        if not header.startswith('Bearer ') or len(header) > 256:
            abort(401, 'Sign in to continue.')
        digest = hashlib.sha256(header[7:].encode()).hexdigest()
        session = db.session.scalar(db.select(LoginSession).where(
            LoginSession.token_hash == digest, LoginSession.expires_at > utcnow()))
        if not session:
            abort(401, 'Your session is invalid or expired. Please sign in.')
        g.user = db.session.get(User, session.user_id)
        g.login_session = session
        return view(*args, **kwargs)
    return wrapped


def owned_product(product_id):
    product = db.session.scalar(db.select(Product).where(Product.id == product_id, Product.user_id == g.user.id))
    if not product:
        abort(404, 'Product not found.')
    return product


def record(message):
    db.session.add(Activity(user_id=g.user.id, message=message[:220]))


def user_dict(user):
    return dict(id=user.id, name=user.name, email=user.email)


@api.post('/auth/register')
@limiter.limit('10 per hour')
def register():
    data = body()
    name = string(data.get('name'), 'Name', 80, 1)
    email = string(data.get('email'), 'Email', 254, 3).lower()
    if not re.fullmatch(r'[^\s@]+@[^\s@]+\.[^\s@]+', email):
        abort(400, 'Enter a valid email address.')
    password = data.get('password')
    if not isinstance(password, str) or not 12 <= len(password) <= 128:
        abort(400, 'Password must contain 12–128 characters.')
    user = User(name=name, email=email, password_hash=generate_password_hash(password))
    db.session.add(user)
    db.session.commit()
    return jsonify(user=user_dict(user)), 201


@api.post('/auth/login')
@limiter.limit('10 per minute')
def login():
    data = body()
    email = string(data.get('email'), 'Email', 254, 3).lower()
    password = data.get('password')
    if not isinstance(password, str) or len(password) > 128:
        abort(400, 'Enter a password of at most 128 characters.')
    user = db.session.scalar(db.select(User).where(User.email == email))
    # Do equivalent password work even for an unknown account.
    candidate = user.password_hash if user else current_app.config['DUMMY_PASSWORD_HASH']
    valid = check_password_hash(candidate, password)
    if not user or not valid:
        abort(401, 'Email or password is incorrect.')
    token = secrets.token_urlsafe(32)
    db.session.add(LoginSession(user_id=user.id, token_hash=hashlib.sha256(token.encode()).hexdigest(),
                               expires_at=utcnow() + timedelta(hours=8)))
    db.session.commit()
    return jsonify(token=token, expires_in=28800, user=user_dict(user))


@api.post('/auth/logout')
@authenticated
def logout():
    db.session.delete(g.login_session)
    db.session.commit()
    return '', 204


@api.get('/auth/me')
@authenticated
def me():
    return jsonify(user=user_dict(g.user))


def product_values(data, partial=False):
    allowed = {'name', 'sku', 'category', 'description', 'quantity', 'reorder_level', 'price'}
    if set(data) - allowed:
        abort(400, 'Unknown product fields.')
    values = {}
    for field, maximum, minimum, default in [('name', 100, 1, None), ('sku', 40, 1, None),
                                            ('category', 60, 1, 'General'), ('description', 1000, 0, '')]:
        if field in data or not partial:
            values[field] = string(data.get(field, default), field.capitalize(), maximum, minimum)
    if 'sku' in values:
        values['sku'] = values['sku'].upper()
        if not re.fullmatch(r'[A-Z0-9_-]+', values['sku']):
            abort(400, 'SKU may contain letters, numbers, hyphens, and underscores.')
    for field, default in [('quantity', 0), ('reorder_level', 5)]:
        if field in data or not partial:
            value = data.get(field, default)
            if type(value) is not int or not 0 <= value <= 1_000_000:
                abort(400, f'{field} must be a whole number between 0 and 1000000.')
            values[field] = value
    if 'price' in data or not partial:
        raw = data.get('price', '0.00')
        if isinstance(raw, bool) or not isinstance(raw, (str, int, float)):
            abort(400, 'Price must be a nonnegative number with at most two decimal places.')
        try:
            value = Decimal(str(raw))
            if not value.is_finite() or value < 0 or value > Decimal('9999999999.99') or value != value.quantize(Decimal('0.01')):
                raise ValueError
        except (InvalidOperation, ValueError):
            abort(400, 'Price must be 0–9999999999.99 with at most two decimal places.')
        values['price'] = value
    return values


@api.get('/products')
@authenticated
def products():
    query = db.select(Product).where(Product.user_id == g.user.id)
    q = request.args.get('q', '').strip()[:100]
    if q:
        pattern = '%' + q.replace('\\', '\\\\').replace('%', '\\%').replace('_', '\\_') + '%'
        query = query.where(db.or_(Product.name.ilike(pattern, escape='\\'), Product.sku.ilike(pattern, escape='\\')))
    category = request.args.get('category', '')
    if category:
        query = query.where(Product.category == category)
    status = request.args.get('status', '')
    if status == 'low':
        query = query.where(Product.quantity > 0, Product.quantity <= Product.reorder_level)
    elif status == 'out':
        query = query.where(Product.quantity == 0)
    elif status == 'healthy':
        query = query.where(Product.quantity > Product.reorder_level)
    elif status:
        abort(400, 'Invalid stock status.')
    try:
        page = max(1, int(request.args.get('page', 1)))
        per_page = min(100, max(1, int(request.args.get('per_page', 50))))
    except ValueError:
        abort(400, 'Page and per_page must be whole numbers.')
    result = db.paginate(query.order_by(Product.updated_at.desc(), Product.id.desc()), page=page, per_page=per_page, error_out=False)
    return jsonify(products=[p.to_dict() for p in result.items], total=result.total, page=page, pages=result.pages)


@api.post('/products')
@authenticated
def create_product():
    product = Product(user_id=g.user.id, **product_values(body()))
    db.session.add(product)
    record(f'Added {product.name} ({product.sku})')
    db.session.commit()
    return jsonify(product=product.to_dict()), 201


@api.get('/products/<int:product_id>')
@authenticated
def get_product(product_id):
    return jsonify(product=owned_product(product_id).to_dict())


@api.patch('/products/<int:product_id>')
@authenticated
def update_product(product_id):
    product = owned_product(product_id)
    values = product_values(body(), partial=True)
    if not values:
        abort(400, 'Provide at least one field to update.')
    old_quantity = product.quantity
    for key, value in values.items():
        setattr(product, key, value)
    message = f'Updated {product.name} ({product.sku})'
    if old_quantity != product.quantity:
        message += f': stock {old_quantity} to {product.quantity}'
    record(message)
    db.session.commit()
    return jsonify(product=product.to_dict())


def cleanup_image(key):
    try:
        storage.delete_image(key)
    except Exception as error:
        # A failed cleanup must not undo a successful database mutation.
        current_app.logger.warning('image_cleanup_failed type=%s', type(error).__name__)


@api.delete('/products/<int:product_id>')
@authenticated
def delete_product(product_id):
    product = owned_product(product_id)
    key = product.image_key
    record(f'Deleted {product.name} ({product.sku})')
    db.session.delete(product)
    db.session.commit()
    cleanup_image(key)
    return '', 204


@api.post('/products/<int:product_id>/image')
@authenticated
def upload_image(product_id):
    product = owned_product(product_id)
    file = request.files.get('image')
    if not file:
        abort(400, 'Choose an image to upload in the image field.')
    try:
        data = storage.normalize_image(file)
    except ValueError as error:
        abort(400, str(error))
    try:
        key = storage.save_image(g.user.id, data)
    except Exception as error:
        current_app.logger.warning('image_upload_failed type=%s', type(error).__name__)
        abort(503, 'Image storage is unavailable. Try again shortly.')
    old_key = product.image_key
    product.image_key = key
    record(f'Changed image for {product.name}')
    try:
        db.session.commit()
    except Exception:
        db.session.rollback()
        cleanup_image(key)
        raise
    cleanup_image(old_key)
    return jsonify(product=product.to_dict())


@api.get('/products/<int:product_id>/image')
@authenticated
def image(product_id):
    product = owned_product(product_id)
    if not product.image_key:
        abort(404, 'This product has no image.')
    try:
        location = storage.image_location(product.image_key)
    except Exception as error:
        current_app.logger.warning('image_read_failed type=%s', type(error).__name__)
        abort(503, 'Image storage is unavailable. Try again shortly.')
    if current_app.config['STORAGE_BACKEND'] == 's3':
        return send_file(location, mimetype='image/jpeg')
    if not location.is_file():
        abort(404, 'Image file not found.')
    return send_file(location, mimetype='image/jpeg')


@api.delete('/products/<int:product_id>/image')
@authenticated
def remove_image(product_id):
    product = owned_product(product_id)
    key = product.image_key
    product.image_key = None
    record(f'Removed image for {product.name}')
    db.session.commit()
    cleanup_image(key)
    return '', 204


@api.get('/dashboard')
@authenticated
def dashboard():
    products = db.session.scalars(db.select(Product).where(Product.user_id == g.user.id)).all()
    return jsonify(total_products=len(products), total_units=sum(p.quantity for p in products),
                   inventory_value=str(sum((p.price * p.quantity for p in products), Decimal('0.00'))),
                   low_stock=sum(0 < p.quantity <= p.reorder_level for p in products),
                   out_of_stock=sum(p.quantity == 0 for p in products),
                   categories=sorted(set(p.category for p in products)))


@api.get('/activity')
@authenticated
def activity():
    rows = db.session.scalars(db.select(Activity).where(Activity.user_id == g.user.id)
                              .order_by(Activity.id.desc()).limit(30)).all()
    return jsonify(activity=[row.to_dict() for row in rows])
