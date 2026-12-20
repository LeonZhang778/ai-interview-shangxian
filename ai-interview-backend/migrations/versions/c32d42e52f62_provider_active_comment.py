"""Document that multiple providers may participate in failover."""

from alembic import op
import sqlalchemy as sa

revision = "c32d42e52f62"
down_revision = "b21c31d41e51"
branch_labels = None
depends_on = None


def upgrade() -> None:
    op.alter_column(
        "ai_providers", "is_active", existing_type=sa.Boolean(),
        comment="是否参与当前服务商故障转移链路",
    )


def downgrade() -> None:
    op.alter_column(
        "ai_providers", "is_active", existing_type=sa.Boolean(),
        comment="是否为当前激活的服务商（同类型只能有一个激活）",
    )
