"""FocusStudy Auth Service.

Handles user registration, authentication, password hashing, session tokens,
and CSRF generation according to application specifications.
"""

from datetime import datetime, timedelta, timezone
import hashlib
import hmac
import secrets
from uuid import UUID
from fastapi import Response
from sqlalchemy.orm import Session

from .models import UserModel, AuthSessionModel
from .repository import Repository
from .schemas import Register, UpdateProfile, User, Login, LoginResult, Token
from ...core.config import Settings
from ...core.errors import ConflictError, UnauthorizedError, AppError


MAX_DISPLAY_NAME_LENGTH = 100


def validate_display_name(raw_name: str) -> str:
    """Validate and normalize a user display name."""
    if not isinstance(raw_name, str):
        raise AppError(code="INVALID_NAME", message="Tên hiển thị không hợp lệ.", status_code=422)
    if any(ord(ch) < 32 or ord(ch) == 127 for ch in raw_name):
        raise AppError(
            code="INVALID_NAME",
            message="Tên hiển thị không được chứa ký tự điều khiển.",
            status_code=422,
        )
    cleaned = " ".join(raw_name.strip().split())
    if not cleaned:
        raise AppError(code="INVALID_NAME", message="Tên không được để trống.", status_code=422)
    if len(cleaned) > MAX_DISPLAY_NAME_LENGTH:
        raise AppError(
            code="INVALID_NAME",
            message=f"Tên hiển thị không được vượt quá {MAX_DISPLAY_NAME_LENGTH} ký tự.",
            status_code=422,
        )
    return cleaned


def hash_password(password: str) -> str:
    """Hash password using PBKDF2-HMAC-SHA256 with a random salt."""
    salt = secrets.token_hex(16)
    iterations = 100_000
    digest = hashlib.pbkdf2_hmac(
        "sha256",
        password.encode("utf-8"),
        salt.encode("utf-8"),
        iterations,
    ).hex()
    return f"pbkdf2_sha256${iterations}${salt}${digest}"


def verify_password(plain_password: str, hashed_password: str) -> bool:
    """Verify plain password against stored PBKDF2 hash."""
    try:
        algorithm, iterations_str, salt, stored_digest = hashed_password.split("$")
        if algorithm != "pbkdf2_sha256":
            return False
        iterations = int(iterations_str)
        digest = hashlib.pbkdf2_hmac(
            "sha256",
            plain_password.encode("utf-8"),
            salt.encode("utf-8"),
            iterations,
        ).hex()
        return hmac.compare_digest(digest, stored_digest)
    except Exception:
        return False


def hash_token(raw_token: str) -> str:
    """Compute SHA-256 hash of a session token for secure database storage."""
    return hashlib.sha256(raw_token.encode("utf-8")).hexdigest()


def register(body: Register, db: Session) -> User:
    """Register a new user account."""
    email_norm = body.email.strip().lower()
    if not email_norm or "@" not in email_norm:
        raise AppError(code="INVALID_EMAIL", message="Email không hợp lệ.", status_code=422)

    name = validate_display_name(body.name)

    raw_password = body.password.get_secret_value()
    if len(raw_password) < 4:
        raise AppError(
            code="WEAK_PASSWORD",
            message="Mật khẩu phải chứa ít nhất 4 ký tự.",
            status_code=422,
        )

    repo = Repository(db)
    existing = repo.get_user_by_email_normalized(email_norm)
    if existing:
        raise ConflictError(
            code="EMAIL_EXISTS",
            message="Email đã được đăng ký trong hệ thống.",
        )

    pwd_hash = hash_password(raw_password)
    user = repo.create_user(name=name, email_normalized=email_norm, password_hash=pwd_hash)
    db.commit()
    db.refresh(user)

    return User(id=UUID(user.id), email=user.email_normalized, name=user.name, role=user.role)


def login(body: Login, response: Response, db: Session, settings: Settings) -> LoginResult:
    """Authenticate user credentials and issue session cookie + CSRF token."""
    email_norm = body.email.strip().lower()
    repo = Repository(db)
    repo.begin_write()
    user = repo.get_user_by_email_normalized(email_norm)

    raw_password = body.password.get_secret_value()
    if not user or not verify_password(raw_password, user.password_hash):
        raise UnauthorizedError(
            message="Email hoặc mật khẩu không chính xác.",
            details={"reason": "invalid_credentials"},
        )

    # Generate cryptographically secure tokens
    raw_token = secrets.token_urlsafe(32)
    token_hash = hash_token(raw_token)
    csrf_token = secrets.token_urlsafe(32)

    now = datetime.now(timezone.utc)
    expires_at = now + timedelta(seconds=settings.session_ttl_seconds)

    repo.create_auth_session(
        user_id=user.id,
        token_hash=token_hash,
        csrf_token=csrf_token,
        expires_at=expires_at,
    )
    db.commit()

    # Set secure HttpOnly session cookie
    response.set_cookie(
        key=settings.cookie_name,
        value=raw_token,
        max_age=settings.session_ttl_seconds,
        httponly=True,
        samesite="lax",
        secure=settings.cookie_secure,
        path="/",
    )

    # Set readable CSRF cookie for front-end JS clients
    response.set_cookie(
        key=settings.csrf_cookie_name,
        value=csrf_token,
        max_age=settings.session_ttl_seconds,
        httponly=False,
        samesite="lax",
        secure=settings.cookie_secure,
        path="/",
    )

    return LoginResult(
        csrf_token=csrf_token,
        user=profile(user, db=db),
    )


def logout(
    auth_session: AuthSessionModel,
    response: Response,
    db: Session,
    settings: Settings,
) -> None:
    """Revoke current user auth session and delete cookies."""
    repo = Repository(db)
    now = datetime.now(timezone.utc)
    repo.revoke_auth_session(auth_session.id, now)
    db.commit()

    response.delete_cookie(key=settings.cookie_name, path="/")
    response.delete_cookie(key=settings.csrf_cookie_name, path="/")


def profile(user: UserModel, db: Session | None = None) -> User:
    """Return profile with immutable sign-in email and optional owner-only avatar URL."""
    from sqlalchemy import select
    from .models import AvatarModel
    has_avatar = db.scalar(select(AvatarModel.user_id).where(AvatarModel.user_id == user.id)) if db is not None else None
    return User(id=UUID(user.id), email=user.email_normalized, name=user.name, role=user.role,
                avatar_url="/api/v1/auth/me/avatar" if has_avatar else None)


def update_profile(body: UpdateProfile, user: UserModel, db: Session) -> User:
    """Validate and update the authenticated user's display name."""
    cleaned_name = validate_display_name(body.name)
    repo = Repository(db)
    updated = repo.update_user_name(user.id, cleaned_name)
    if updated is None:
        raise UnauthorizedError(message="Người dùng không tồn tại.")
    db.commit()
    db.refresh(updated)
    return profile(updated, db=db)


def csrf(auth_session: AuthSessionModel) -> Token:
    """Return the active CSRF token for the authenticated session."""
    return Token(csrf_token=auth_session.csrf_token)
