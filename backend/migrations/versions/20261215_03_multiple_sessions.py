"""Allow multiple ready/paused sessions while serializing active study timers."""
from alembic import op
import sqlalchemy as sa
revision='20261215_03'
down_revision='20261215_02'
branch_labels=None
depends_on=None

def upgrade():
    op.drop_index('uix_study_sessions_owner_open',table_name='study_sessions')
    op.create_index('uix_study_sessions_owner_engaged','study_sessions',['owner_id'],unique=True,
                    sqlite_where=sa.text("status IN ('running', 'break')"))

def downgrade():
    conflicts=op.get_bind().execute(sa.text("SELECT owner_id FROM study_sessions WHERE status IN ('ready','running','paused','break') GROUP BY owner_id HAVING count(*)>1 LIMIT 1")).first()
    if conflicts:
        raise RuntimeError('Cannot restore single-open-session rule while multiple unfinished sessions exist; finish or cancel them explicitly first.')
    op.drop_index('uix_study_sessions_owner_engaged',table_name='study_sessions')
    op.create_index('uix_study_sessions_owner_open','study_sessions',['owner_id'],unique=True,
                    sqlite_where=sa.text("status IN ('ready', 'running', 'paused', 'break')"))
