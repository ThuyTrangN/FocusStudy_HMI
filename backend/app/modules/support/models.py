"""FocusStudy Support ORM Models.

Defines support_states table tracking intervention toggles, cooldowns, and snoozes.
"""

from datetime import datetime, timezone
from sqlalchemy import CheckConstraint, DateTime, ForeignKey, Integer, String
from sqlalchemy.orm import Mapped, mapped_column, relationship
from ...core.database import Base


class SupportStateModel(Base):
    """Session support policy state."""

    __tablename__ = "support_states"

    session_id: Mapped[str] = mapped_column(
        String(36),
        ForeignKey("study_sessions.id", ondelete="CASCADE"),
        primary_key=True,
    )
    enabled: Mapped[int] = mapped_column(Integer, default=1, nullable=False)
    cooldown_until: Mapped[datetime | None] = mapped_column(DateTime(timezone=True), nullable=True)
    snooze_until: Mapped[datetime | None] = mapped_column(DateTime(timezone=True), nullable=True)
    downward_until: Mapped[datetime | None] = mapped_column(DateTime(timezone=True), nullable=True)
    outside_until: Mapped[datetime | None] = mapped_column(DateTime(timezone=True), nullable=True)
    updated_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True),
        nullable=False,
        default=lambda: datetime.now(timezone.utc),
    )

    __table_args__ = (
        CheckConstraint("enabled IN (0, 1)", name="chk_support_states_enabled"),
    )
