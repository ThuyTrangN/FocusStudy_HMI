"""Add indexes for session history filtering/sorting and dashboard interval aggregation.

Revision ID: 20261211_01
Revises: 20261206_01
Create Date: 2026-12-11
"""

from typing import Sequence, Union
from alembic import op

revision: str = "20261211_01"
down_revision: Union[str, None] = "20261206_01"
branch_labels: Union[str, Sequence[str], None] = None
depends_on: Union[str, Sequence[str], None] = None


def upgrade() -> None:
    op.create_index(
        "ix_study_sessions_owner_status_created",
        "study_sessions",
        ["owner_id", "status", "created_at", "id"],
    )
    op.create_index(
        "ix_study_sessions_owner_started",
        "study_sessions",
        ["owner_id", "started_at", "id"],
    )
    op.create_index(
        "ix_session_intervals_session_kind_start",
        "session_intervals",
        ["session_id", "kind", "started_at", "ended_at"],
    )


def downgrade() -> None:
    op.drop_index("ix_session_intervals_session_kind_start", table_name="session_intervals")
    op.drop_index("ix_study_sessions_owner_started", table_name="study_sessions")
    op.drop_index("ix_study_sessions_owner_status_created", table_name="study_sessions")
