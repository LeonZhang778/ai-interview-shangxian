"""基于 Redis 的 AI 服务商分布式熔断器。"""

from __future__ import annotations

import logging
import time
from enum import Enum

from app.core.config import settings
from app.infrastructure.redis.client import redis_client

logger = logging.getLogger(__name__)

CIRCUIT_BREAKER_PREFIX = "circuit_breaker:"


class CircuitState(str, Enum):
    CLOSED = "closed"
    OPEN = "open"
    HALF_OPEN = "half_open"


class CircuitBreakerOpen(RuntimeError):
    """服务商熔断器处于 OPEN/HALF_OPEN 限流状态。"""


class CircuitBreaker:
    """跟踪单个服务商/模型的失败次数并控制故障转移。"""

    def __init__(
        self,
        failure_threshold: int = 5,
        recovery_timeout: int = 60,
        half_open_max_calls: int = 3,
    ) -> None:
        self.failure_threshold = failure_threshold
        self.recovery_timeout = recovery_timeout
        self.half_open_max_calls = half_open_max_calls

    @staticmethod
    def _key(name: str, suffix: str) -> str:
        return f"{CIRCUIT_BREAKER_PREFIX}{name}:{suffix}"

    async def _state(self, name: str) -> CircuitState:
        state = await redis_client.get(self._key(name, "state"))
        if not state:
            return CircuitState.CLOSED
        try:
            current = CircuitState(state)
        except ValueError:
            logger.warning("未知熔断器状态 %r，按 CLOSED 处理", state)
            return CircuitState.CLOSED

        if current is CircuitState.OPEN:
            opened_at = await redis_client.get(self._key(name, "opened_at"))
            try:
                if opened_at and time.time() - float(opened_at) >= self.recovery_timeout:
                    await self._set_state(name, CircuitState.HALF_OPEN)
                    return CircuitState.HALF_OPEN
            except (TypeError, ValueError):
                logger.warning("熔断器 %s 的 opened_at 无法解析: %r", name, opened_at)
        return current

    async def _set_state(self, name: str, state: CircuitState) -> None:
        state_key = self._key(name, "state")
        if state is CircuitState.OPEN:
            await redis_client.set_with_ttl(
                self._key(name, "opened_at"),
                str(time.time()),
                self.recovery_timeout * 2,
            )
        elif state is CircuitState.HALF_OPEN:
            await redis_client.delete(self._key(name, "half_open_calls"))
            await redis_client.delete(self._key(name, "half_open_success"))
        elif state is CircuitState.CLOSED:
            await redis_client.delete(self._key(name, "opened_at"))
            await redis_client.delete(self._key(name, "half_open_calls"))
            await redis_client.delete(self._key(name, "half_open_success"))
        await redis_client.set_with_ttl(
            state_key,
            state.value,
            max(self.recovery_timeout * 3, 60),
        )

    async def get_state(self, name: str) -> CircuitState:
        """读取状态；Redis 连接异常由调用方处理为 fail-open。"""
        return await self._state(name)

    async def allow_call(self, name: str) -> bool:
        """检查是否可以调用，OPEN 或半开并发已满时抛出异常。"""
        state = await self._state(name)
        if state is CircuitState.CLOSED:
            return True
        if state is CircuitState.OPEN:
            raise CircuitBreakerOpen(f"Circuit breaker {name} is open")

        calls = await redis_client.incr_with_ttl(
            self._key(name, "half_open_calls"),
            self.recovery_timeout,
        )
        if calls > self.half_open_max_calls:
            raise CircuitBreakerOpen(
                f"Circuit breaker {name} half-open limit reached"
            )
        return True

    async def record_success(self, name: str) -> None:
        state = await self._state(name)
        if state is CircuitState.HALF_OPEN:
            successes = await redis_client.incr_with_ttl(
                self._key(name, "half_open_success"),
                self.recovery_timeout,
            )
            if successes >= 1:
                await self._set_state(name, CircuitState.CLOSED)
        elif state is CircuitState.CLOSED:
            await redis_client.delete(self._key(name, "failure_count"))

    async def record_failure(self, name: str) -> None:
        state = await self._state(name)
        if state is CircuitState.HALF_OPEN:
            await self._set_state(name, CircuitState.OPEN)
            return
        if state is CircuitState.CLOSED:
            failures = await redis_client.incr_with_ttl(
                self._key(name, "failure_count"),
                self.recovery_timeout,
            )
            if failures >= self.failure_threshold:
                await self._set_state(name, CircuitState.OPEN)
                logger.warning("熔断器 %s 已打开，连续失败次数=%s", name, failures)

    async def reset(self, name: str) -> None:
        """手动恢复服务商调用。"""
        await self._set_state(name, CircuitState.CLOSED)
        await redis_client.delete(self._key(name, "failure_count"))


circuit_breaker = CircuitBreaker(
    failure_threshold=getattr(settings, "CIRCUIT_BREAKER_FAILURE_THRESHOLD", 5),
    recovery_timeout=getattr(settings, "CIRCUIT_BREAKER_RECOVERY_TIMEOUT", 60),
    half_open_max_calls=getattr(settings, "CIRCUIT_BREAKER_HALF_OPEN_MAX_CALLS", 3),
)
