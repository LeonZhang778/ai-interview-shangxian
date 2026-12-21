"""Opt in with RUN_GUEST_DB_TESTS=1 on a local development PostgreSQL instance."""
import asyncio
import os
from datetime import datetime, timedelta, timezone
from uuid import uuid4

import httpx
import pytest
from fastapi import FastAPI
from sqlalchemy import func, null, select
from sqlalchemy.ext.asyncio import async_sessionmaker, create_async_engine
from sqlalchemy.schema import CreateSchema, DropSchema

from app.api.backoffice.deps import get_current_admin
from app.api.backoffice.v1.users import router
from app.core.config import settings
from app.infrastructure.database.base import Base
from app.infrastructure.database.engine import SQLALCHEMY_DATABASE_URL
from app.infrastructure.database.session import get_db
from app.models import (
    AccountDeletionOutbox, Admin, AuditLog, Interview, InterviewMessage, Notification,
    Resume, Token, User,
)
from app.modules.auth import account_deletion


@pytest.mark.skipif(os.getenv("RUN_GUEST_DB_TESTS") != "1", reason="requires local PostgreSQL")
def test_guest_cleanup(monkeypatch, tmp_path):
    assert settings.ENV == "development" and settings.POSTGRES_HOST in ("localhost", "127.0.0.1")
    monkeypatch.setattr(account_deletion, "BACKEND_ROOT", tmp_path)
    avatar = tmp_path / "uploads" / "guest.png"
    avatar.parent.mkdir()
    avatar.touch()

    async def run():
        schema = "test_guest_" + uuid4().hex
        engine = create_async_engine(SQLALCHEMY_DATABASE_URL, connect_args={
            "server_settings": {"search_path": schema},
        })
        try:
            async with engine.begin() as conn:
                await conn.execute(CreateSchema(schema))
                await conn.run_sync(Base.metadata.create_all)
            try:
                await _scenario(async_sessionmaker(engine, expire_on_commit=False), avatar, monkeypatch)
            finally:
                async with engine.begin() as conn:
                    await conn.execute(DropSchema(schema, cascade=True))
        finally:
            await engine.dispose()

    asyncio.run(run())


async def _scenario(sessions, avatar, monkeypatch):
    now = datetime.now(timezone.utc)
    old = now - timedelta(days=61)
    admin = Admin(email="admin@example.test", password="test", role="superadmin")
    guest = User(is_guest=True, last_active_at=old, avatar="/uploads/guest.png")
    member = User(is_guest=False, last_active_at=old)
    recent = User(is_guest=True, last_active_at=now - timedelta(days=59))
    unknown = User(is_guest=True, last_active_at=null())
    async with sessions.begin() as db:
        db.add_all([admin, guest, member, recent, unknown, User(is_guest=True, last_active_at=old)])
        await db.flush()
        resume = Resume(user_id=guest.id)
        db.add_all([resume, Token(user_id=guest.id, expires_at=now),
                    Notification(user_id=guest.id, title="test", notification_type="info")])
        await db.flush()
        interview = Interview(user_id=guest.id, resume_id=resume.id)
        db.add_all([interview, Interview(user_id=member.id, resume_id=resume.id)])
        await db.flush()
        db.add(InterviewMessage(interview_id=interview.id, role="candidate", content="hello"))

    async def dependency():
        async with sessions() as db:
            yield db

    app = FastAPI()
    app.include_router(router, prefix="/users")
    app.dependency_overrides[get_db] = dependency
    app.dependency_overrides[get_current_admin] = lambda: admin
    url = "/users/guests/cleanup?days=60"
    async with httpx.AsyncClient(transport=httpx.ASGITransport(app=app), base_url="http://test") as client:
        admin.role = "admin"
        assert (await client.delete(url)).status_code == 403
        admin.role = "superadmin"
        for days in (6, 366):
            assert (await client.delete(f"/users/guests/cleanup?days={days}")).status_code == 422

        def fail_commit(*args):
            raise RuntimeError("commit failed")

        with monkeypatch.context() as patch:
            patch.setattr(sessions.class_.sync_session_class, "commit", fail_commit)
            with pytest.raises(RuntimeError, match="commit failed"):
                await client.delete(url)
        assert avatar.exists()
        async with sessions() as db:
            assert await db.get(Resume, resume.id) is not None
            assert await db.get(User, guest.id) is not None

        assert (await client.delete(url)).json()["data"]["deleted"] == 2
        assert not avatar.exists()
        assert (await client.delete(url)).json()["data"]["deleted"] == 0

    async with sessions() as db:
        assert set(await db.scalars(select(User.id))) == {member.id, recent.id, unknown.id}
        remaining = (await db.scalars(select(Interview))).one()
        assert remaining.user_id == member.id and remaining.resume_id is None
        for model in (Token, Notification, Resume, InterviewMessage, AccountDeletionOutbox):
            assert await db.scalar(select(func.count()).select_from(model)) == 0
        audit = (await db.scalars(select(AuditLog))).one()
        assert audit.admin_id == admin.id and audit.action == "cleanup"
        assert "2 个超过 60 天" in audit.detail
