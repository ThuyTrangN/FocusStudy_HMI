"""FocusStudy Sessions ORM Models.

Defines study_sessions, session_documents, session_intervals, and commands tables.
session_documents is the many-to-many junction between sessions and PDF documents.
"""

from datetime import datetime, timezone
from uuid import uuid4
from sqlalchemy import (
    CheckConstraint,
    DateTime,
    ForeignKey,
    ForeignKeyConstraint,
    Index,
    Integer,
    String,
    Text,
    UniqueConstraint,
    text,
)
from sqlalchemy.orm import Mapped, mapped_column, relationship
from ...core.database import Base


class SessionDocumentModel(Base):
    """Many-to-many link between a study session and a PDF document.

    Composite PK (session_id, document_id) prevents duplicate links.
    Adding the same PDF again is a no-op rather than an error.
    """

    __tablename__ = "session_documents"

    session_id: Mapped[str] = mapped_column(
        String(36), ForeignKey("study_sessions.id", ondelete="CASCADE"), primary_key=True
    )
    document_id: Mapped[str] = mapped_column(
        String(36), ForeignKey("documents.id", ondelete="CASCADE"), primary_key=True
    )
    linked_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True), nullable=False, default=lambda: datetime.now(timezone.utc)
    )

    __table_args__ = (
        Index("ix_session_documents_document", "document_id"),
    )


class StudySessionModel(Base):
    """Study session tracking lifecycle, condition, activity mode, and version.

    document_id is kept as the "currently reading" active PDF.  The full set of
    linked PDFs lives in session_documents.  Legacy rows that predate the junction
    table are backfilled by migration 0003.
    """

    __tablename__ = "study_sessions"

    id: Mapped[str] = mapped_column(String(36), primary_key=True, default=lambda: str(uuid4()))
    owner_id: Mapped[str] = mapped_column(
        String(36), ForeignKey("users.id", ondelete="RESTRICT"), nullable=False, index=True
    )
    # Active (currently reading) document -- must also appear in session_documents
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
    end_reason: Mapped[str | None] = mapped_column(String(32), nullable=True)
    camera_history_started_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True), nullable=True, default=lambda: datetime.now(timezone.utc))
    break_duration_ms: Mapped[int | None] = mapped_column(Integer, nullable=True)
    break_ends_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True), nullable=True)
    calibration_hold: Mapped[int] = mapped_column(Integer, nullable=False, default=0, server_default="0")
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
    linked_documents: Mapped[list["SessionDocumentModel"]] = relationship(
        "SessionDocumentModel",
        cascade="all, delete-orphan",
        order_by="SessionDocumentModel.linked_at",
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
        CheckConstraint("kind IN ('active', 'paused', 'break', 'calibration')", name="chk_session_intervals_kind"),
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


class ReadingPositionModel(Base):
    """Last reader position, scoped to an existing session-document link."""

    __tablename__ = "session_document_positions"

    session_id: Mapped[str] = mapped_column(String(36), primary_key=True)
    document_id: Mapped[str] = mapped_column(String(36), primary_key=True)
    page_number: Mapped[int] = mapped_column(Integer, nullable=False)
    zoom: Mapped[int] = mapped_column(Integer, nullable=False)
    updated_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), nullable=False)

    __table_args__ = (
        ForeignKeyConstraint(
            ["session_id", "document_id"],
            ["session_documents.session_id", "session_documents.document_id"],
            ondelete="CASCADE",
            name="fk_reading_position_link",
        ),
        CheckConstraint("page_number >= 1", name="ck_reading_position_page"),
        CheckConstraint("zoom >= 25 AND zoom <= 400", name="ck_reading_position_zoom"),
    )


class CameraIntervalModel(Base):
    __tablename__ = "camera_intervals"
    id: Mapped[str] = mapped_column(String(36), primary_key=True)
    session_id: Mapped[str] = mapped_column(String(36), ForeignKey("study_sessions.id", ondelete="CASCADE"), nullable=False, index=True)
    stream_id: Mapped[str] = mapped_column(String(36), nullable=False)
    started_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), nullable=False)
    last_seen_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), nullable=False)
    ended_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True))
    end_reason: Mapped[str | None] = mapped_column(String(32))
    __table_args__ = (Index("uix_camera_intervals_open", "session_id", unique=True, sqlite_where=text("ended_at IS NULL")),)
