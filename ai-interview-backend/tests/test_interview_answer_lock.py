import asyncio

import pytest

from app.exceptions.http_exceptions import APIException
from app.services.client.interview_service import InterviewService
from app.services.common import redis as redis_module


def test_answer_lock_fails_closed_when_redis_is_unavailable(monkeypatch):
    class _Redis:
        async def set(self, *args, **kwargs):
            raise ConnectionError("redis unavailable")

    class _Client:
        redis = _Redis()

    monkeypatch.setattr(redis_module, "redis_client", _Client())

    with pytest.raises(APIException) as exc_info:
        asyncio.run(InterviewService._try_answer_lock(1, 0))

    assert exc_info.value.status_code == 503


def test_answer_lock_renewal_uses_owner_token_and_ttl(monkeypatch):
    renewed = asyncio.Event()
    calls = []

    class _Redis:
        async def eval(self, *args):
            calls.append(args)
            renewed.set()
            return 1

    class _Client:
        redis = _Redis()

    monkeypatch.setattr(redis_module, "redis_client", _Client())
    monkeypatch.setattr(InterviewService, "ANSWER_LOCK_RENEW_INTERVAL_SECONDS", 0.001)

    async def run():
        owner = asyncio.current_task()
        lost = asyncio.Event()
        task = asyncio.create_task(
            InterviewService._keep_answer_lock_alive(7, 2, "token", owner, lost)
        )
        await asyncio.wait_for(renewed.wait(), timeout=0.2)
        task.cancel()
        await asyncio.gather(task, return_exceptions=True)

    asyncio.run(run())

    assert calls == [(
        InterviewService._ANSWER_LOCK_RENEW_SCRIPT,
        1,
        InterviewService._answer_lock_key(7, 2),
        "token",
        InterviewService.ANSWER_LOCK_TTL_SECONDS,
    )]


def test_answer_lock_heartbeat_cancels_owner_when_renewal_fails(monkeypatch):
    called = asyncio.Event()

    class _Redis:
        async def eval(self, *args):
            called.set()
            raise ConnectionError("redis dropped")

    class _Client:
        redis = _Redis()

    monkeypatch.setattr(redis_module, "redis_client", _Client())
    monkeypatch.setattr(InterviewService, "ANSWER_LOCK_RENEW_INTERVAL_SECONDS", 0.001)

    async def run():
        owner = asyncio.current_task()
        lost = asyncio.Event()
        heartbeat = asyncio.create_task(
            InterviewService._keep_answer_lock_alive(7, 2, "token", owner, lost)
        )
        try:
            await called.wait()
            await asyncio.sleep(0)
        except asyncio.CancelledError:
            pass
        finally:
            heartbeat.cancel()
            await asyncio.gather(heartbeat, return_exceptions=True)
        return lost.is_set()

    assert asyncio.run(run()) is True
