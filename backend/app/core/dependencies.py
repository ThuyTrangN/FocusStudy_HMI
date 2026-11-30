"""FocusStudy Core Dependencies.

Provides authentication, session resolution, CSRF validation, and database session injection.
"""

from datetime import datetime, timezone
import hashlib
from fastapi import Depends, Request
from sqlalchemy.orm import Session

from .config import Settings
from .database import get_db
from .errors import ForbiddenError, UnauthorizedError
from ..modules.auth.models import AuthSessionModel, UserModel
from ..modules.auth.repository import Repository


def get_settings(request: Request) -> Settings:
    """Extract settings from application state."""
    return getattr(request.app.state, "settings", Settings.load())


def resolve_identity(
    request: Request,
    db: Session = Depends(get_db),
    settings: Settings = Depends(get_settings),
) -> tuple[UserModel, AuthSessionModel]:
    """Validate session cookie and CSRF token, returning the user and session record."""
    # Read session token from cookie (primary) or Bearer header (for direct API testing)
    raw_token = request.cookies.get(settings.cookie_name)
    if not raw_token:
        auth_header = request.headers.get("Authorization")
        if auth_header and auth_header.startswith("Bearer "):
            raw_token = auth_header[7:].strip()

    if not raw_token:
        raise UnauthorizedError(
            message="Yêu cầu đăng nhập.",
            details={"reason": "missing_session_cookie"},
        )

    token_hash = hashlib.sha256(raw_token.encode("utf-8")).hexdigest()
    now = datetime.now(timezone.utc)

    repo = Repository(db)
    auth_session = repo.get_active_auth_session(token_hash, now)
    if not auth_session:
        raise UnauthorizedError(
            message="Phiên đăng nhập không hợp lệ hoặc đã hết hạn.",
            details={"reason": "session_expired_or_revoked"},
        )

    user = repo.get_user_by_id(auth_session.user_id)
    if not user:
        raise UnauthorizedError(
            message="Người dùng không tồn tại.",
            details={"reason": "user_not_found"},
        )

    # Enforce CSRF token verification on state-changing requests
    if request.method in ("POST", "PUT", "DELETE", "PATCH"):
        csrf_header = (
            request.headers.get(settings.csrf_header_name)
            or request.headers.get("X-CSRF-Token")
            or request.headers.get("X-CSRFToken")
        )
        if not csrf_header or csrf_header != auth_session.csrf_token:
            raise ForbiddenError(
                message="CSRF token không hợp lệ hoặc bị thiếu.",
                details={"reason": "csrf_token_mismatch"},
            )

    # Attach to request state for downstream handlers
    request.state.current_user = user
    request.state.current_auth_session = auth_session

    return user, auth_session


def require_identity(
    identity: tuple[UserModel, AuthSessionModel] = Depends(resolve_identity),
) -> UserModel:
    """Dependency that returns the authenticated UserModel."""
    user, _ = identity
    return user


def require_auth_session(
    identity: tuple[UserModel, AuthSessionModel] = Depends(resolve_identity),
) -> AuthSessionModel:
    """Dependency that returns the authenticated AuthSessionModel."""
    _, auth_session = identity
    return auth_session


def require_admin(
    user: UserModel = Depends(require_identity),
) -> UserModel:
    """Dependency that requires the authenticated user to have admin role.

    Returns 401 if not logged in (via require_identity), 403 if role is not admin.
    """
    if user.role != "admin":
        raise ForbiddenError(
            message="Yeu cau quyen quan tri vien.",
            details={"reason": "admin_required"},
        )
    return user
