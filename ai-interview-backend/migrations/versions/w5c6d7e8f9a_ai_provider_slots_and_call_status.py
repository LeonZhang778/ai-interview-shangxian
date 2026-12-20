"""Enforce unique provider tiers and retain last-call observability.

Existing duplicate tiers are deterministically normalized by their prior
priority/id order; no provider configuration or business history is removed.
"""
from typing import Sequence, Union

from alembic import op
import sqlalchemy as sa

revision: str = "w5c6d7e8f9a"
down_revision: Union[str, None] = "v4b5c6d7e8f9"
branch_labels: Union[str, Sequence[str], None] = None
depends_on: Union[str, Sequence[str], None] = None


def upgrade() -> None:
    # Keep the incumbent deterministic: preserve previous priority, then ID order.
    op.execute(sa.text("""
        WITH ranked AS (
            SELECT id, ROW_NUMBER() OVER (PARTITION BY provider_type ORDER BY priority, id) AS new_priority
            FROM ai_providers
        )
        UPDATE ai_providers AS provider
        SET priority = ranked.new_priority
        FROM ranked
        WHERE provider.id = ranked.id AND provider.priority <> ranked.new_priority
    """))
    op.create_unique_constraint(
        "uq_ai_providers_type_priority",
        "ai_providers",
        ["provider_type", "priority"],
        deferrable=True,
        initially="DEFERRED",
    )
    op.add_column("ai_providers", sa.Column("last_called_at", sa.DateTime(timezone=True), nullable=True, comment="最近一次实际调用时间"))
    op.add_column("ai_providers", sa.Column("last_call_status", sa.String(length=16), nullable=True, comment="最近一次调用结果: success | failed | skipped"))
    op.add_column("ai_providers", sa.Column("last_call_model", sa.String(length=100), nullable=True, comment="最近一次实际调用的模型ID"))


def downgrade() -> None:
    op.drop_column("ai_providers", "last_call_model")
    op.drop_column("ai_providers", "last_call_status")
    op.drop_column("ai_providers", "last_called_at")
    op.drop_constraint("uq_ai_providers_type_priority", "ai_providers", type_="unique")
