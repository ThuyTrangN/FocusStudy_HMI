"""FocusStudy Auth API Router.

Exposes REST endpoints for user registration, login, logout, identity profile,
and CSRF token retrieval.
"""

from fastapi import APIRouter, Depends, Response
from sqlalchemy.orm import Session

from .schemas import Register, UpdateProfile, User, Login, LoginResult, Token
from .models import UserModel, AuthSessionModel
from . import service
from ...core.config import Settings
from ...core.database import get_db
from ...core.dependencies import get_settings, require_identity, require_auth_session
from ...core.errors import STUB_RESPONSES

router = APIRouter(tags=["auth"], responses=STUB_RESPONSES)


@router.post("/auth/register", status_code=201)
def register(body: Register, db: Session = Depends(get_db)) -> User:
    """Register a new user account."""
    return service.register(body, db=db)


@router.post("/auth/login", status_code=200)
def login(
    body: Login,
    response: Response,
    db: Session = Depends(get_db),
    settings: Settings = Depends(get_settings),
) -> LoginResult:
    """Authenticate with email and password, establishing an HttpOnly cookie session."""
    return service.login(body, response=response, db=db, settings=settings)


@router.post("/auth/logout", status_code=204)
def logout(
    response: Response,
    auth_session: AuthSessionModel = Depends(require_auth_session),
    db: Session = Depends(get_db),
    settings: Settings = Depends(get_settings),
) -> None:
    """Revoke active session and clear session cookies."""
    service.logout(auth_session=auth_session, response=response, db=db, settings=settings)


@router.get("/auth/me", status_code=200)
def profile(user: UserModel = Depends(require_identity)) -> User:
    """Return the profile of the currently authenticated user."""
    return service.profile(user)


@router.patch("/auth/me", status_code=200)
def update_profile(
    body: UpdateProfile,
    user: UserModel = Depends(require_identity),
    db: Session = Depends(get_db),
) -> User:
    """Update the display name of the currently authenticated user."""
    return service.update_profile(body, user=user, db=db)


@router.get("/auth/csrf", status_code=200)
def csrf(auth_session: AuthSessionModel = Depends(require_auth_session)) -> Token:
    """Retrieve the current CSRF token for the authenticated session."""
    return service.csrf(auth_session)
