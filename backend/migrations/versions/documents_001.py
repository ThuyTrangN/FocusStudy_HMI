"""Documents; users table must be supplied by Auth before applying."""
from alembic import op
import sqlalchemy as sa
revision = "documents_001"
down_revision = None
branch_labels = None
depends_on = None

def upgrade():
    if not sa.inspect(op.get_bind()).has_table("users"):
        raise RuntimeError("Apply Auth users migration first; coordinate down_revision with Huy.")
    op.create_table("documents",
        sa.Column("id", sa.String(), primary_key=True),
        sa.Column("owner_id", sa.String(), sa.ForeignKey("users.id", ondelete="RESTRICT"), nullable=False),
        sa.Column("filename", sa.String(), nullable=False),
        sa.Column("storage_key", sa.String(), nullable=False, unique=True),
        sa.Column("file_size", sa.Integer(), nullable=False),
        sa.Column("sha256", sa.String(64), nullable=False),
        sa.Column("page_count", sa.Integer(), nullable=False),
        sa.Column("created_at", sa.String(), nullable=False),
        sa.UniqueConstraint("owner_id", "sha256", name="uq_documents_owner_sha256"),
        sa.CheckConstraint("file_size > 0"), sa.CheckConstraint("page_count > 0"))
    op.create_index("ix_documents_owner_created", "documents", ["owner_id", "created_at", "id"])

def downgrade():
    op.drop_table("documents")
