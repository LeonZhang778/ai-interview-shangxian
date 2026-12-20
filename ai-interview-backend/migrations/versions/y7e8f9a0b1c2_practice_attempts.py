"""Store independent practice answers for validated mistake sources."""
from alembic import op
import sqlalchemy as sa

revision = 'y7e8f9a0b1c2'
down_revision = 'x6d7e8f9a0b1'
branch_labels = None
depends_on = None


def upgrade() -> None:
    op.create_table(
        'practice_attempts',
        sa.Column('id', sa.Integer(), primary_key=True),
        sa.Column('user_id', sa.Integer(), sa.ForeignKey('users.id', ondelete='CASCADE'), nullable=False),
        sa.Column('interview_id', sa.Integer(), sa.ForeignKey('interviews.id', ondelete='CASCADE'), nullable=False),
        sa.Column('source_message_id', sa.Integer(), sa.ForeignKey('interview_messages.id', ondelete='CASCADE'), nullable=False),
        sa.Column('source_digest', sa.String(64), nullable=False),
        sa.Column('report_version', sa.String(64), nullable=False),
        sa.Column('idempotency_key', sa.String(64), nullable=False),
        sa.Column('answer', sa.Text(), nullable=False),
        sa.Column('status', sa.String(20), nullable=False, server_default='accepted'),
        sa.Column('created_at', sa.TIMESTAMP(timezone=True), server_default=sa.func.now(), nullable=False),
        sa.Column('updated_at', sa.TIMESTAMP(timezone=True), server_default=sa.func.now(), nullable=False),
        sa.UniqueConstraint('user_id', 'source_message_id', 'idempotency_key', name='uq_practice_submission'),
    )
    op.create_index('ix_practice_attempts_source_message_id', 'practice_attempts', ['source_message_id'])


def downgrade() -> None:
    op.drop_table('practice_attempts')
