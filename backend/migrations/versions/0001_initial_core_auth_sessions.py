"""0001 Initial Core, Auth, Sessions, and Support schema.

Revision ID: 0001_core_auth_sessions
Revises: 
Create Date: 2026-11-13 16:45:00
"""

from typing import Sequence, Union
from alembic import op
import sqlalchemy as sa

# revision identifiers, used by Alembic.
revision: str = "0001_core_auth_sessions"
down_revision: Union[str, None] = None
branch_labels: Union[str, Sequence[str], None] = None
depends_on: Union[str, Sequence[str], None] = None


def upgrade() -> None:
    # 1. users table
    op.create_table(
        "users",
        sa.Column("id", sa.String(length=36), primary_key=True, nullable=False),
        sa.Column("email_normalized", sa.String(length=255), nullable=False),
        sa.Column("name", sa.String(length=255), nullable=False),
        sa.Column("password_hash", sa.String(length=255), nullable=False),
        sa.Column("role", sa.String(length=16), nullable=False, server_default="user"),
        sa.Column("created_at", sa.DateTime(timezone=True), nullable=False),
    )
    op.create_index("ix_users_email_normalized", "users", ["email_normalized"], unique=True)

    # 2. auth_sessions table
    op.create_table(
        "auth_sessions",
        sa.Column("id", sa.String(length=36), primary_key=True, nullable=False),
        sa.Column(
            "user_id",
            sa.String(length=36),
            sa.ForeignKey("users.id", ondelete="CASCADE"),
            nullable=False,
        ),
        sa.Column("token_hash", sa.String(length=64), nullable=False),
        sa.Column("csrf_token", sa.String(length=64), nullable=False),
        sa.Column("expires_at", sa.DateTime(timezone=True), nullable=False),
        sa.Column("revoked_at", sa.DateTime(timezone=True), nullable=True),
        sa.Column("created_at", sa.DateTime(timezone=True), nullable=False),
    )
    op.create_index("ix_auth_sessions_user_id", "auth_sessions", ["user_id"], unique=False)
    op.create_index("ix_auth_sessions_token_hash", "auth_sessions", ["token_hash"], unique=True)

    # 3. study_sessions table
    op.create_table(
        "study_sessions",
        sa.Column("id", sa.String(length=36), primary_key=True, nullable=False),
        sa.Column(
            "owner_id",
            sa.String(length=36),
            sa.ForeignKey("users.id", ondelete="RESTRICT"),
            nullable=False,
        ),
        sa.Column("document_id", sa.String(length=36), nullable=True),
        sa.Column("evaluation_id", sa.String(length=36), nullable=True),
        sa.Column("goal", sa.Text(), nullable=False),
        sa.Column("planned_duration_ms", sa.Integer(), nullable=False),
        sa.Column("activity_mode", sa.String(length=32), nullable=False),
        sa.Column("condition", sa.String(length=8), nullable=False),
        sa.Column("status", sa.String(length=32), nullable=False, server_default="ready"),
        sa.Column("state_version", sa.Integer(), nullable=False, server_default="0"),
        sa.Column("started_at", sa.DateTime(timezone=True), nullable=True),
        sa.Column("ended_at", sa.DateTime(timezone=True), nullable=True),
        sa.Column("config_version", sa.String(length=32), nullable=False, server_default="1.0"),
        sa.Column("model_versions_json", sa.Text(), nullable=False, server_default="{}"),
        sa.Column("created_at", sa.DateTime(timezone=True), nullable=False),
        sa.CheckConstraint("planned_duration_ms > 0", name="chk_study_sessions_duration_positive"),
        sa.CheckConstraint("state_version >= 0", name="chk_study_sessions_version_non_negative"),
        sa.CheckConstraint(
            "status IN ('ready', 'running', 'paused', 'break', 'completed', 'cancelled')",
            name="chk_study_sessions_status",
        ),
        sa.CheckConstraint(
            "activity_mode IN ('reading', 'exercise', 'watching')",
            name="chk_study_sessions_activity",
        ),
        sa.CheckConstraint("condition IN ('A', 'B')", name="chk_study_sessions_condition"),
    )
    op.create_index("ix_study_sessions_owner_created", "study_sessions", ["owner_id", "created_at"])
    op.create_index(
        "uix_study_sessions_owner_open",
        "study_sessions",
        ["owner_id"],
        unique=True,
        sqlite_where=sa.text("status IN ('ready', 'running', 'paused', 'break')"),
    )

    # 4. session_intervals table
    op.create_table(
        "session_intervals",
        sa.Column("id", sa.String(length=36), primary_key=True, nullable=False),
        sa.Column(
            "session_id",
            sa.String(length=36),
            sa.ForeignKey("study_sessions.id", ondelete="CASCADE"),
            nullable=False,
        ),
        sa.Column("kind", sa.String(length=16), nullable=False),
        sa.Column("started_at", sa.DateTime(timezone=True), nullable=False),
        sa.Column("ended_at", sa.DateTime(timezone=True), nullable=True),
        sa.CheckConstraint("kind IN ('active', 'paused', 'break')", name="chk_session_intervals_kind"),
        sa.CheckConstraint("ended_at IS NULL OR ended_at >= started_at", name="chk_session_intervals_time_order"),
    )
    op.create_index("ix_session_intervals_session_id", "session_intervals", ["session_id"])
    op.create_index(
        "uix_session_intervals_open",
        "session_intervals",
        ["session_id"],
        unique=True,
        sqlite_where=sa.text("ended_at IS NULL"),
    )

    # 5. commands table
    op.create_table(
        "commands",
        sa.Column("id", sa.String(length=36), primary_key=True, nullable=False),
        sa.Column(
            "session_id",
            sa.String(length=36),
            sa.ForeignKey("study_sessions.id", ondelete="CASCADE"),
            nullable=False,
        ),
        sa.Column("event_id", sa.String(length=36), nullable=False),
        sa.Column("action", sa.String(length=64), nullable=False),
        sa.Column("payload_hash", sa.String(length=64), nullable=False),
        sa.Column("result_json", sa.Text(), nullable=False),
        sa.Column("client_at", sa.DateTime(timezone=True), nullable=False),
        sa.Column("received_at", sa.DateTime(timezone=True), nullable=False),
        sa.UniqueConstraint("session_id", "event_id", name="uq_commands_session_event"),
    )
    op.create_index("ix_commands_session_id", "commands", ["session_id"])

    # 6. support_states table
    op.create_table(
        "support_states",
        sa.Column(
            "session_id",
            sa.String(length=36),
            sa.ForeignKey("study_sessions.id", ondelete="CASCADE"),
            primary_key=True,
            nullable=False,
        ),
        sa.Column("enabled", sa.Integer(), nullable=False, server_default="1"),
        sa.Column("cooldown_until", sa.DateTime(timezone=True), nullable=True),
        sa.Column("snooze_until", sa.DateTime(timezone=True), nullable=True),
        sa.Column("downward_until", sa.DateTime(timezone=True), nullable=True),
        sa.Column("outside_until", sa.DateTime(timezone=True), nullable=True),
        sa.Column("updated_at", sa.DateTime(timezone=True), nullable=False),
        sa.CheckConstraint("enabled IN (0, 1)", name="chk_support_states_enabled"),
    )


def downgrade() -> None:
    op.drop_table("support_states")
    op.drop_table("commands")
    op.drop_table("session_intervals")
    op.drop_table("study_sessions")
    op.drop_table("auth_sessions")
    op.drop_table("users")

