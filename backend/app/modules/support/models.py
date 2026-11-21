"""Support-owned SQLAlchemy tables.

session_id intentionally has no FK in this standalone slice; Huy can replace it
with the shared study_sessions FK when session ORM is available.
"""
from uuid import uuid4

from sqlalchemy import Boolean, CheckConstraint, ForeignKey, Index, JSON, String, text
from sqlalchemy.orm import Mapped, mapped_column

from ...core.database import Base


def new_id() -> str:
    return str(uuid4())


class PromptRow(Base):
    __tablename__ = "prompts"
    __table_args__ = (
        CheckConstraint("status IN ('pending','shown','answered','expired','cancelled')", name="ck_prompts_status"),
        Index("uq_prompts_one_open_per_session", "session_id", unique=True,
              sqlite_where=text("status IN ('pending','shown')")),
    )

    id: Mapped[str] = mapped_column(String(36), primary_key=True, default=new_id)
    session_id: Mapped[str] = mapped_column(String(36), nullable=False, index=True)
    kind: Mapped[str] = mapped_column(String(40), nullable=False)
    reason: Mapped[str] = mapped_column(String(80), nullable=False)
    message_key: Mapped[str] = mapped_column(String(120), nullable=False)
    choices_json: Mapped[list] = mapped_column(JSON, nullable=False)
    status: Mapped[str] = mapped_column(String(16), nullable=False, default="pending")
    eligible_at: Mapped[str] = mapped_column(String(40), nullable=False)
    sent_at: Mapped[str | None] = mapped_column(String(40))
    shown_at: Mapped[str | None] = mapped_column(String(40))
    shown_client_at: Mapped[str | None] = mapped_column(String(40))
    expires_at: Mapped[str] = mapped_column(String(40), nullable=False)
    closed_at: Mapped[str | None] = mapped_column(String(40))
    policy_version: Mapped[str] = mapped_column(String(40), nullable=False, default="1")


class FeedbackRow(Base):
    __tablename__ = "feedbacks"
    __table_args__ = (CheckConstraint(
        "choice IN ('return_to_study','taking_notes','studying_elsewhere','snooze','take_break')",
        name="ck_feedback_choice"),)
    id: Mapped[str] = mapped_column(String(36), primary_key=True, default=new_id)
    prompt_id: Mapped[str] = mapped_column(ForeignKey("prompts.id", ondelete="CASCADE"), nullable=False, unique=True, index=True)
    event_id: Mapped[str] = mapped_column(String(36), nullable=False)
    choice: Mapped[str] = mapped_column(String(32), nullable=False)
    effects_json: Mapped[dict] = mapped_column(JSON, nullable=False)
    created_at: Mapped[str] = mapped_column(String(40), nullable=False)


class RatingRow(Base):
    __tablename__ = "ratings"
    __table_args__ = (CheckConstraint("helpful IN (0,1)", name="ck_rating_helpful"),)
    id: Mapped[str] = mapped_column(String(36), primary_key=True, default=new_id)
    prompt_id: Mapped[str] = mapped_column(ForeignKey("prompts.id", ondelete="CASCADE"), nullable=False, unique=True, index=True)
    helpful: Mapped[bool] = mapped_column(Boolean, nullable=False)
    created_at: Mapped[str] = mapped_column(String(40), nullable=False)
    updated_at: Mapped[str] = mapped_column(String(40), nullable=False)


class SupportStateRow(Base):
    __tablename__ = "support_states"
    __table_args__ = (CheckConstraint("enabled IN (0,1)", name="ck_support_enabled"),)
    session_id: Mapped[str] = mapped_column(String(36), primary_key=True)
    enabled: Mapped[bool] = mapped_column(Boolean, nullable=False, default=True)
    cooldown_until: Mapped[str | None] = mapped_column(String(40))
    snooze_until: Mapped[str | None] = mapped_column(String(40))
    downward_until: Mapped[str | None] = mapped_column(String(40))
    outside_until: Mapped[str | None] = mapped_column(String(40))
    updated_at: Mapped[str] = mapped_column(String(40), nullable=False)
