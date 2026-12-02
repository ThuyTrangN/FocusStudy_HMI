"""Persist derived behavior observation intervals for session reports."""
from alembic import op
import sqlalchemy as sa

revision = "20261202_01"
down_revision = "20261121_01"
branch_labels = None
depends_on = None


def upgrade() -> None:
    op.create_table(
        "behavior_events",
        sa.Column("id", sa.String(36), primary_key=True),
        sa.Column("session_id", sa.String(36), sa.ForeignKey("study_sessions.id", ondelete="CASCADE"), nullable=False),
        sa.Column("event_type", sa.String(64), nullable=False),
        sa.Column("source", sa.String(24), nullable=False),
        sa.Column("started_at", sa.DateTime(timezone=True), nullable=False),
        sa.Column("ended_at", sa.DateTime(timezone=True)),
        sa.Column("quality_json", sa.JSON()),
        sa.Column("calibration_version", sa.Integer()),
    )
    op.create_index("ix_behavior_events_session_id", "behavior_events", ["session_id"])
    op.create_index("ix_behavior_events_session_start", "behavior_events", ["session_id", "started_at"])


def downgrade() -> None:
    op.drop_index("ix_behavior_events_session_start", table_name="behavior_events")
    op.drop_index("ix_behavior_events_session_id", table_name="behavior_events")
    op.drop_table("behavior_events")
