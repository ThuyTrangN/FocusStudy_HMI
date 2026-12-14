"""Completed calibration runs and their session-scoped baselines."""
from datetime import datetime

from sqlalchemy import CheckConstraint, DateTime, ForeignKey, Index, Integer, JSON, String, text
from sqlalchemy.orm import Mapped, mapped_column

from ...core.database import Base


class SignalSummaryRow(Base):
    """One UTC second of branch availability. Never persist images or angles."""
    __tablename__ = "signal_summaries"
    session_id: Mapped[str] = mapped_column(
        ForeignKey("study_sessions.id", ondelete="CASCADE"), primary_key=True)
    bucket_start: Mapped[datetime] = mapped_column(DateTime(timezone=True), primary_key=True)
    samples_json: Mapped[list] = mapped_column(JSON, nullable=False)
    last_context: Mapped[list] = mapped_column(JSON, nullable=False)
    last_frame_id: Mapped[int] = mapped_column(Integer, nullable=False)


class CalibrationRunRow(Base):
    __tablename__ = "calibration_runs"
    __table_args__ = (
        CheckConstraint("branch IN ('head', 'gaze')", name="ck_calibration_runs_branch"),
        CheckConstraint("status IN ('valid', 'failed', 'cancelled')", name="ck_calibration_runs_status"),
        Index("ix_calibration_runs_session_branch_version", "session_id", "branch", "version",
              unique=True, sqlite_where=text("status = 'valid'")),
    )

    id: Mapped[str] = mapped_column(String(36), primary_key=True)
    session_id: Mapped[str] = mapped_column(
        String(36), ForeignKey("study_sessions.id", ondelete="CASCADE"), nullable=False, index=True)
    branch: Mapped[str] = mapped_column(String(8), nullable=False)
    status: Mapped[str] = mapped_column(String(12), nullable=False)
    baseline: Mapped[dict | None] = mapped_column(JSON)
    quality: Mapped[dict | None] = mapped_column(JSON)
    reasons: Mapped[list[str]] = mapped_column(JSON, nullable=False)
    version: Mapped[int] = mapped_column(Integer, nullable=False)
    started_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), nullable=False)
    ended_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), nullable=False)
