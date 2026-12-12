"""Camera intervals, separate from head/gaze coverage."""
from alembic import op
import sqlalchemy as sa
revision='20261212_04'
down_revision='20261212_03'
branch_labels=None
depends_on=None

def upgrade():
    op.add_column('study_sessions',sa.Column('camera_history_started_at',sa.DateTime(timezone=True),nullable=True))
    op.create_table('camera_intervals',
        sa.Column('id',sa.String(36),primary_key=True),
        sa.Column('session_id',sa.String(36),sa.ForeignKey('study_sessions.id',ondelete='CASCADE'),nullable=False),
        sa.Column('stream_id',sa.String(36),nullable=False),
        sa.Column('started_at',sa.DateTime(timezone=True),nullable=False),
        sa.Column('last_seen_at',sa.DateTime(timezone=True),nullable=False),
        sa.Column('ended_at',sa.DateTime(timezone=True),nullable=True),
        sa.Column('end_reason',sa.String(32),nullable=True))
    op.create_index('ix_camera_intervals_session','camera_intervals',['session_id'])
    op.create_index('uix_camera_intervals_open','camera_intervals',['session_id'],unique=True,sqlite_where=sa.text('ended_at IS NULL'))

def downgrade():
    op.drop_table('camera_intervals')
    op.drop_column('study_sessions','camera_history_started_at')
