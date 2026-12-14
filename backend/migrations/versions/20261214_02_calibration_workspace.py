"""Persist timer hold for the complete calibration workspace."""
from alembic import op
import sqlalchemy as sa
revision='20261214_02'
down_revision='20261214_01'
branch_labels=None
depends_on=None

def upgrade():
    op.add_column('study_sessions',sa.Column('calibration_hold',sa.Integer(),nullable=False,server_default='0'))

def downgrade():
    # Native DROP COLUMN preserves child FK rows; batch recreation would cascade.
    op.drop_column('study_sessions', 'calibration_hold')
