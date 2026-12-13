"""Authenticated profile settings. Never accept an email/role update here."""
from datetime import datetime, timezone
from io import BytesIO
import warnings

from PIL import Image, ImageOps, UnidentifiedImageError
from sqlalchemy import update
from sqlalchemy.dialects.sqlite import insert

from .models import AvatarModel, AuthSessionModel
from .service import hash_password, verify_password
from ...core.errors import AppError, NotFoundError, UnauthorizedError
from .repository import Repository as LockRepository

MAX_UPLOAD_BYTES = 5 * 1024 * 1024
MAX_PIXELS = 16_000_000

def change_password(body, user, auth_session, db):
    LockRepository(db).begin_write()
    db.refresh(user)
    db.refresh(auth_session)
    now = datetime.now(timezone.utc)
    expiry = auth_session.expires_at
    if expiry.tzinfo is None:
        expiry = expiry.replace(tzinfo=timezone.utc)
    if auth_session.revoked_at is not None or expiry <= now:
        raise UnauthorizedError()
    if not verify_password(body.current_password.get_secret_value(), user.password_hash):
        raise AppError('CURRENT_PASSWORD_INCORRECT', 'Mật khẩu hiện tại không chính xác.', 400)
    password = body.new_password.get_secret_value()
    if password != body.confirm_password.get_secret_value():
        raise AppError('PASSWORD_CONFIRMATION_MISMATCH', 'Mật khẩu xác nhận không khớp.', 422)
    if not 8 <= len(password) <= 128 or not any(c.isalpha() for c in password) or not any(c.isdigit() for c in password):
        raise AppError('WEAK_PASSWORD', 'Mật khẩu mới phải có 8–128 ký tự, bao gồm chữ và số.', 422)
    if verify_password(password, user.password_hash):
        raise AppError('PASSWORD_UNCHANGED', 'Mật khẩu mới phải khác mật khẩu hiện tại.', 422)
    user.password_hash = hash_password(password)
    db.execute(update(AuthSessionModel).where(
        AuthSessionModel.user_id == user.id, AuthSessionModel.id != auth_session.id,
        AuthSessionModel.revoked_at.is_(None)).values(revoked_at=now))
    db.commit()

def encode_avatar(data):
    if not data:
        raise AppError('INVALID_AVATAR', 'Vui lòng chọn ảnh JPG, PNG hoặc WebP hợp lệ.', 422)
    if len(data) > MAX_UPLOAD_BYTES:
        raise AppError('AVATAR_TOO_LARGE', 'Ảnh đại diện không được vượt quá 5 MB.', 413)
    try:
        with warnings.catch_warnings():
            warnings.simplefilter('error', Image.DecompressionBombWarning)
            with Image.open(BytesIO(data)) as image:
                if image.format not in ('JPEG', 'PNG', 'WEBP') or getattr(image, 'is_animated', False):
                    raise ValueError('unsupported image')
                if image.width * image.height > MAX_PIXELS:
                    raise ValueError('too many pixels')
                image.load()
                clean = ImageOps.exif_transpose(image).convert('RGBA')
                clean.thumbnail((512, 512))
                output = BytesIO()
                # No original filename, EXIF, or other uploaded metadata retained.
                pixels = Image.new('RGBA', clean.size)
                pixels.paste(clean)
                pixels.save(output, format='PNG')
                return output.getvalue()
    except (UnidentifiedImageError, OSError, ValueError, SyntaxError, Image.DecompressionBombError, Image.DecompressionBombWarning):
        raise AppError('INVALID_AVATAR', 'Ảnh không hợp lệ. Chọn JPG, PNG hoặc WebP tĩnh, tối đa 16 triệu điểm ảnh.', 422) from None

def save_avatar(data, user, db):
    encoded = encode_avatar(data)
    now = datetime.now(timezone.utc)
    LockRepository(db).begin_write()
    statement = insert(AvatarModel).values(user_id=user.id, content=encoded, updated_at=now)
    db.execute(statement.on_conflict_do_update(index_elements=['user_id'], set_={'content':encoded,'updated_at':now}))
    db.commit()
    return {'avatar_url':'/api/v1/auth/me/avatar','updated_at':now}

def get_avatar(user, db):
    row = db.get(AvatarModel, user.id)
    if row is None:
        raise NotFoundError('Tài khoản chưa có ảnh đại diện.')
    return row.content

def remove_avatar(user, db):
    LockRepository(db).begin_write()
    row = db.get(AvatarModel, user.id)
    if row is not None:
        db.delete(row)
    db.commit()
