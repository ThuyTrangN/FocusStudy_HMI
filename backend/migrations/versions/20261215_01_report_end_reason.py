"""Record explicit completion cause; legacy rows stay unknown."""
from alembic import op
import sqlalchemy as sa
revision='20261215_01'
down_revision='20261214_02'
branch_labels=None
depends_on=None
def upgrade():
    op.add_column('study_sessions',sa.Column('end_reason',sa.String(32),nullable=True))
def downgrade():
    op.drop_column('study_sessions','end_reason')
