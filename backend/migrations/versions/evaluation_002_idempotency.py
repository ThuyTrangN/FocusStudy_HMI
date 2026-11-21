"""Deduplicate Evaluation creation requests."""
from alembic import op
import sqlalchemy as sa

revision = "evaluation_002"
down_revision = "evaluation_001"
branch_labels = None
depends_on = None


def upgrade():
    op.add_column("evaluations", sa.Column("request_id", sa.String(36), nullable=True))
    op.create_index("uq_evaluations_owner_request", "evaluations", ["owner_id", "request_id"], unique=True)


def downgrade():
    op.drop_index("uq_evaluations_owner_request", table_name="evaluations")
    op.drop_column("evaluations", "request_id")
