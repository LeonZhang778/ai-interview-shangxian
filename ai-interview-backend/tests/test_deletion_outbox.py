"""Run the PostgreSQL tests with RUN_OUTBOX_DB_TESTS=1 against local development only."""
import asyncio
import os
from datetime import datetime, timedelta, timezone
from unittest.mock import AsyncMock
from uuid import uuid4

import pytest
from sqlalchemy import event, func, select, update
from sqlalchemy.exc import IntegrityError
from sqlalchemy.ext.asyncio import async_sessionmaker, create_async_engine
from sqlalchemy.schema import CreateSchema, DropSchema

from app.core.config import settings
from app.infrastructure.database.base import Base
from app.infrastructure.database.engine import SQLALCHEMY_DATABASE_URL
from app.models import Token, User
from app.models.account_deletion_outbox import AccountDeletionOutbox as Outbox
from app.modules.auth import account_deletion
from app.modules.notification import deletion_outbox as outbox, email_tasks
from app.workers.celery_app import celery_app


def test_retry_intervals_and_beat_registration():
    assert [outbox.retry_delay(i).total_seconds() for i in (1, 2, 3, 4, 5, 1000)] == [
        60, 120, 180, 360, 720, 3600,
    ]
    entry = celery_app.conf.beat_schedule["sweep-deletion-emails"]
    assert entry["task"] == email_tasks.sweep_deletion_emails_task.name
    assert entry["options"]["queue"] == "celery"
    assert entry["schedule"] == 60
    assert email_tasks.deliver_deletion_email_task.ignore_result
    assert email_tasks.sweep_deletion_emails_task.ignore_result


def test_task_entrypoints_share_loop(monkeypatch):
    loops = []
    event_id = uuid4()

    async def deliver(key):
        loops.append(asyncio.get_running_loop())
        assert key == event_id
        return "sent"

    async def sweep():
        loops.append(asyncio.get_running_loop())
        return {"sent": 1}

    monkeypatch.setattr(outbox, "deliver", deliver)
    monkeypatch.setattr(outbox, "sweep", sweep)
    assert email_tasks.deliver_deletion_email_task.run(str(event_id)) == "sent"
    assert email_tasks.sweep_deletion_emails_task.run() == {"sent": 1}
    assert loops[0] is loops[1] and not loops[0].is_closed()


@pytest.fixture
def postgres(monkeypatch):
    if os.environ.get("RUN_OUTBOX_DB_TESTS") != "1":
        pytest.skip("requires local PostgreSQL; set RUN_OUTBOX_DB_TESTS=1")
    assert settings.ENV == "development" and settings.POSTGRES_HOST in ("localhost", "127.0.0.1")

    async def run(scenario, *, full_schema=False):
        schema = "test_outbox_" + uuid4().hex
        # No public fallback: a test cannot read or sweep real pending messages.
        engine = create_async_engine(SQLALCHEMY_DATABASE_URL, connect_args={"server_settings": {"search_path": schema}})
        sessions = async_sessionmaker(engine, expire_on_commit=False)
        monkeypatch.setattr(outbox, "async_session", sessions)
        try:
            async with engine.begin() as conn:
                await conn.execute(CreateSchema(schema))
                await conn.run_sync(Base.metadata.create_all if full_schema else Outbox.__table__.create)
            try:
                await scenario(sessions)
            finally:
                async with engine.begin() as conn:
                    await conn.run_sync(Base.metadata.drop_all if full_schema else Outbox.__table__.drop)
                    await conn.execute(DropSchema(schema))
        finally:
            await engine.dispose()

    return lambda scenario, **kwargs: asyncio.run(run(scenario, **kwargs))


async def _insert(sessions, **values):
    key = uuid4()
    async with sessions.begin() as db:
        db.add(Outbox(id=key, email="recipient@example.test", **values))
    return key


async def _due_now(sessions, key):
    async with sessions.begin() as db:
        await db.execute(update(Outbox).where(Outbox.id == key).values(next_attempt_at=func.now()))


