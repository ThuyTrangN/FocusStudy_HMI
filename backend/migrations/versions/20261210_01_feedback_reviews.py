"""Separate admin handling metadata from participant survey history."""
from alembic import op
import sqlalchemy as sa

revision = "20261210_01"
down_revision = "20261209_01"
branch_labels = None
depends_on = None


def upgrade():
    for table, target, parent in [
        ("session_feedback_reviews", "session_id", "session_surveys"),
        ("evaluation_feedback_reviews", "evaluation_id", "evaluation_surveys"),
    ]:
        op.create_table(
            table,
            sa.Column(target, sa.String(), sa.ForeignKey(f"{parent}.{target}", ondelete="CASCADE"), primary_key=True),
            sa.Column("source_revision", sa.Integer(), primary_key=True),
            sa.Column("source_hash", sa.String(64), primary_key=True),
            sa.Column("source_payload", sa.Text(), nullable=False),
            sa.Column("internal_note", sa.Text(), nullable=False),
            sa.Column("viewed", sa.Integer(), nullable=False),
            sa.Column("handled", sa.Integer(), nullable=False),
            sa.Column("updated_by", sa.String(), sa.ForeignKey("users.id", ondelete="RESTRICT"), nullable=False),
            sa.Column("updated_at", sa.String(), nullable=False),
            sa.CheckConstraint("source_revision >= 0"),
            sa.CheckConstraint("viewed IN (0,1) AND handled IN (0,1)"),
            sa.CheckConstraint("length(internal_note) <= 2000"),
        )


def downgrade():
    op.drop_table("evaluation_feedback_reviews")
    op.drop_table("session_feedback_reviews")
