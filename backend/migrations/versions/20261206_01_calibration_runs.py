"""Persist calibration results by session and branch."""
from alembic import op
import sqlalchemy as sa

revision = "20261206_01"
down_revision = "20261202_01"
branch_labels = None
depends_on = None


def upgrade() -> None:
    op.create_table(
        "calibration_runs",
        sa.Column("id", sa.String(36), primary_key=True),
        sa.Column("session_id", sa.String(36), sa.ForeignKey("study_sessions.id", ondelete="CASCADE"), nullable=False),
        sa.Column("branch", sa.String(8), nullable=False),
        sa.Column("status", sa.String(12), nullable=False),
        sa.Column("baseline", sa.JSON()),
        sa.Column("quality", sa.JSON()),
        sa.Column("reasons", sa.JSON(), nullable=False),
        sa.Column("version", sa.Integer(), nullable=False),
        sa.Column("started_at", sa.DateTime(timezone=True), nullable=False),
        sa.Column("ended_at", sa.DateTime(timezone=True), nullable=False),
        sa.CheckConstraint("branch IN ('head', 'gaze')", name="ck_calibration_runs_branch"),
        sa.CheckConstraint("status IN ('valid', 'failed', 'cancelled')", name="ck_calibration_runs_status"),
    )
    op.create_index("ix_calibration_runs_session_id", "calibration_runs", ["session_id"])
    op.create_index(
        "ix_calibration_runs_session_branch_version", "calibration_runs", ["session_id", "branch", "version"],
        unique=True, sqlite_where=sa.text("status = 'valid'"),
    )


def downgrade() -> None:
    op.drop_table("calibration_runs")
