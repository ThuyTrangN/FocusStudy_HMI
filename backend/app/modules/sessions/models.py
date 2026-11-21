"""FocusStudy Sessions ORM Models.

Defines study_sessions, session_intervals, and commands tables
adhering strictly to docs/database-design.md.
"""

from datetime import datetime, timezone
from uuid import uuid4
from sqlalchemy import (
    CheckConstraint,
    DateTime,
    ForeignKey,
    Index,
    Integer,
    String,
    Text,
    UniqueConstraint,
    text,
)
from sqlalchemy.orm import Mapped, mapped_column, relationship
from ...core.database import Base


class StudySessionModel(Base):
    """Study session tracking lifecycle, condition, activity mode, and version."""

    __tablename__ = "study_sessions"

    id: Mapped[str] = mapped_column(String(36), primary_key=True, default=lambda: str(uuid4()))
    owner_id: Mapped[str] = mapped_column(
        String(36), ForeignKey("users.id", ondelete="RESTRICT"), nullable=False, index=True
    )
    document_id: Mapped[str | None] = mapped_column(String(36), nullable=True, index=True)
    evaluation_id: Mapped[str | None] = mapped_column(String(36), ForeignKey("evaluations.id", ondelete="SET NULL"), nullable=True, index=True)
    goal: Mapped[str] = mapped_column(Text, nullable=False)
    planned_duration_ms: Mapped[int] = mapped_column(Integer, nullable=False)
    activity_mode: Mapped[str] = mapped_column(String(32), nullable=False)
    condition: Mapped[str] = mapped_column(String(8), nullable=False)
    status: Mapped[str] = mapped_column(String(32), nullable=False, default="ready")
    state_version: Mapped[int] = mapped_column(Integer, nullable=False, default=0)
    started_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True), nullable=True)
    ended_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True), nullable=True)
    config_version: Mapped[str] = mapped_column(String(32), nullable=False, default="1.0")
    model_versions_json: Mapped[str] = mapped_column(Text, nullable=False, default="{}")
    created_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True),
        nullable=False,
        default=lambda: datetime.now(timezone.utc),
    )

    # Relationships
    intervals: Mapped[list["SessionIntervalModel"]] = relationship(
        "SessionIntervalModel",
        back_populates="session",
        cascade="all, delete-orphan",
        order_by="SessionIntervalModel.started_at",
    )
    commands: Mapped[list["CommandModel"]] = relationship(
        "CommandModel",
        back_populates="session",
        cascade="all, delete-orphan",
        order_by="CommandModel.received_at",
    )

    __table_args__ = (
        CheckConstraint("planned_duration_ms > 0", name="chk_study_sessions_duration_positive"),
        CheckConstraint("state_version >= 0", name="chk_study_sessions_version_non_negative"),
        CheckConstraint(
            "status IN ('ready', 'running', 'paused', 'break', 'completed', 'cancelled')",
            name="chk_study_sessions_status",
        ),
        CheckConstraint(
            "activity_mode IN ('reading', 'exercise', 'watching')",
            name="chk_study_sessions_activity",
        ),
        CheckConstraint("condition IN ('A', 'B')", name="chk_study_sessions_condition"),
        Index("ix_study_sessions_owner_created", "owner_id", "created_at"),
        Index(
            "uix_study_sessions_owner_open",
            "owner_id",
            unique=True,
            sqlite_where=text("status IN ('ready', 'running', 'paused', 'break')"),
        ),
    )


class SessionIntervalModel(Base):
    """Timer interval tracking active, paused, or break segments."""

    __tablename__ = "session_intervals"

    id: Mapped[str] = mapped_column(String(36), primary_key=True, default=lambda: str(uuid4()))
    session_id: Mapped[str] = mapped_column(
        String(36), ForeignKey("study_sessions.id", ondelete="CASCADE"), nullable=False, index=True
    )
    kind: Mapped[str] = mapped_column(String(16), nullable=False)
    started_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), nullable=False)
    ended_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True), nullable=True)

    session: Mapped["StudySessionModel"] = relationship("StudySessionModel", back_populates="intervals")

    __table_args__ = (
        CheckConstraint("kind IN ('active', 'paused', 'break')", name="chk_session_intervals_kind"),
        CheckConstraint("ended_at IS NULL OR ended_at >= started_at", name="chk_session_intervals_time_order"),
        Index(
            "uix_session_intervals_open",
            "session_id",
            unique=True,
            sqlite_where=text("ended_at IS NULL"),
        ),
    )


class CommandModel(Base):
    """Command deduplication table guaranteeing idempotency across network retries."""

    __tablename__ = "commands"

    id: Mapped[str] = mapped_column(String(36), primary_key=True, default=lambda: str(uuid4()))
    session_id: Mapped[str] = mapped_column(
        String(36), ForeignKey("study_sessions.id", ondelete="CASCADE"), nullable=False, index=True
    )
    event_id: Mapped[str] = mapped_column(String(36), nullable=False, index=True)
    action: Mapped[str] = mapped_column(String(64), nullable=False)
    payload_hash: Mapped[str] = mapped_column(String(64), nullable=False)
    result_json: Mapped[str] = mapped_column(Text, nullable=False)
    client_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), nullable=False)
    received_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True),
        nullable=False,
        default=lambda: datetime.now(timezone.utc),
    )

    session: Mapped["StudySessionModel"] = relationship("StudySessionModel", back_populates="commands")

    __table_args__ = (
        UniqueConstraint("session_id", "event_id", name="uq_commands_session_event"),
    )
