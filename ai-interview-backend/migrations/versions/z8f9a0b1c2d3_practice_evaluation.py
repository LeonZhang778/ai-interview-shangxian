"""Independent, versioned evaluation of private practice answers."""
from alembic import op
import sqlalchemy as sa
from sqlalchemy.dialects.postgresql import JSONB

revision = 'z8f9a0b1c2d3'
down_revision = 'y7e8f9a0b1c2'
branch_labels = depends_on = None


def upgrade():
    op.add_column('practice_attempts', sa.Column('generation', sa.Integer(), nullable=False, server_default='0'))
    op.add_column('practice_attempts', sa.Column('deadline_at', sa.DateTime(timezone=True)))
    op.add_column('practice_attempts', sa.Column('retry_at', sa.DateTime(timezone=True)))
    op.add_column('practice_attempts', sa.Column('error_code', sa.String(24)))
    op.add_column('practice_attempts', sa.Column('evaluation', JSONB()))


def downgrade():
    for column in ('evaluation', 'error_code', 'retry_at', 'deadline_at', 'generation'):
        op.drop_column('practice_attempts', column)
