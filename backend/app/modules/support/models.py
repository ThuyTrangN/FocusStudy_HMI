"""Persistent support state, prompts, feedback and user ratings."""
from datetime import datetime, timezone
from uuid import uuid4

from sqlalchemy import (Boolean, CheckConstraint, DateTime, ForeignKey, Index,
                        JSON, String, text)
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
    session_id: Mapped[str] = mapped_column(ForeignKey("study_sessions.id", ondelete="CASCADE"), nullable=False, index=True)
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
    __table_args__ = (CheckConstraint("choice IN ('return_to_study','taking_notes','studying_elsewhere','snooze','take_break')", name="ck_feedback_choice"),)
    id: Mapped[str] = mapped_column(String(36), primary_key=True, default=new_id)
    prompt_id: Mapped[str] = mapped_column(ForeignKey("prompts.id", ondelete="CASCADE"), nullable=False, unique=True)
    event_id: Mapped[str] = mapped_column(String(36), nullable=False)
    choice: Mapped[str] = mapped_column(String(32), nullable=False)
    effects_json: Mapped[dict] = mapped_column(JSON, nullable=False)
    created_at: Mapped[str] = mapped_column(String(40), nullable=False)


class RatingRow(Base):
    __tablename__ = "ratings"
    __table_args__ = (CheckConstraint("helpful IN (0,1)", name="ck_rating_helpful"),)
    id: Mapped[str] = mapped_column(String(36), primary_key=True, default=new_id)
    prompt_id: Mapped[str] = mapped_column(ForeignKey("prompts.id", ondelete="CASCADE"), nullable=False, unique=True)
    helpful: Mapped[bool] = mapped_column(Boolean, nullable=False)
    created_at: Mapped[str] = mapped_column(String(40), nullable=False)
    updated_at: Mapped[str] = mapped_column(String(40), nullable=False)
    # Previous PUT values are needed for timeline pagination at a fixed as_of.
    history_json: Mapped[list | None] = mapped_column(JSON)


class SupportReceipt(Base):
    """Scope client event keys to one session, including ACK and toggle retries."""
    __tablename__ = "support_receipts"
    session_id: Mapped[str] = mapped_column(
        ForeignKey("study_sessions.id", ondelete="CASCADE"), primary_key=True)
    event_id: Mapped[str] = mapped_column(String(36), primary_key=True)
    payload: Mapped[dict] = mapped_column(JSON, nullable=False)


class SupportStateModel(Base):
    """Session support state, using the shared sessions FK and datetime types."""
    __tablename__ = "support_states"
    session_id: Mapped[str] = mapped_column(ForeignKey("study_sessions.id", ondelete="CASCADE"), primary_key=True)
    enabled: Mapped[int] = mapped_column(Boolean, nullable=False, default=True)
    cooldown_until: Mapped[datetime | None] = mapped_column(DateTime(timezone=True))
    snooze_until: Mapped[datetime | None] = mapped_column(DateTime(timezone=True))
    downward_until: Mapped[datetime | None] = mapped_column(DateTime(timezone=True))
    outside_until: Mapped[datetime | None] = mapped_column(DateTime(timezone=True))
    updated_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), nullable=False,
                                                   default=lambda: datetime.now(timezone.utc))
    __table_args__ = (CheckConstraint("enabled IN (0,1)", name="chk_support_states_enabled"),)


# Backwards-compatible name used by the standalone SupportService.
SupportStateRow = SupportStateModel
