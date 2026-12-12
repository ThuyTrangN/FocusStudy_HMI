"""Shared head/gaze coverage and retry-safe support history."""
import sqlalchemy as sa
from alembic import op

revision = "20261212_02"
down_revision = "20261212_01"
branch_labels = None
depends_on = None


def session_key():
    return sa.Column("session_id", sa.String(36),
                     sa.ForeignKey("study_sessions.id", ondelete="CASCADE"), primary_key=True)


def upgrade():
    op.create_table(
        "signal_summaries", session_key(),
        sa.Column("bucket_start", sa.DateTime(timezone=True), primary_key=True),
        sa.Column("samples_json", sa.JSON(), nullable=False),
        sa.Column("last_context", sa.JSON(), nullable=False),
        sa.Column("last_frame_id", sa.Integer(), nullable=False),
    )
    op.create_table(
        "support_receipts", session_key(),
        sa.Column("event_id", sa.String(36), primary_key=True),
        sa.Column("payload", sa.JSON(), nullable=False),
    )
    op.add_column("ratings", sa.Column("history_json", sa.JSON(), nullable=True))


def downgrade():
    with op.batch_alter_table("ratings") as batch:
        batch.drop_column("history_json")
    op.drop_table("support_receipts")
    op.drop_table("signal_summaries")
