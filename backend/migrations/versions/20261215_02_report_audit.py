"""Append session audit transitions; never synthesize historical evidence."""
from alembic import op
import sqlalchemy as sa
revision='20261215_02'
down_revision='20261215_01'
branch_labels=None
depends_on=None
def upgrade():
    op.create_table('report_audit',sa.Column('id',sa.String(36),primary_key=True),
        sa.Column('session_id',sa.String(36),sa.ForeignKey('study_sessions.id',ondelete='CASCADE'),nullable=False),
        sa.Column('kind',sa.String(32),nullable=False),sa.Column('at',sa.DateTime(timezone=True),nullable=False),
        sa.Column('until',sa.DateTime(timezone=True)),sa.Column('ended_at',sa.DateTime(timezone=True)),sa.Column('payload',sa.JSON(),nullable=False))
    op.create_index('ix_report_audit_session_kind_at','report_audit',['session_id','kind','at'])
def downgrade():
    op.drop_table('report_audit')
