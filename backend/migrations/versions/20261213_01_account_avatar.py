"""Store normalized owner-only avatars independently of legacy user columns."""
from alembic import op
import sqlalchemy as sa

revision='20261213_01'
down_revision='20261212_04'
branch_labels=None
depends_on=None

def upgrade():
    op.create_table('user_avatars',
        sa.Column('user_id',sa.String(36),sa.ForeignKey('users.id',ondelete='CASCADE'),primary_key=True),
        sa.Column('content',sa.LargeBinary(),nullable=False),
        sa.Column('updated_at',sa.DateTime(timezone=True),nullable=False))

def downgrade():
    op.drop_table('user_avatars')
