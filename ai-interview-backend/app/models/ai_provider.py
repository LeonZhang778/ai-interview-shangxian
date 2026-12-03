from sqlalchemy import String, Text, Boolean, JSON
from sqlalchemy.orm import Mapped, mapped_column
from typing import Optional
from .base import BaseModel


class AIProvider(BaseModel):
    """AI服务商配置模型

    支持动态配置文本生成和图片生成的服务商，包括：
    - API连接信息（base_url, api_key）
    - 可用模型列表（动态获取或手动添加）
    - 额外请求头和选项（JSON存储）
    - 激活状态（同类型只能有一个激活）
    """
    __tablename__ = "ai_providers"

    id: Mapped[int] = mapped_column(primary_key=True, autoincrement=True)

    # 基础信息
    name: Mapped[str] = mapped_column(String(100), unique=True, nullable=False, comment="服务商显示名称")
    provider_type: Mapped[str] = mapped_column(
        String(20),
        nullable=False,
        index=True,
        comment="服务类型: text(文本生成) | image(图片生成)"
    )

    # API连接信息
    base_url: Mapped[str] = mapped_column(String(500), nullable=False, comment="API Base URL")
    api_key: Mapped[str] = mapped_column(Text, nullable=False, comment="API密钥（应加密存储）")

    # 扩展配置
    extra_headers: Mapped[Optional[dict]] = mapped_column(
        JSON,
        nullable=True,
        comment="额外的HTTP请求头，格式: {\"X-Custom-Header\": \"value\"}"
    )
    extra_options: Mapped[Optional[dict]] = mapped_column(
        JSON,
        nullable=True,
        comment="额外配置选项，格式: {\"timeout\": 60, \"max_retries\": 3}"
    )

    # 模型配置
    models: Mapped[Optional[list]] = mapped_column(
        JSON,
        nullable=True,
        comment="可用模型列表，格式: [{\"id\": \"gpt-4\", \"name\": \"GPT-4\", \"context_window\": 8192}]"
    )
    selected_model: Mapped[Optional[str]] = mapped_column(
        String(100),
        nullable=True,
        comment="当前选中的模型ID"
    )

    # 状态
    is_active: Mapped[bool] = mapped_column(
        Boolean,
        default=False,
        nullable=False,
        index=True,
        comment="是否为当前激活的服务商（同类型只能有一个激活）"
    )

    # 连接测试结果（可选，用于UI显示）
    last_test_status: Mapped[Optional[str]] = mapped_column(
        String(20),
        nullable=True,
        comment="最后一次连接测试状态: success | failed | pending"
    )
    last_test_message: Mapped[Optional[str]] = mapped_column(
        Text,
        nullable=True,
        comment="最后一次连接测试消息"
    )
