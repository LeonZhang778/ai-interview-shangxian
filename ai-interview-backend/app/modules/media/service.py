import os
import uuid
import base64
import logging
from datetime import datetime
from typing import Dict, Optional

import httpx
from sqlalchemy.ext.asyncio import AsyncSession

from app.models.image_task import ImageTask
from app.modules.media.repository import image_task_repository
from app.shared.exceptions.http import NotFoundError

logger = logging.getLogger(__name__)

UPLOAD_DIR = "uploads"
GENERATED_IMAGE_DIR = os.path.join(UPLOAD_DIR, "generated-images")


class ImageService:

    @staticmethod
    async def create_task(
        db: AsyncSession,
        user_id: int,
        prompt: str,
        negative_prompt: Optional[str] = None,
        width: int = 512,
        height: int = 512,
        steps: int = 20,
        cfg_scale: int = 7,
    ) -> Dict:
        task = ImageTask(
            user_id=user_id,
            prompt=prompt,
            negative_prompt=negative_prompt,
            width=width,
            height=height,
            steps=steps,
            cfg_scale=cfg_scale,
            status="pending",
        )
        await image_task_repository.create(db, task)
        await db.commit()
        return {
            "task_id": task.id,
            "status": task.status,
            "message": "图片生成任务已提交",
        }

    @staticmethod
    async def get_tasks(
        db: AsyncSession,
        user_id: int,
        page: int = 1,
        size: int = 20,
    ) -> Dict:
        offset = (page - 1) * size
        tasks, total = await image_task_repository.list_for_user(db, user_id, offset, size)

        items = [
            {
                "id": t.id,
                "prompt": t.prompt,
                "negative_prompt": t.negative_prompt,
                "width": t.width,
                "height": t.height,
                "steps": t.steps,
                "cfg_scale": t.cfg_scale,
                "status": t.status,
                "image_url": t.image_url,
                "error_message": t.error_message,
                "created_at": t.created_at.strftime("%Y-%m-%d %H:%M:%S") if t.created_at else None,
            }
            for t in tasks
        ]

        return {
            "items": items,
            "total": total,
            "page": page,
            "size": size,
            "has_more": (page * size) < total,
        }

    @staticmethod
    async def get_task(db: AsyncSession, task_id: int, user_id: int) -> Dict:
        task = await image_task_repository.get_for_user(db, task_id, user_id)
        if not task:
            raise NotFoundError(message="任务不存在")
        return {
            "id": task.id,
            "prompt": task.prompt,
            "negative_prompt": task.negative_prompt,
            "width": task.width,
            "height": task.height,
            "steps": task.steps,
            "cfg_scale": task.cfg_scale,
            "status": task.status,
            "image_url": task.image_url,
            "error_message": task.error_message,
            "created_at": task.created_at.strftime("%Y-%m-%d %H:%M:%S") if task.created_at else None,
        }

    @staticmethod
    async def mark_task_failed(db: AsyncSession, task_id: int, user_id: int, message: str) -> None:
        task = await image_task_repository.get_for_user(db, task_id, user_id)
        if not task:
            raise NotFoundError(message="任务不存在")
        task.status = "failed"
        task.error_message = message[:500]
        await image_task_repository.save(db)
        await db.commit()

    @staticmethod
    async def delete_task(db: AsyncSession, task_id: int, user_id: int) -> None:
        task = await image_task_repository.get_for_user(db, task_id, user_id)
        if not task:
            raise NotFoundError(message="任务不存在")

        # 删除图片文件
        if task.image_url:
            file_path = task.image_url.removeprefix("/uploads/")
            full_path = os.path.join(UPLOAD_DIR, file_path)
            if os.path.exists(full_path):
                os.remove(full_path)

        await image_task_repository.delete(db, task)
        await db.commit()

    @staticmethod
    async def generate_image(
        prompt: str,
        negative_prompt: Optional[str] = None,
        width: int = 512,
        height: int = 512,
    ) -> bytes:
        """Generate through the configured image-provider tiers in priority order."""
        from app.infrastructure.ai.service import (
            _get_active_providers, _get_client, _provider_circuit_key, _record_provider_call,
        )
        from app.infrastructure.ai.circuit_breaker import CircuitBreakerOpen, circuit_breaker

        providers = await _get_active_providers("image", min_priority=1, max_priority=100)
        last_error: Exception | None = None
        for provider_config in providers:
            model = provider_config.get("selected_model") or ""
            extra_options: dict = provider_config.get("extra_options") or {}
            extra_body: dict = {}
            if negative_prompt:
                extra_body["negative_prompt"] = negative_prompt
            circuit_key = _provider_circuit_key(provider_config)
            try:
                await circuit_breaker.allow_call(circuit_key)
            except CircuitBreakerOpen:
                await _record_provider_call(provider_config, "skipped")
                logger.warning("生图服务熔断跳过: provider_id=%s priority=%s model=%s", provider_config.get("provider_id", "unknown"), provider_config.get("priority", "unknown"), model)
                continue
            except Exception as exc:
                logger.warning("检查生图熔断状态失败，继续尝试: error_type=%s", type(exc).__name__)

            try:
                client = _get_client(provider_config)
                response = await client.images.generate(
                    model=model,
                    prompt=prompt,
                    size=f"{width}x{height}",
                    response_format="b64_json",
                    extra_body=extra_body or None,
                    **{key: value for key, value in extra_options.items() if key not in ("negative_prompt",)},
                )
                data_item = response.data[0]
                if data_item.b64_json:
                    image_data = base64.b64decode(data_item.b64_json, validate=True)
                elif data_item.url:
                    async with httpx.AsyncClient(timeout=60.0) as http:
                        image_response = await http.get(data_item.url)
                        image_response.raise_for_status()
                        image_data = image_response.content
                else:
                    raise ValueError("API 未返回图片数据")
                if not image_data:
                    raise ValueError("API 返回的图片内容为空")
                await _record_provider_call(provider_config, "success")
                try:
                    await circuit_breaker.record_success(circuit_key)
                except Exception:
                    logger.warning("记录生图熔断成功状态失败")
                return image_data
            except Exception as exc:
                last_error = exc
                await _record_provider_call(provider_config, "failed")
                try:
                    await circuit_breaker.record_failure(circuit_key)
                except Exception:
                    logger.warning("记录生图熔断失败状态失败")
                # Keep logs free of prompts and provider response bodies.
                logger.warning(
                    "生图服务调用失败，将按优先级尝试后续通道: provider_id=%s priority=%s model=%s error_type=%s",
                    provider_config.get("provider_id", "unknown"),
                    provider_config.get("priority", "unknown"),
                    model,
                    type(exc).__name__,
                )

        raise RuntimeError(
            f"图片生成失败：所有已启用的生图模型均不可用（最后错误类型：{type(last_error).__name__ if last_error else '无可用服务'}）"
        ) from last_error

    @staticmethod
    def save_image(image_data: bytes, task_id: int) -> str:
        """保存图片到本地文件系统，返回 URL 路径"""
        date_dir = datetime.now().strftime("%Y%m%d")
        save_dir = os.path.join(GENERATED_IMAGE_DIR, date_dir)
        os.makedirs(save_dir, exist_ok=True)

        filename = f"img_{task_id}_{uuid.uuid4().hex[:8]}.png"
        file_path = os.path.join(save_dir, filename)

        with open(file_path, "wb") as f:
            f.write(image_data)

        return f"/uploads/generated-images/{date_dir}/{filename}"


image_service = ImageService()
