from sqlalchemy import String, Text, Boolean, JSON, Integer, DateTime, Index, UniqueConstraint
from sqlalchemy.orm import Mapped, mapped_column
from typing import Optional
from datetime import datetime
from .base import BaseModel


class AIProvider(BaseModel):
    """AI服务商配置模型

    支持动态配置文本生成和图片生成的服务商，包括：
    - API连接信息（base_url, api_key）
    - 可用模型列表（动态获取或手动添加）
    - 额外请求头和选项（JSON存储）
    - 激活状态与故障转移优先级（同类型可同时激活多个服务商）
    """
    __tablename__ = "ai_providers"
    __table_args__ = (
        Index("idx_ai_providers_priority", "priority"),
        UniqueConstraint(
            "provider_type", "priority", name="uq_ai_providers_type_priority",
            deferrable=True, initially="DEFERRED",
        ),
    )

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

    # 故障转移优先级：数字越小越优先，1 为主用，2/3 为备用。
    priority: Mapped[int] = mapped_column(
        Integer,
        nullable=False,
        default=1,
        server_default="1",
        comment="故障转移优先级：1=主用，2=备用，3=降级备用",
    )

    # 最后一次真实调用状态：用于区分配置的主用模型与实际命中的模型。
    last_called_at: Mapped[Optional[datetime]] = mapped_column(
        DateTime(timezone=True), nullable=True, comment="最近一次实际调用时间"
    )
    last_call_status: Mapped[Optional[str]] = mapped_column(
        String(16), nullable=True, comment="最近一次调用结果: success | failed | skipped"
    )
    last_call_model: Mapped[Optional[str]] = mapped_column(
        String(100), nullable=True, comment="最近一次实际调用的模型ID"
    )

    # 状态
    is_active: Mapped[bool] = mapped_column(
        Boolean,
        default=False,
        nullable=False,
        index=True,
        comment="是否参与当前服务商故障转移链路"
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
