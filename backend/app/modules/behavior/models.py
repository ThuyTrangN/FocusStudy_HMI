"""Persist only derived observation intervals, never camera frames."""
from datetime import datetime

from sqlalchemy import DateTime, ForeignKey, Index, Integer, JSON, String
from sqlalchemy.orm import Mapped, mapped_column

from ...core.database import Base


class ObservationEventRow(Base):
    __tablename__ = "behavior_events"
    id: Mapped[str] = mapped_column(String(36), primary_key=True)
    session_id: Mapped[str] = mapped_column(
        ForeignKey("study_sessions.id", ondelete="CASCADE"), nullable=False, index=True)
    event_type: Mapped[str] = mapped_column(String(64), nullable=False)
    source: Mapped[str] = mapped_column(String(24), nullable=False)
    started_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), nullable=False)
    ended_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True))
    quality_json: Mapped[dict | None] = mapped_column(JSON)
    calibration_version: Mapped[int | None] = mapped_column(Integer)

    __table_args__ = (Index("ix_behavior_events_session_start", "session_id", "started_at"),)
