"""Add session_documents junction table, backfill from document_id, and add role column to users.

Revision ID: 0003_session_docs_admin
Revises: documents_001
Create Date: 2026-11-23

This migration:
1. Creates the session_documents many-to-many junction table linking sessions to PDFs.
2. Backfills existing study_sessions.document_id values into session_documents rows.
3. Adds a 'role' column to users (default 'user') for admin access control.
"""

from typing import Sequence, Union
from alembic import op
import sqlalchemy as sa

revision: str = "0003_session_docs_admin"
down_revision: Union[str, None] = "evaluation_002"
branch_labels: Union[str, Sequence[str], None] = None
depends_on: Union[str, Sequence[str], None] = None


def upgrade() -> None:
    # 1. session_documents junction table
    op.create_table(
        "session_documents",
        sa.Column("session_id", sa.String(length=36), sa.ForeignKey("study_sessions.id", ondelete="CASCADE"), nullable=False),
        sa.Column("document_id", sa.String(length=36), sa.ForeignKey("documents.id", ondelete="CASCADE"), nullable=False),
        sa.Column("linked_at", sa.DateTime(timezone=True), nullable=False),
        sa.PrimaryKeyConstraint("session_id", "document_id"),
    )
    op.create_index("ix_session_documents_document", "session_documents", ["document_id"])

    # 2. Backfill: copy non-null document_id from study_sessions into session_documents
    conn = op.get_bind()
    conn.execute(sa.text(
        "INSERT INTO session_documents (session_id, document_id, linked_at) "
        "SELECT id, document_id, COALESCE(created_at, datetime('now')) "
        "FROM study_sessions WHERE document_id IS NOT NULL"
    ))

    # 3. Add role column to users if not present (default 'user')
    inspector = sa.inspect(conn)
    cols = [c["name"] for c in inspector.get_columns("users")]
    if "role" not in cols:
        with op.batch_alter_table("users") as batch_op:
            batch_op.add_column(sa.Column("role", sa.String(length=16), nullable=False, server_default="user"))


def downgrade() -> None:
    op.drop_table("session_documents")
