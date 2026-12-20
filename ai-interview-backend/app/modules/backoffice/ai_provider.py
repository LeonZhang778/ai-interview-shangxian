"""AI服务商配置管理服务

提供服务商的增删改查、连接测试、模型列表获取和激活功能。
激活时会将 Redis 缓存的 active_provider 失效，让 ai_service 在下次
请求时重新从数据库加载最新配置。
"""

import time
import logging
from typing import List, Optional, Dict, Any
from sqlalchemy.ext.asyncio import AsyncSession
from sqlalchemy import select, text
from openai import AsyncOpenAI, APIConnectionError, AuthenticationError

from app.models.ai_provider import AIProvider
from app.infrastructure.ai.realtime import VOICE, adapter_for
from app.schemas.backoffice.ai_provider import (
    AIProviderCreate,
    AIProviderResponse,
    TestConnectionResponse,
    FetchModelsResponse,
    ModelInfo,
    AddModelRequest,
)
from app.shared.exceptions.http import APIException
from app.modules.backoffice.repository import ai_provider_repository
from fastapi import status

logger = logging.getLogger(__name__)

# Redis key 前缀，与 ai_service.py 中保持一致
ACTIVE_PROVIDER_CACHE_KEY_PREFIX = "active_provider:v2:"


def _merge_models(*collections: Optional[List[Dict[str, Any]]]) -> List[Dict[str, Any]]:
    """Union provider-discovered and manually-added model choices by stable ID."""
    merged: Dict[str, Dict[str, Any]] = {}
    for collection in collections:
        for item in collection or []:
            if not isinstance(item, dict):
                continue
            model_id = item.get("id")
            if not isinstance(model_id, str) or not model_id.strip():
                continue
            current = merged.setdefault(model_id, {"id": model_id})
            current.update({key: value for key, value in item.items() if value is not None})
    return list(merged.values())