def test_racing_fast_path_sweeps_and_replay_send_once(postgres, monkeypatch):
    calls = []

    async def send(email):
        calls.append(email)
        await asyncio.sleep(0.1)

    async def scenario(sessions):
        key = await _insert(sessions)
        await asyncio.gather(outbox.sweep(), outbox.deliver(key), outbox.deliver(key), outbox.sweep())
        assert await outbox.deliver(key) == "skipped"
        assert calls == ["recipient@example.test"]
        async with sessions() as db:
            assert await db.get(Outbox, key) is None

    monkeypatch.setattr(outbox.client_email_service, "send_account_deleted", send)
    postgres(scenario)


def test_smtp_failure_beyond_old_limit_then_recovery(postgres, monkeypatch, caplog):
    calls = []

    async def send(email):
        calls.append(email)
        if len(calls) <= 4:
            raise ConnectionError(email)

    async def scenario(sessions):
        key = await _insert(sessions)
        for attempt in range(1, 5):
            assert (await outbox.sweep())["deferred"] == 1
            assert await outbox.deliver(key) == "skipped"
            async with sessions() as db:
                row = await db.get(Outbox, key)
                assert row.attempts == attempt
                assert row.expires_at - row.created_at == timedelta(hours=24)
                assert row.next_attempt_at - row.updated_at == outbox.retry_delay(attempt)
            await _due_now(sessions, key)
        assert (await outbox.sweep())["sent"] == 1
        assert len(calls) == 5 and calls[0] not in caplog.text
        assert await outbox.deliver(key) == "skipped"

    monkeypatch.setattr(outbox.client_email_service, "send_account_deleted", send)
    postgres(scenario)


def test_expired_mail_never_sent_and_cleaned_during_backoff(postgres, monkeypatch):
    async def scenario(sessions):
        key = await _insert(sessions, expires_at=func.now(), next_attempt_at=func.now() + outbox.LEASE)
        due = await _insert(sessions, expires_at=func.now())
        assert await outbox.deliver(due) == "skipped"
        assert await outbox.sweep() == {"sent": 0, "deferred": 0, "expired": 2}
        async with sessions() as db:
            assert await db.get(Outbox, key) is None and await db.get(Outbox, due) is None

    monkeypatch.setattr(outbox.client_email_service, "send_account_deleted", lambda *_: pytest.fail("expired"))
    postgres(scenario)


def test_reclaimed_lease_fences_stale_worker(postgres, monkeypatch):
    async def scenario(sessions):
        key = await _insert(sessions)
        started, release = asyncio.Event(), asyncio.Event()

        async def send(email):
            if started.is_set():
                raise ConnectionError("new owner will retry")
            started.set()
            await release.wait()

        monkeypatch.setattr(outbox.client_email_service, "send_account_deleted", send)
        slow = asyncio.create_task(outbox.deliver(key))
        try:
            await asyncio.wait_for(started.wait(), timeout=5)
            assert await outbox.deliver(key) == "skipped"
            await _due_now(sessions, key)  # simulate the five-minute lease expiring
            assert (await outbox.sweep())["deferred"] == 1
        finally:
            release.set()
            result = await slow
        assert result == "stale"
        async with sessions() as db:
            assert (await db.get(Outbox, key)).attempts == 2

    postgres(scenario)


def test_failed_outbox_insert_rolls_back_user_and_token(postgres, monkeypatch):
    dispatch = AsyncMock()
    monkeypatch.setattr(account_deletion, "dispatch_deletion_email", dispatch)

    async def scenario(sessions):
        async with sessions.begin() as db:
            user = User(email="rollback@example.test", is_guest=False)
            db.add(user)
            await db.flush()
            uid = user.id
            db.add(Token(user_id=uid, token=uuid4().hex,
                         expires_at=datetime.now(timezone.utc) + timedelta(days=1)))

        async with sessions() as db:
            @event.listens_for(db.sync_session, "before_flush")
            def break_outbox_insert(session, *_):
                for row in session.new:
                    if isinstance(row, Outbox):
                        row.email = None  # force a real PostgreSQL NOT NULL violation

            user = await db.get(User, uid)
            with pytest.raises(IntegrityError) as error:
                await account_deletion.delete_user_account(db, user)
            assert error.value.orig.sqlstate == "23502"
            assert not db.in_transaction()

        dispatch.assert_not_awaited()
        async with sessions() as db:
            assert await db.get(User, uid) is not None
            assert await db.scalar(select(Token.id).where(Token.user_id == uid)) is not None
            assert await db.scalar(select(func.count()).select_from(Outbox)) == 0

    postgres(scenario, full_schema=True)
