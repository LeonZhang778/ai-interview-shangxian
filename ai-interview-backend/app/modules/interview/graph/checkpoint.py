"""Redis-backed LangGraph checkpoint lifecycle."""

from __future__ import annotations

import logging
from urllib.parse import quote

from langgraph.checkpoint.redis.aio import AsyncRedisSaver
from redis.asyncio import Redis

from app.core.config import settings

logger = logging.getLogger(__name__)


def build_redis_url(host: str, port: int, password: str, database: int) -> str:
    """Build a Redis URL without exposing credentials in logs."""
    encoded_password = quote(password, safe="")
    auth = f":{encoded_password}@" if password else ""
    return f"redis://{auth}{host}:{port}/{database}"


class RedisCheckpointManager:
    """Own one async Redis checkpoint saver per API worker process."""

    def __init__(self) -> None:
        self.redis_url = build_redis_url(
            settings.REDIS_HOST,
            settings.REDIS_PORT,
            settings.REDIS_PASSWORD,
            settings.REDIS_CHECKPOINT_DB,
        )
        self.ttl = {
            "default_ttl": settings.LANGGRAPH_CHECKPOINT_TTL_MINUTES,
            "refresh_on_read": True,
        }
        self.redis_client = Redis.from_url(self.redis_url)
        self.saver = AsyncRedisSaver(
            redis_client=self.redis_client,
            ttl=self.ttl,
            checkpoint_prefix="ai_interview_checkpoint",
            checkpoint_write_prefix="ai_interview_checkpoint_write",
        )
        self._started = False

    async def start(self) -> AsyncRedisSaver:
        """Connect, create indexes, and make the saver ready for graph calls.

        本地开发环境的 Redis 可能没装 RediSearch 模块（缺少 FT.INFO），
        这只会影响「模拟面试断点续跑」。若在这里直接抛错，整个 API 起不来，
        面经广场、投稿、收藏等完全不依赖 checkpoint 的接口也跟着不可用。
        因此按降级启动处理：记录告警后继续，真正用到 checkpoint 的调用会自行报错。
        """
        if not self._started:
            try:
                await self.saver.__aenter__()
                self._started = True
            except Exception as exc:  # noqa: BLE001 - 降级启动，任何原因都不阻断
                logger.warning(
                    "[Checkpoint] Redis checkpoint 初始化失败，已降级启动"
                    "（模拟面试断点续跑不可用）: %s",
                    exc,
                )
        return self.saver

    async def stop(self) -> None:
        """Close the saver connection during application shutdown."""
        if self._started:
            await self.saver.__aexit__(None, None, None)
            self._started = False
        await self.redis_client.aclose()


redis_checkpoint_manager = RedisCheckpointManager()
