from datetime import datetime, timezone
from flask_sqlalchemy import SQLAlchemy

db = SQLAlchemy()


def utcnow():
    return datetime.now(timezone.utc).replace(tzinfo=None)


class User(db.Model):
    id = db.Column(db.Integer, primary_key=True)
    name = db.Column(db.String(80), nullable=False)
    email = db.Column(db.String(254), nullable=False, unique=True)
    password_hash = db.Column(db.String(256), nullable=False)


class LoginSession(db.Model):
    id = db.Column(db.Integer, primary_key=True)
    token_hash = db.Column(db.String(64), nullable=False, unique=True)
    user_id = db.Column(db.Integer, db.ForeignKey('user.id'), nullable=False)
    expires_at = db.Column(db.DateTime, nullable=False)


class Product(db.Model):
    id = db.Column(db.Integer, primary_key=True)
    user_id = db.Column(db.Integer, db.ForeignKey('user.id'), nullable=False, index=True)
    sku = db.Column(db.String(40), nullable=False)
    name = db.Column(db.String(100), nullable=False)
    category = db.Column(db.String(60), nullable=False, default='General')
    description = db.Column(db.String(1000), nullable=False, default='')
    quantity = db.Column(db.Integer, nullable=False, default=0)
    reorder_level = db.Column(db.Integer, nullable=False, default=5)
    price = db.Column(db.Numeric(12, 2), nullable=False, default=0)
    image_key = db.Column(db.String(255))
    created_at = db.Column(db.DateTime, nullable=False, default=utcnow)
    updated_at = db.Column(db.DateTime, nullable=False, default=utcnow, onupdate=utcnow)
    __table_args__ = (
        db.UniqueConstraint('user_id', 'sku', name='unique_owner_sku'),
        db.CheckConstraint('quantity >= 0', name='quantity_nonnegative'),
        db.CheckConstraint('price >= 0', name='price_nonnegative'),
    )

    def to_dict(self):
        return dict(id=self.id, sku=self.sku, name=self.name, category=self.category,
                    description=self.description, quantity=self.quantity,
                    reorder_level=self.reorder_level, price=str(self.price),
                    stock_status='out' if self.quantity == 0 else 'low' if self.quantity <= self.reorder_level else 'healthy',
                    has_image=bool(self.image_key), created_at=self.created_at.isoformat() + 'Z',
                    updated_at=self.updated_at.isoformat() + 'Z')


class Activity(db.Model):
    id = db.Column(db.Integer, primary_key=True)
    user_id = db.Column(db.Integer, db.ForeignKey('user.id'), nullable=False, index=True)
    message = db.Column(db.String(220), nullable=False)
    created_at = db.Column(db.DateTime, nullable=False, default=utcnow)

    def to_dict(self):
        return dict(id=self.id, message=self.message, created_at=self.created_at.isoformat() + 'Z')
