"""Track idempotent current-report weakness contributions."""
from typing import Sequence, Union

from alembic import op
import sqlalchemy as sa

revision: str = "x6d7e8f9a0b1"
down_revision: Union[str, None] = "w5c6d7e8f9a"
branch_labels: Union[str, Sequence[str], None] = None
depends_on: Union[str, Sequence[str], None] = None


def upgrade() -> None:
    op.create_table(
        "weakness_contributions",
        sa.Column("id", sa.Integer(), autoincrement=True, nullable=False),
        sa.Column("user_id", sa.Integer(), nullable=False),
        sa.Column("interview_id", sa.Integer(), nullable=False),
        sa.Column("keyword", sa.String(length=100), nullable=False),
        sa.Column("overall_score", sa.Float(), nullable=True),
        sa.Column("occurred_at", sa.DateTime(timezone=True), nullable=False),
        sa.Column("created_at", sa.TIMESTAMP(timezone=True), server_default=sa.text("now()"), nullable=False),
        sa.Column("updated_at", sa.TIMESTAMP(timezone=True), server_default=sa.text("now()"), nullable=False),
        sa.ForeignKeyConstraint(["interview_id"], ["interviews.id"], ondelete="CASCADE"),
        sa.ForeignKeyConstraint(["user_id"], ["users.id"], ondelete="CASCADE"),
        sa.PrimaryKeyConstraint("id"),
    )
    op.create_index(
        "uq_weakness_contributions_source_keyword",
        "weakness_contributions",
        ["user_id", "interview_id", "keyword"],
        unique=True,
    )
    op.create_index(
        "ix_weakness_contributions_user_keyword",
        "weakness_contributions",
        ["user_id", "keyword"],
        unique=False,
    )


def downgrade() -> None:
    op.drop_index("ix_weakness_contributions_user_keyword", table_name="weakness_contributions")
    op.drop_index("uq_weakness_contributions_source_keyword", table_name="weakness_contributions")
    op.drop_table("weakness_contributions")
