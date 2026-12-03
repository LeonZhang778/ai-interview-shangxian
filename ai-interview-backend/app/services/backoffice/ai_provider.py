"""AI服务商配置管理服务

提供服务商的增删改查、连接测试、模型列表获取和激活功能。
激活时会将 Redis 缓存的 active_provider 失效，让 ai_service 在下次
请求时重新从数据库加载最新配置。
"""

import time
import logging
from typing import List, Optional, Dict, Any
from sqlalchemy.ext.asyncio import AsyncSession
from sqlalchemy import select, update, delete
from openai import AsyncOpenAI, APIConnectionError, AuthenticationError

from app.models.ai_provider import AIProvider
from app.schemas.backoffice.ai_provider import (
    AIProviderCreate,
    AIProviderResponse,
    TestConnectionResponse,
    FetchModelsResponse,
    ModelInfo,
    AddModelRequest,
)
from app.exceptions.http_exceptions import APIException
from fastapi import status

logger = logging.getLogger(__name__)

# Redis key 前缀，与 ai_service.py 中保持一致
ACTIVE_PROVIDER_CACHE_KEY_PREFIX = "active_provider:"


class AIProviderService:

    @staticmethod
    async def list_providers(
        db: AsyncSession,
        provider_type: Optional[str] = None
    ) -> List[AIProviderResponse]:
        """获取服务商列表，可按类型过滤"""
        query = select(AIProvider).order_by(AIProvider.created_at.desc())
        if provider_type:
            query = query.where(AIProvider.provider_type == provider_type)

        result = await db.execute(query)
        providers = result.scalars().all()
        return [AIProviderResponse.model_validate(p) for p in providers]

    @staticmethod
    async def get_provider(
        db: AsyncSession,
        provider_id: int
    ) -> Optional[AIProviderResponse]:
        """获取单个服务商详情"""
        result = await db.execute(
            select(AIProvider).where(AIProvider.id == provider_id)
        )
        provider = result.scalar_one_or_none()
        if not provider:
            return None
        return AIProviderResponse.model_validate(provider)

    @staticmethod
    async def create_provider(
        db: AsyncSession,
        provider_data: AIProviderCreate
    ) -> AIProviderResponse:
        """创建新的服务商配置"""
        # 检查名称唯一性
        existing = await db.execute(
            select(AIProvider).where(AIProvider.name == provider_data.name)
        )
        if existing.scalar_one_or_none():
            raise APIException(
                status_code=status.HTTP_400_BAD_REQUEST,
                message=f"服务商名称 '{provider_data.name}' 已存在"
            )

        provider = AIProvider(
            name=provider_data.name,
            provider_type=provider_data.provider_type,
            base_url=provider_data.base_url,
            api_key=provider_data.api_key,
            extra_headers=provider_data.extra_headers,
            extra_options=provider_data.extra_options,
            selected_model=provider_data.selected_model,
            is_active=False,
        )
        db.add(provider)
        await db.flush()
        await db.refresh(provider)
        return AIProviderResponse.model_validate(provider)

    @staticmethod
    async def update_provider(
        db: AsyncSession,
        provider_id: int,
        update_data: Dict[str, Any]
    ) -> Optional[AIProviderResponse]:
        """更新服务商配置。如果更新的是激活中的服务商，自动失效 Redis 缓存。"""
        result = await db.execute(
            select(AIProvider).where(AIProvider.id == provider_id)
        )
        provider = result.scalar_one_or_none()
        if not provider:
            return None

        # 检查名称唯一性（如果名称有变化）
        if "name" in update_data and update_data["name"] != provider.name:
            existing = await db.execute(
                select(AIProvider).where(
                    AIProvider.name == update_data["name"],
                    AIProvider.id != provider_id
                )
            )
            if existing.scalar_one_or_none():
                raise APIException(
                    status_code=status.HTTP_400_BAD_REQUEST,
                    message=f"服务商名称 '{update_data['name']}' 已存在"
                )

        # 不允许通过 update 直接修改 is_active，要用 activate_provider
        update_data.pop("is_active", None)

        for key, value in update_data.items():
            setattr(provider, key, value)

        await db.flush()
        await db.refresh(provider)

        # 如果更新的是激活中的服务商，失效 Redis 缓存
        if provider.is_active:
            await AIProviderService._invalidate_cache(provider.provider_type)

        return AIProviderResponse.model_validate(provider)

    @staticmethod
    async def delete_provider(
        db: AsyncSession,
        provider_id: int
    ) -> bool:
        """删除服务商配置，不允许删除激活中的服务商"""
        result = await db.execute(
            select(AIProvider).where(AIProvider.id == provider_id)
        )
        provider = result.scalar_one_or_none()
        if not provider:
            return False

        if provider.is_active:
            raise APIException(
                status_code=status.HTTP_400_BAD_REQUEST,
                message="不能删除激活中的服务商，请先切换到其他服务商"
            )

        await db.execute(delete(AIProvider).where(AIProvider.id == provider_id))
        return True

    @staticmethod
    async def test_connection(
        base_url: str,
        api_key: str,
        extra_headers: Optional[Dict[str, str]] = None
    ) -> TestConnectionResponse:
        """测试 API 连接可用性。

        发起一个轻量的 models.list 请求，测量响应时间并返回状态。
        不写入数据库。
        """
        start_ms = int(time.time() * 1000)
        try:
            client = AsyncOpenAI(
                api_key=api_key,
                base_url=base_url,
                default_headers=extra_headers or {},
                timeout=15.0,
            )
            await client.models.list()
            elapsed = int(time.time() * 1000) - start_ms
            return TestConnectionResponse(
                status="success",
                message="连接成功",
                response_time_ms=elapsed,
            )
        except AuthenticationError as e:
            return TestConnectionResponse(
                status="failed",
                message=f"认证失败：API Key 无效（{e.message}）",
                response_time_ms=int(time.time() * 1000) - start_ms,
            )
        except APIConnectionError as e:
            return TestConnectionResponse(
                status="failed",
                message=f"连接失败：无法连接到 {base_url}（{str(e)}）",
                response_time_ms=int(time.time() * 1000) - start_ms,
            )
        except Exception as e:
            logger.warning("test_connection error: %s", e)
            return TestConnectionResponse(
                status="failed",
                message=f"连接失败：{str(e)}",
                response_time_ms=int(time.time() * 1000) - start_ms,
            )

    @staticmethod
    async def fetch_models(
        base_url: str,
        api_key: str,
        extra_headers: Optional[Dict[str, str]] = None
    ) -> FetchModelsResponse:
        """通过 /v1/models 接口拉取服务商提供的模型列表"""
        try:
            client = AsyncOpenAI(
                api_key=api_key,
                base_url=base_url,
                default_headers=extra_headers or {},
                timeout=20.0,
            )
            response = await client.models.list()
            models = []
            for m in response.data:
                models.append(ModelInfo(
                    id=m.id,
                    name=getattr(m, "name", None) or m.id,
                    context_window=getattr(m, "context_window", None),
                    max_tokens=getattr(m, "max_tokens", None) or getattr(m, "max_completion_tokens", None),
                ))
            return FetchModelsResponse(models=models, count=len(models))
        except AuthenticationError as e:
            raise APIException(
                status_code=status.HTTP_400_BAD_REQUEST,
                message=f"认证失败：API Key 无效（{e.message}）"
            )
        except APIConnectionError as e:
            raise APIException(
                status_code=status.HTTP_400_BAD_REQUEST,
                message=f"连接失败：{str(e)}"
            )
        except Exception as e:
            logger.warning("fetch_models error: %s", e)
            raise APIException(
                status_code=status.HTTP_400_BAD_REQUEST,
                message=f"获取模型列表失败：{str(e)}"
            )

    @staticmethod
    async def add_model(
        db: AsyncSession,
        provider_id: int,
        model_data: AddModelRequest
    ) -> Optional[AIProviderResponse]:
        """手动添加模型到服务商的 models 列表"""
        result = await db.execute(
            select(AIProvider).where(AIProvider.id == provider_id)
        )
        provider = result.scalar_one_or_none()
        if not provider:
            return None

        current_models: List[Dict] = list(provider.models or [])

        # 检查是否已存在同 ID 的模型
        for m in current_models:
            if m.get("id") == model_data.model_id:
                raise APIException(
                    status_code=status.HTTP_400_BAD_REQUEST,
                    message=f"模型 '{model_data.model_id}' 已存在于此服务商"
                )

        new_model: Dict[str, Any] = {"id": model_data.model_id}
        if model_data.model_name:
            new_model["name"] = model_data.model_name
        if model_data.context_window:
            new_model["context_window"] = model_data.context_window
        if model_data.max_tokens:
            new_model["max_tokens"] = model_data.max_tokens

        current_models.append(new_model)
        # SQLAlchemy JSON 字段需要重新赋值才能触发脏标记
        provider.models = current_models
        await db.flush()
        await db.refresh(provider)
        return AIProviderResponse.model_validate(provider)

    @staticmethod
    async def activate_provider(
        db: AsyncSession,
        provider_id: int
    ) -> Optional[AIProviderResponse]:
        """激活指定服务商，同时停用同类型其他服务商。激活后失效 Redis 缓存。"""
        result = await db.execute(
            select(AIProvider).where(AIProvider.id == provider_id)
        )
        provider = result.scalar_one_or_none()
        if not provider:
            return None

        if not provider.selected_model:
            raise APIException(
                status_code=status.HTTP_400_BAD_REQUEST,
                message="请先选择要使用的模型，再激活服务商"
            )

        # 停用同类型所有服务商
        await db.execute(
            update(AIProvider)
            .where(
                AIProvider.provider_type == provider.provider_type,
                AIProvider.id != provider_id
            )
            .values(is_active=False)
        )

        # 激活目标服务商
        provider.is_active = True
        await db.flush()
        await db.refresh(provider)

        # 失效 Redis 中的缓存，让 ai_service 在下次请求时重新加载
        await AIProviderService._invalidate_cache(provider.provider_type)

        return AIProviderResponse.model_validate(provider)

    @staticmethod
    async def _invalidate_cache(provider_type: str) -> None:
        """失效 Redis 中的 active_provider 缓存"""
        try:
            from app.services.common.redis import redis_client
            cache_key = f"{ACTIVE_PROVIDER_CACHE_KEY_PREFIX}{provider_type}"
            await redis_client.delete(cache_key)
            logger.info("已失效 AI 服务商缓存: %s", cache_key)
        except Exception as e:
            # Redis 失效失败不影响数据库操作，记录日志即可
            logger.warning("Failed to invalidate provider cache: %s", e)


# 服务实例
ai_provider_service = AIProviderService()
