import io
import uuid
from pathlib import Path

import boto3
from botocore.config import Config
from flask import current_app
from PIL import Image, ImageOps, UnidentifiedImageError

Image.MAX_IMAGE_PIXELS = 16_000_000


def normalize_image(file):
    try:
        with Image.open(file.stream) as source:
            if source.format not in ('JPEG', 'PNG', 'WEBP'):
                raise ValueError('Use a JPEG, PNG, or WebP image.')
            source.load()
            image = ImageOps.exif_transpose(source).convert('RGB')
            image.thumbnail((1200, 1200))
            output = io.BytesIO()
            image.save(output, format='JPEG', quality=85)
            return output.getvalue()
    except (UnidentifiedImageError, OSError, Image.DecompressionBombError, Image.DecompressionBombWarning):
        raise ValueError('The image is invalid or too large.') from None


def s3():
    return boto3.client('s3', region_name='us-east-1', config=Config(
        signature_version='s3v4', connect_timeout=5, read_timeout=10,
        retries={'max_attempts': 2}, s3={'addressing_style': 'virtual'}))


def save_image(user_id, data):
    key = f'products/{user_id}/{uuid.uuid4().hex}.jpg'
    if current_app.config['STORAGE_BACKEND'] == 's3':
        s3().put_object(Bucket=current_app.config['S3_BUCKET'], Key=key,
                        Body=data, ContentType='image/jpeg', ServerSideEncryption='AES256')
    else:
        path = Path(current_app.config['UPLOAD_DIR']) / key
        path.parent.mkdir(parents=True, exist_ok=True)
        path.write_bytes(data)
    return key


def delete_image(key):
    if not key:
        return
    if current_app.config['STORAGE_BACKEND'] == 's3':
        s3().delete_object(Bucket=current_app.config['S3_BUCKET'], Key=key)
    else:
        (Path(current_app.config['UPLOAD_DIR']) / key).unlink(missing_ok=True)


def image_location(key):
    if current_app.config['STORAGE_BACKEND'] == 's3':
        response = s3().get_object(Bucket=current_app.config['S3_BUCKET'], Key=key)
        try:
            return io.BytesIO(response['Body'].read())
        finally:
            response['Body'].close()
    return Path(current_app.config['UPLOAD_DIR']) / key