class AIProviderService:
    @staticmethod
    async def _lock_priority_group(db: AsyncSession, provider_type: str) -> None:
        """Serialize slot changes per model type, including the empty-table case."""
        await db.execute(
            text("SELECT pg_advisory_xact_lock(hashtext(:lock_name)::bigint)"),
            {"lock_name": f"ai_provider_priority:{provider_type}"},
        )

    @staticmethod
    async def _priority_rows(db: AsyncSession, provider_type: str) -> List[AIProvider]:
        result = await db.execute(
            select(AIProvider)
            .where(AIProvider.provider_type == provider_type)
            .order_by(AIProvider.priority.asc(), AIProvider.id.asc())
            .with_for_update()
        )
        return list(result.scalars().all())


    @staticmethod
    async def list_providers(
        db: AsyncSession,
        provider_type: Optional[str] = None
    ) -> List[AIProviderResponse]:
        """获取服务商列表，可按类型过滤"""
        providers = await ai_provider_repository.list_providers(db, provider_type)
        return [AIProviderResponse.model_validate(p) for p in providers]

    @staticmethod
    async def get_provider(
        db: AsyncSession,
        provider_id: int
    ) -> Optional[AIProviderResponse]:
        """获取单个服务商详情"""
        provider = await ai_provider_repository.get_by_id(db, provider_id)
        if not provider:
            return None
        return AIProviderResponse.model_validate(provider)

    @staticmethod
    async def create_provider(
        db: AsyncSession,
        provider_data: AIProviderCreate
    ) -> AIProviderResponse:
        """Create a provider only in an unoccupied slot of its service type."""
        if await ai_provider_repository.get_by_name(db, provider_data.name):
            raise APIException(
                status_code=status.HTTP_400_BAD_REQUEST,
                message=f"服务商名称 '{provider_data.name}' 已存在",
            )

        await AIProviderService._lock_priority_group(db, provider_data.provider_type)
        rows = await AIProviderService._priority_rows(db, provider_data.provider_type)
        occupied = next((row for row in rows if row.priority == provider_data.priority), None)
        if occupied:
            raise APIException(
                status_code=status.HTTP_409_CONFLICT,
                message=f"优先级 {provider_data.priority} 已由「{occupied.name}」占用，请选择空闲优先级",
            )

        models = _merge_models(provider_data.models, [{"id": provider_data.selected_model}] if provider_data.selected_model else [])
        provider = AIProvider(
            name=provider_data.name,
            provider_type=provider_data.provider_type,
            base_url=provider_data.base_url,
            api_key=provider_data.api_key,
            extra_headers=provider_data.extra_headers,
            extra_options=provider_data.extra_options,
            models=models,
            selected_model=provider_data.selected_model,
            priority=provider_data.priority,
            is_active=False,
        )
        if provider.provider_type == VOICE:
            provider.extra_options = adapter_for(provider).options
            provider.models = [{"id": provider.selected_model}]
        await ai_provider_repository.create(db, provider)
        return AIProviderResponse.model_validate(provider)

    @staticmethod
    async def update_provider(
        db: AsyncSession,
        provider_id: int,
        update_data: Dict[str, Any]
    ) -> Optional[AIProviderResponse]:
        """Update a provider; selecting an occupied slot atomically swaps the two tiers."""
        provider = await ai_provider_repository.get_by_id(db, provider_id)
        if not provider:
            return None
        if "provider_type" in update_data and update_data["provider_type"] != provider.provider_type:
            raise APIException(
                status_code=status.HTTP_400_BAD_REQUEST,
                message="已创建的服务商不能直接切换类型；请新建目标类型配置，避免不同服务类型优先级混淆",
            )

        await AIProviderService._lock_priority_group(db, provider.provider_type)
        rows = await AIProviderService._priority_rows(db, provider.provider_type)
        provider = next((row for row in rows if row.id == provider_id), None)
        if not provider:
            return None

        if "name" in update_data and update_data["name"] != provider.name:
            if await ai_provider_repository.get_by_name(db, update_data["name"], exclude_id=provider_id):
                raise APIException(
                    status_code=status.HTTP_400_BAD_REQUEST,
                    message=f"服务商名称 '{update_data['name']}' 已存在",
                )

        update_data.pop("is_active", None)
        requested_priority = update_data.pop("priority", provider.priority)
        routing_changed = requested_priority != provider.priority
        if requested_priority != provider.priority:
            occupant = next(
                (row for row in rows if row.id != provider.id and row.priority == requested_priority),
                None,
            )
            if occupant:
                old_priority = provider.priority
                routing_changed = routing_changed or bool(occupant.is_active)
                occupant.priority = old_priority
                logger.info(
                    "AI 服务优先级交换: type=%s provider_id=%s<->%s priority=%s<->%s",
                    provider.provider_type, provider.id, occupant.id, old_priority, requested_priority,
                )
            provider.priority = requested_priority

        if "models" in update_data:
            update_data["models"] = _merge_models(provider.models, update_data["models"])
        voice_changed = provider.provider_type == VOICE and any(
            key in update_data and update_data[key] != getattr(provider, key)
            for key in ('base_url', 'selected_model', 'api_key', 'extra_options')
        )
        for key, value in update_data.items():
            setattr(provider, key, value)
        if provider.provider_type == VOICE:
            provider.extra_options = adapter_for(provider).options
            provider.models = [{"id": provider.selected_model}]
            if voice_changed:
                provider.last_test_status = provider.last_test_message = None
                provider.last_called_at = provider.last_call_status = provider.last_call_model = None
        elif provider.selected_model:
            provider.models = _merge_models(provider.models, [{"id": provider.selected_model}])

        await ai_provider_repository.save(db, provider)
        await db.commit()
        if provider.is_active or routing_changed:
            await AIProviderService._invalidate_cache(provider.provider_type)
        return AIProviderResponse.model_validate(provider)

    @staticmethod
    async def delete_provider(
        db: AsyncSession,
        provider_id: int
    ) -> bool:
        """Delete active or inactive provider and compact its type's remaining tiers."""
        provider = await ai_provider_repository.get_by_id(db, provider_id)
        if not provider:
            return False
        provider_type = provider.provider_type
        await AIProviderService._lock_priority_group(db, provider_type)
        rows = await AIProviderService._priority_rows(db, provider_type)
        provider = next((row for row in rows if row.id == provider_id), None)
        if not provider:
            return False

        was_active = bool(provider.is_active)
        await ai_provider_repository.delete(db, provider_id)
        await db.flush()
        remaining = [row for row in rows if row.id != provider_id]
        for position, row in enumerate(remaining, start=1):
            row.priority = position

        # If the deleted provider was the only active tier, promote the next
        # configured model so deleting the primary does not silently disable AI.
        if provider_type != VOICE and was_active and remaining and not any(row.is_active and row.selected_model for row in remaining):
            replacement = next((row for row in remaining if row.selected_model), None)
            if replacement:
                replacement.is_active = True
                logger.info(
                    "AI 服务删除后自动接替: type=%s provider_id=%s priority=%s",
                    provider_type, replacement.id, replacement.priority,
                )
        await db.commit()
        await AIProviderService._invalidate_cache(provider_type)
        logger.info(
            "AI 服务配置已删除并重新整理优先级: type=%s provider_id=%s was_active=%s",
            provider_type, provider_id, was_active,
        )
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
        api_key: Optional[str],
        extra_headers: Optional[Dict[str, str]] = None,
        *,
        db: Optional[AsyncSession] = None,
        provider_id: Optional[int] = None,
    ) -> FetchModelsResponse:
        """通过 /v1/models 拉取模型；编辑已有配置时立即合并持久化目录。"""
        provider = None
        if provider_id:
            if db is None:
                raise APIException(status_code=status.HTTP_500_INTERNAL_SERVER_ERROR, message="无法加载服务商配置")
            provider = await ai_provider_repository.get_by_id(db, provider_id)
            if not provider:
                raise APIException(status_code=status.HTTP_404_NOT_FOUND, message="服务商配置不存在")
            if provider.provider_type == VOICE:
                raise APIException(message="实时语音协议不支持拉取模型")
            base_url = base_url or provider.base_url
            if not api_key or api_key == "********":
                api_key = provider.api_key
            if not extra_headers:
                extra_headers = provider.extra_headers
        if not api_key:
            raise APIException(status_code=status.HTTP_400_BAD_REQUEST, message="请填写 API Key，或先选择已有服务商配置")
        try:
            client = AsyncOpenAI(
                api_key=api_key,
                base_url=base_url,
                default_headers=extra_headers or {},
                timeout=20.0,
            )
            response = await client.models.list()
            models = [ModelInfo(
                id=m.id,
                name=getattr(m, "name", None) or m.id,
                context_window=getattr(m, "context_window", None),
                max_tokens=getattr(m, "max_tokens", None) or getattr(m, "max_completion_tokens", None),
            ) for m in response.data]
            if provider is not None and db is not None:
                provider.models = _merge_models(provider.models, [model.model_dump(exclude_none=True) for model in models])
                await ai_provider_repository.save(db, provider)
                await db.commit()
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
        provider = await ai_provider_repository.get_by_id(db, provider_id)
        if not provider:
            return None

        if provider.provider_type == VOICE:
            raise APIException(message="实时语音模型由协议指定，不支持手动添加")
        current_models: List[Dict] = list(provider.models or [])

        new_model: Dict[str, Any] = {"id": model_data.model_id}
        if model_data.model_name:
            new_model["name"] = model_data.model_name
        if model_data.context_window:
            new_model["context_window"] = model_data.context_window
        if model_data.max_tokens:
            new_model["max_tokens"] = model_data.max_tokens

        # 拉取与手动添加均可重复提交；按 ID 合并而不产生重复选项。
        provider.models = _merge_models(current_models, [new_model])
        await ai_provider_repository.save(db, provider)
        await db.commit()
        return AIProviderResponse.model_validate(provider)

    @staticmethod
    async def activate_provider(
        db: AsyncSession,
        provider_id: int
    ) -> Optional[AIProviderResponse]:
        """将指定服务商加入故障转移链路。激活后失效 Redis 缓存。

        同类型的多个不同梯队服务商可以同时激活，priority 唯一且由后端严格排序。
        """
        provider = await ai_provider_repository.get_by_id(db, provider_id)
        if not provider:
            return None

        if not provider.selected_model:
            raise APIException(
                status_code=status.HTTP_400_BAD_REQUEST,
                message="请先选择要使用的模型，再激活服务商"
            )

        if provider.provider_type == VOICE:
            adapter_for(provider)
        # 激活目标服务商；不要停用同类型的其他 provider，
        # 否则 priority=2/3 的备用链路无法被查询到。
        provider.is_active = True
        await ai_provider_repository.save(db, provider)
        await db.commit()

        # 失效 Redis 中的缓存，让 ai_service 在下次请求时重新加载
        await AIProviderService._invalidate_cache(provider.provider_type)

        return AIProviderResponse.model_validate(provider)

    @staticmethod
    async def _invalidate_cache(provider_type: str) -> None:
        """失效 Redis 中的单 provider 与多 provider 配置缓存。"""
        from app.infrastructure.redis.client import redis_client
        cache_keys = [f"{ACTIVE_PROVIDER_CACHE_KEY_PREFIX}{provider_type}"]
        for max_priority in (3, 10, 100):
            cache_keys.append(f"{ACTIVE_PROVIDER_CACHE_KEY_PREFIX}{provider_type}:all:1-{max_priority}")
        failures = []
        for cache_key in cache_keys:
            try:
                await redis_client.delete(cache_key)
            except Exception as exc:
                failures.append(type(exc).__name__)
        if failures:
            logger.warning("部分 AI 服务商缓存失效失败 type=%s failures=%s", provider_type, failures)
        else:
            logger.info("已失效 AI 服务商缓存: %s", ", ".join(cache_keys))


# 服务实例
ai_provider_service = AIProviderService()
