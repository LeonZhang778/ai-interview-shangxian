import asyncio
import threading
import time

from app.services.client.auth import ClientAuthService
from app.core.security import AuthBase


class _Result:
    def __init__(self, value):
        self.value = value

    def scalar_one_or_none(self):
        return self.value


class _Db:
    def __init__(self, value):
        self.value = value

    async def execute(self, _query):
        return _Result(self.value)


def test_client_password_verification_runs_off_event_loop():
    main_thread = threading.get_ident()
    calls = []

    class _User:
        def verify_password(self, password):
            calls.append((threading.get_ident(), password))
            time.sleep(0.04)
            return True

    async def run():
        task = asyncio.create_task(ClientAuthService.authenticate_user(
            _Db(_User()), "user@example.test", "password"
        ))
        ticks = 0
        while not task.done():
            await asyncio.sleep(0.005)
            ticks += 1
        assert await task is not None
        return ticks

    ticks = asyncio.run(run())

    assert calls
    assert calls[0][0] != main_thread
    assert calls[0][1] == "password"
    assert ticks >= 2


def test_async_token_hash_helpers_run_sync_bcrypt_in_worker_thread(monkeypatch):
    main_thread = threading.get_ident()
    calls = []

    def blocking_hash(value):
        calls.append((threading.get_ident(), "hash", value))
        time.sleep(0.03)
        return "hashed"

    def blocking_verify(value, encoded):
        calls.append((threading.get_ident(), "verify", value, encoded))
        time.sleep(0.03)
        return True

    monkeypatch.setattr(AuthBase, "hash_token", staticmethod(blocking_hash))
    monkeypatch.setattr(AuthBase, "verify_token_hash", staticmethod(blocking_verify))

    async def run():
        hash_task = asyncio.create_task(AuthBase.hash_token_async("token"))
        verify_task = asyncio.create_task(AuthBase.verify_token_hash_async("token", "hash"))
        ticks = 0
        while not hash_task.done() or not verify_task.done():
            await asyncio.sleep(0.005)
            ticks += 1
        assert await hash_task == "hashed"
        assert await verify_task is True
        return ticks

    ticks = asyncio.run(run())

    assert len(calls) == 2
    assert all(call[0] != main_thread for call in calls)
    assert ticks >= 2
