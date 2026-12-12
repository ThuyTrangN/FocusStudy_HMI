"""Persist reading positions without changing existing sessions/documents."""

from alembic import op
import sqlalchemy as sa

revision = "20261209_01"
down_revision = "20261206_01"
branch_labels = None
depends_on = None


def upgrade():
    op.create_table(
        "session_document_positions",
        sa.Column("session_id", sa.String(36), nullable=False),
        sa.Column("document_id", sa.String(36), nullable=False),
        sa.Column("page_number", sa.Integer(), nullable=False),
        sa.Column("zoom", sa.Integer(), nullable=False),
        sa.Column("updated_at", sa.DateTime(timezone=True), nullable=False),
        sa.PrimaryKeyConstraint("session_id", "document_id"),
        sa.ForeignKeyConstraint(
            ["session_id", "document_id"],
            ["session_documents.session_id", "session_documents.document_id"],
            ondelete="CASCADE", name="fk_reading_position_link",
        ),
        sa.CheckConstraint("page_number >= 1", name="ck_reading_position_page"),
        sa.CheckConstraint("zoom >= 25 AND zoom <= 400", name="ck_reading_position_zoom"),
    )


def downgrade():
    op.drop_table("session_document_positions")
