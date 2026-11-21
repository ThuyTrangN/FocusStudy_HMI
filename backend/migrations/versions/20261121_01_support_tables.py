"""Create support prompt, feedback, rating and state tables.

Revision ID: 20261121_01
Revises:
"""
from alembic import op
import sqlalchemy as sa

revision = "20261121_01"
down_revision = None
branch_labels = None
depends_on = None


def upgrade() -> None:
    op.create_table(
        "prompts",
        sa.Column("id", sa.String(36), primary_key=True),
        sa.Column("session_id", sa.String(36), nullable=False),
        sa.Column("kind", sa.String(40), nullable=False),
        sa.Column("reason", sa.String(80), nullable=False),
        sa.Column("message_key", sa.String(120), nullable=False),
        sa.Column("choices_json", sa.JSON(), nullable=False),
        sa.Column("status", sa.String(16), nullable=False),
        sa.Column("eligible_at", sa.String(40), nullable=False),
        sa.Column("sent_at", sa.String(40)),
        sa.Column("shown_at", sa.String(40)),
        sa.Column("shown_client_at", sa.String(40)),
        sa.Column("expires_at", sa.String(40), nullable=False),
        sa.Column("closed_at", sa.String(40)),
        sa.Column("policy_version", sa.String(40), nullable=False),
        sa.CheckConstraint("status IN ('pending','shown','answered','expired','cancelled')", name="ck_prompts_status"),
    )
    op.create_index("ix_prompts_session_id", "prompts", ["session_id"])
    op.create_index("uq_prompts_one_open_per_session", "prompts", ["session_id"], unique=True,
                    sqlite_where=sa.text("status IN ('pending','shown')"))
    op.create_table(
        "feedbacks",
        sa.Column("id", sa.String(36), primary_key=True),
        sa.Column("prompt_id", sa.String(36), sa.ForeignKey("prompts.id", ondelete="CASCADE"), nullable=False, unique=True),
        sa.Column("event_id", sa.String(36), nullable=False),
        sa.Column("choice", sa.String(32), nullable=False),
        sa.Column("effects_json", sa.JSON(), nullable=False),
        sa.Column("created_at", sa.String(40), nullable=False),
        sa.CheckConstraint("choice IN ('return_to_study','taking_notes','studying_elsewhere','snooze','take_break')", name="ck_feedback_choice"),
    )
    op.create_index("ix_feedbacks_prompt_id", "feedbacks", ["prompt_id"], unique=True)
    op.create_table(
        "ratings",
        sa.Column("id", sa.String(36), primary_key=True),
        sa.Column("prompt_id", sa.String(36), sa.ForeignKey("prompts.id", ondelete="CASCADE"), nullable=False, unique=True),
        sa.Column("helpful", sa.Boolean(), nullable=False),
        sa.Column("created_at", sa.String(40), nullable=False),
        sa.Column("updated_at", sa.String(40), nullable=False),
        sa.CheckConstraint("helpful IN (0,1)", name="ck_rating_helpful"),
    )
    op.create_index("ix_ratings_prompt_id", "ratings", ["prompt_id"], unique=True)
    op.create_table(
        "support_states",
        sa.Column("session_id", sa.String(36), primary_key=True),
        sa.Column("enabled", sa.Boolean(), nullable=False),
        sa.Column("cooldown_until", sa.String(40)),
        sa.Column("snooze_until", sa.String(40)),
        sa.Column("downward_until", sa.String(40)),
        sa.Column("outside_until", sa.String(40)),
        sa.Column("updated_at", sa.String(40), nullable=False),
        sa.CheckConstraint("enabled IN (0,1)", name="ck_support_enabled"),
    )


def downgrade() -> None:
    op.drop_table("support_states")
    op.drop_index("ix_ratings_prompt_id", table_name="ratings")
    op.drop_table("ratings")
    op.drop_index("ix_feedbacks_prompt_id", table_name="feedbacks")
    op.drop_table("feedbacks")
    op.drop_index("uq_prompts_one_open_per_session", table_name="prompts")
    op.drop_index("ix_prompts_session_id", table_name="prompts")
    op.drop_table("prompts")
