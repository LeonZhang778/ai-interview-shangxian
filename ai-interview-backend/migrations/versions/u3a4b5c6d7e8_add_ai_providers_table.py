"""add ai_providers table for dynamic provider config

Revision ID: u3a4b5c6d7e8
Revises: t2f3a4b5c6d7
Create Date: 2026-12-03 16:30:00.000000

"""
from typing import Sequence, Union

from alembic import op
import sqlalchemy as sa
from sqlalchemy.dialects import postgresql

# revision identifiers, used by Alembic.
revision: str = "u3a4b5c6d7e8"
down_revision: Union[str, None] = "t2f3a4b5c6d7"
branch_labels: Union[str, Sequence[str], None] = None
depends_on: Union[str, Sequence[str], None] = None


def upgrade() -> None:
    op.create_table(
        "ai_providers",
        sa.Column("id", sa.Integer(), autoincrement=True, nullable=False),
        sa.Column(
            "name",
            sa.String(length=100),
            nullable=False,
            comment="服务商显示名称",
        ),
        sa.Column(
            "provider_type",
            sa.String(length=20),
            nullable=False,
            comment="服务类型: text(文本生成) | image(图片生成)",
        ),
        sa.Column(
            "base_url",
            sa.String(length=500),
            nullable=False,
            comment="API Base URL",
        ),
        sa.Column(
            "api_key",
            sa.Text(),
            nullable=False,
            comment="API密钥（应加密存储）",
        ),
        sa.Column(
            "extra_headers",
            postgresql.JSON(astext_type=sa.Text()),
            nullable=True,
            comment='额外的HTTP请求头，格式: {"X-Custom-Header": "value"}',
        ),
        sa.Column(
            "extra_options",
            postgresql.JSON(astext_type=sa.Text()),
            nullable=True,
            comment='额外配置选项，格式: {"timeout": 60, "max_retries": 3}',
        ),
        sa.Column(
            "models",
            postgresql.JSON(astext_type=sa.Text()),
            nullable=True,
            comment='可用模型列表，格式: [{"id": "gpt-4", "name": "GPT-4", "context_window": 8192}]',
        ),
        sa.Column(
            "selected_model",
            sa.String(length=100),
            nullable=True,
            comment="当前选中的模型ID",
        ),
        sa.Column(
            "is_active",
            sa.Boolean(),
            nullable=False,
            server_default=sa.text("false"),
            comment="是否为当前激活的服务商（同类型只能有一个激活）",
        ),
        sa.Column(
            "last_test_status",
            sa.String(length=20),
            nullable=True,
            comment="最后一次连接测试状态: success | failed | pending",
        ),
        sa.Column(
            "last_test_message",
            sa.Text(),
            nullable=True,
            comment="最后一次连接测试消息",
        ),
        sa.Column(
            "created_at",
            sa.TIMESTAMP(timezone=True),
            server_default=sa.text("now()"),
            nullable=False,
        ),
        sa.Column(
            "updated_at",
            sa.TIMESTAMP(timezone=True),
            server_default=sa.text("now()"),
            nullable=False,
        ),
        sa.PrimaryKeyConstraint("id"),
    )
    op.create_index(
        op.f("ix_ai_providers_provider_type"),
        "ai_providers",
        ["provider_type"],
        unique=False,
    )
    op.create_index(
        op.f("ix_ai_providers_is_active"),
        "ai_providers",
        ["is_active"],
        unique=False,
    )
    op.create_unique_constraint(
        "uq_ai_providers_name",
        "ai_providers",
        ["name"],
    )


def downgrade() -> None:
    op.drop_constraint("uq_ai_providers_name", "ai_providers", type_="unique")
    op.drop_index(op.f("ix_ai_providers_is_active"), table_name="ai_providers")
    op.drop_index(op.f("ix_ai_providers_provider_type"), table_name="ai_providers")
    op.drop_table("ai_providers")
