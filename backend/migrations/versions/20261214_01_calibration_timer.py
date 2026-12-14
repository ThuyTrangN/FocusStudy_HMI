"""Separate calibration intervals from active study time."""
from alembic import op
revision='20261214_01'
down_revision='20261213_01'
branch_labels=None
depends_on=None
def upgrade():
    with op.batch_alter_table('session_intervals') as batch:
        batch.drop_constraint('chk_session_intervals_kind',type_='check')
        batch.create_check_constraint('chk_session_intervals_kind',"kind IN ('active', 'paused', 'break', 'calibration')")
def downgrade():
    op.execute("UPDATE session_intervals SET kind='paused' WHERE kind='calibration'")
    with op.batch_alter_table('session_intervals') as batch:
        batch.drop_constraint('chk_session_intervals_kind',type_='check')
        batch.create_check_constraint('chk_session_intervals_kind',"kind IN ('active', 'paused', 'break')")
