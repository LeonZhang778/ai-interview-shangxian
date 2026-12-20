"""add failover priority to ai providers"""

from typing import Sequence, Union

from alembic import op
import sqlalchemy as sa


revision: str = "v4b5c6d7e8f9"
down_revision: Union[str, None] = "u3a4b5c6d7e8"
branch_labels: Union[str, Sequence[str], None] = None
depends_on: Union[str, Sequence[str], None] = None


def upgrade() -> None:
    bind = op.get_bind()
    inspector = sa.inspect(bind)
    columns = {column["name"] for column in inspector.get_columns("ai_providers")}
    if "priority" not in columns:
        op.add_column(
            "ai_providers",
            sa.Column(
                "priority",
                sa.Integer(),
                nullable=False,
                server_default=sa.text("1"),
                comment="故障转移优先级：1=主用，2=备用，3=降级备用",
            ),
        )

    indexes = {index["name"] for index in inspector.get_indexes("ai_providers")}
    if "idx_ai_providers_priority" not in indexes:
        op.create_index(
            "idx_ai_providers_priority",
            "ai_providers",
            ["priority"],
            unique=False,
        )


def downgrade() -> None:
    bind = op.get_bind()
    inspector = sa.inspect(bind)
    indexes = {index["name"] for index in inspector.get_indexes("ai_providers")}
    if "idx_ai_providers_priority" in indexes:
        op.drop_index("idx_ai_providers_priority", table_name="ai_providers")

    columns = {column["name"] for column in inspector.get_columns("ai_providers")}
    if "priority" in columns:
        op.drop_column("ai_providers", "priority")
