"""Persist the current break countdown; existing breaks remain unplanned."""
import sqlalchemy as sa
from alembic import op

revision = "20261212_03"
down_revision = "20261212_02"
branch_labels = None
depends_on = None

def upgrade():
    op.add_column("study_sessions", sa.Column("break_duration_ms", sa.Integer(), nullable=True))
    op.add_column("study_sessions", sa.Column("break_ends_at", sa.DateTime(timezone=True), nullable=True))

def downgrade():
    op.drop_column("study_sessions", "break_ends_at")
    op.drop_column("study_sessions", "break_duration_ms")
