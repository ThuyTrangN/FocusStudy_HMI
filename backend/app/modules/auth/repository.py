"""FocusStudy Auth Repository.

Executes database queries for Users and AuthSessions within the caller's transaction.
"""

from datetime import datetime
from sqlalchemy import select, update
from sqlalchemy.orm import Session
from .models import UserModel, AuthSessionModel


class Repository:
    """Auth repository sharing the caller's transaction."""

    def __init__(self, session: Session):
        self.session = session

    def begin_write(self) -> None:
        """Serialize credential changes and login verification on SQLite."""
        connection = self.session.connection()
        if not connection.connection.driver_connection.in_transaction:
            connection.exec_driver_sql("BEGIN IMMEDIATE")

    def get_user_by_email_normalized(self, email_normalized: str) -> UserModel | None:
        """Find a user by normalized email."""
        stmt = select(UserModel).where(UserModel.email_normalized == email_normalized)
        return self.session.scalar(stmt)

    def get_user_by_id(self, user_id: str) -> UserModel | None:
        """Find a user by ID."""
        stmt = select(UserModel).where(UserModel.id == user_id)
        return self.session.scalar(stmt)

    def create_user(self, name: str, email_normalized: str, password_hash: str) -> UserModel:
        """Create and persist a new user entity."""
        user = UserModel(
            name=name,
            email_normalized=email_normalized,
            password_hash=password_hash,
        )
        self.session.add(user)
        self.session.flush()
        return user

    def update_user_name(self, user_id: str, name: str) -> UserModel | None:
        """Update a user's display name and flush."""
        user = self.get_user_by_id(user_id)
        if user is None:
            return None
        user.name = name
        self.session.flush()
        return user

    def create_auth_session(
        self,
        user_id: str,
        token_hash: str,
        csrf_token: str,
        expires_at: datetime,
    ) -> AuthSessionModel:
        """Create an active auth session with unique token hash and CSRF token."""
        auth_session = AuthSessionModel(
            user_id=user_id,
            token_hash=token_hash,
            csrf_token=csrf_token,
            expires_at=expires_at,
        )
        self.session.add(auth_session)
        self.session.flush()
        return auth_session

    def get_active_auth_session(self, token_hash: str, now: datetime) -> AuthSessionModel | None:
        """Retrieve an unrevoked, unexpired auth session by its token hash."""
        stmt = (
            select(AuthSessionModel)
            .where(
                AuthSessionModel.token_hash == token_hash,
                AuthSessionModel.revoked_at.is_(None),
                AuthSessionModel.expires_at > now,
            )
        )
        return self.session.scalar(stmt)

    def revoke_auth_session(self, session_id: str, revoked_at: datetime) -> None:
        """Revoke a single auth session."""
        stmt = (
            update(AuthSessionModel)
            .where(AuthSessionModel.id == session_id)
            .values(revoked_at=revoked_at)
        )
        self.session.execute(stmt)

    def revoke_all_user_sessions(self, user_id: str, revoked_at: datetime) -> None:
        """Revoke all auth sessions for a given user."""
        stmt = (
            update(AuthSessionModel)
            .where(
                AuthSessionModel.user_id == user_id,
                AuthSessionModel.revoked_at.is_(None),
            )
            .values(revoked_at=revoked_at)
        )
        self.session.execute(stmt)
