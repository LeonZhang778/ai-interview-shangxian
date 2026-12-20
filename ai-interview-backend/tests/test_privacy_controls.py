"""Privacy regression tests. Opt in to PostgreSQL tests only on local development."""
import asyncio
import os
from datetime import datetime, timedelta, timezone
from ipaddress import ip_address
from unittest.mock import AsyncMock, Mock
from uuid import uuid4

import pytest
from fastapi import FastAPI
from fastapi.testclient import TestClient
from sqlalchemy import func, select, update
from sqlalchemy.ext.asyncio import async_sessionmaker, create_async_engine
from sqlalchemy.schema import CreateSchema, DropSchema

from app.api.backoffice.deps import get_current_admin
from app.api.backoffice.v1 import (admin, ai_provider, audit_log, aws, interviews,
                                   media_tasks, resumes, setting, users, waiting_list)
from app.api.client.deps import get_current_user
from app.api.client.v1 import aws as client_aws
from app.core.config import settings
from app.infrastructure.database.base import Base
from app.infrastructure.database.engine import SQLALCHEMY_DATABASE_URL
from app.infrastructure.database.session import get_db
from app.models import Admin, AuditLog, PageView, Resume, ResumeFileCleanup, User
from app.modules.resume import cleanup, cleanup_tasks, service as resume
from app.modules.tracking import retention, service as tracking
from app.schemas.backoffice.admin import AdminUpdate
from app.shared.exceptions.http import APIException, ValidationError
from app.workers.celery_app import celery_app
from app.workers.registry import TASK_MODULES


def test_periodic_tasks():
    schedule = celery_app.conf.beat_schedule
    for key, task, module in [('sweep-resume-files', cleanup_tasks.sweep_files, cleanup_tasks),
                              ('purge-technical-logs', retention.purge_technical_logs, retention)]:
        assert module.__name__ in TASK_MODULES
        assert schedule[key]['task'] == task.name
        assert schedule[key]['options']['queue'] == 'celery'
    assert schedule['sweep-resume-files']['schedule'] == 60
    cron = schedule['purge-technical-logs']['schedule']
    assert cron.hour == {4} and cron.minute == {0}


def test_client_storage_request_fails_closed():
    app = FastAPI()
    app.include_router(client_aws.router)
    app.dependency_overrides[get_current_user] = lambda: User(id=7)
    with TestClient(app) as client:
        response = client.get('/temporary-credentials')
    assert response.status_code == 503
    assert response.json() == {'detail': 'Storage credential issuance is unavailable'}


def test_retention_rejects_zero_batch_size():
    with pytest.raises(ValueError):
        asyncio.run(retention.purge_views(None, datetime.now(timezone.utc), batch_size=0))


def test_file_retention_is_scoped_and_idempotent(tmp_path):
    cutoff = datetime(2026, 1, 1, tzinfo=timezone.utc)
    expired = {'app_20250101.log', 'sqlalchemy_20250101.log.2025-01-02',
               'redis_failed_logs.txt', 'redis_failed_logs_20250101.txt'}
    keep = {'other.log', 'app_20250301.log', 'app_20250101.log.bak', 'app_20250401.log'}
    for name in expired | keep:
        file = tmp_path / name
        file.write_bytes(b'log')
        offset = {'app_20250301.log': 0, 'app_20250401.log': 1}.get(name, -1)
        os.utime(file, (cutoff.timestamp() + offset,) * 2)
    assert retention.purge_files(tmp_path, cutoff) == len(expired)
    assert retention.purge_files(tmp_path, cutoff) == 0
    assert {p.name for p in tmp_path.iterdir()} == keep


@pytest.mark.parametrize(('raw', 'template'), [
    ('/shared/private-value?utm=a#secret', '/shared/:token'),
    ('/interview/42/report#private', '/interview/:id/report'),
    ('/login?email=private', '/login'), ('/admin/interviews/234', '/admin/interviews/:id'),
    ('/my/experiences/123/edit', '/my/experiences/:id/edit'), ('/secret/123', '/unknown'),
])
def test_route_template(raw, template):
    assert tracking.route_template(raw) == template
    assert tracking.route_template(template) == template


def test_offline_geo(tmp_path, monkeypatch):
    source = tmp_path / 'networks.csv'
    monkeypatch.setattr(tracking, 'GEO_FILE', source)
    address = ip_address('8.8.8.8')
    assert tracking._lookup(address) == (None, None)
    source.write_text('cidr,country,province\n8.8.8.0/24,A,B\n8.0.0.0/8,C,D\n2001:db8::/32,E,F\n', encoding='utf8')
    tracking._networks.cache_clear()
    assert tracking._lookup(address) == ('A', 'B')
    assert tracking._lookup(ip_address('8.2.1.1')) == ('C', 'D')
    assert tracking._lookup(ip_address('2001:db8::1')) == ('E', 'F')
    source.write_text('cidr,country,province\nnot-a-network,X,Y\n', encoding='utf8')
    tracking._networks.cache_clear()
    assert tracking._lookup(address) == (None, None)


def test_resume_owner_and_backoff(tmp_path, monkeypatch):
    monkeypatch.setattr(resume, 'UPLOAD_DIR', str(tmp_path / 'unmounted'))
    db = Mock()
    for name in ('uploads/resumes/9/id.pdf', 'uploads/resumes/8/../8/file.pdf',
                 'uploads/resumes/8/id.exe', 'uploads/resumes/8/sub/id.pdf'):
        with pytest.raises(ValidationError):
            cleanup.stage_cleanup(db, 8, name)
    db.add.assert_not_called()
    job = cleanup.stage_cleanup(db, 8, r'D:\legacy\uploads\resumes\8\id.pdf')
    assert job.filename == 'id.pdf'
    now = datetime.now(timezone.utc)
    for attempts, minutes in ((0, 1), (1, 2), (100, 360)):
        job.attempts = attempts
        assert not asyncio.run(cleanup.process_cleanup(db, job, now))
        assert job.next_attempt_at == now + timedelta(minutes=minutes)
    db.execute.assert_not_called()


def test_symlink_does_not_delete_target(tmp_path, monkeypatch):
    monkeypatch.setattr(resume, 'UPLOAD_DIR', str(tmp_path))
    other = tmp_path / 'other'
    other.mkdir()
    original = other / 'file.pdf'
    original.write_bytes(b'untouched')
    try:
        (tmp_path / '8').symlink_to(other, target_is_directory=True)
    except OSError:
        if os.name != 'nt':
            raise
        # Unprivileged Windows can use a junction to exercise the same boundary.
        import _winapi
        _winapi.CreateJunction(str(other), str(tmp_path / '8'))
    job = cleanup.stage_cleanup(Mock(), 8, 'uploads/resumes/8/file.pdf')
    with pytest.raises(OSError):
        cleanup._unlink(job)
    assert original.read_bytes() == b'untouched'


def test_regular_admin_permissions():
    app = FastAPI()
    modules = (users, resumes, interviews, admin, ai_provider, audit_log, setting, media_tasks, waiting_list, aws)
    for module in modules:
        app.include_router(module.router, prefix='/' + module.__name__.split('.')[-1])
    app.dependency_overrides[get_db] = lambda: None
    app.dependency_overrides[get_current_admin] = lambda: Admin(id=1, role='admin', is_active=True)
    with TestClient(app) as client:
        for path in ('users', 'resumes', 'resumes/1/original', 'interviews/2', 'admin', 'admin/2',
                     'ai_provider', 'audit_log', 'audit_log/export', 'setting', 'media_tasks',
                     'waiting_list', 'aws/temporary-credentials'):
            assert client.get('/' + path).status_code == 403, path
        for body in [{'role': 'superadmin'}, {'is_active': False}, {'password': 'changed'}]:
            assert client.put('/admin/1', json=body).status_code == 403
        assert client.put('/admin/2', json={'first_name': 'other'}).status_code == 403
        assert client.put('/users/1/toggle-active').status_code == 403
        assert client.delete('/interviews/2').status_code == 403


def test_storage_request_fails_closed_and_is_audited():
    app = FastAPI()
    app.include_router(aws.router)
    db = Mock(commit=AsyncMock())
    app.dependency_overrides[get_db] = lambda: db
    app.dependency_overrides[get_current_admin] = lambda: Admin(id=2, role='superadmin', is_active=True)
    with TestClient(app) as client:
        assert client.get('/temporary-credentials').status_code == 503
    record = db.add.call_args.args[0]
    assert (record.admin_id, record.action, record.target_type) == (2, 'request', 'storage_credentials')
    db.commit.assert_awaited_once()


@pytest.fixture
def postgres():
    if os.getenv('RUN_PRIVACY_DB_TESTS') != '1':
        pytest.skip('set RUN_PRIVACY_DB_TESTS=1 for local PostgreSQL')
    assert settings.ENV == 'development' and settings.POSTGRES_HOST in ('localhost', '127.0.0.1')

    async def run(scenario):
        schema = 'test_privacy_' + uuid4().hex
        engine = create_async_engine(SQLALCHEMY_DATABASE_URL, connect_args={'server_settings': {'search_path': schema}})
        try:
            async with engine.begin() as conn:
                await conn.execute(CreateSchema(schema))
                await conn.run_sync(Base.metadata.create_all)
            try:
                await scenario(async_sessionmaker(engine, expire_on_commit=False))
            finally:
                async with engine.begin() as conn:
                    await conn.run_sync(Base.metadata.drop_all)
                    await conn.execute(DropSchema(schema))
        finally:
            await engine.dispose()

    return lambda scenario: asyncio.run(run(scenario))


def test_tracking_storage_and_retention(postgres, tmp_path, monkeypatch):
    source = tmp_path / 'networks.csv'
    source.write_text('cidr,country,province\n8.8.8.0/24,A,B\n', encoding='utf8')
    monkeypatch.setattr(tracking, 'GEO_FILE', source)

    async def scenario(sessions):
        cutoff = datetime.now(timezone.utc) - timedelta(days=90)
        async with sessions() as db:
            for ip in ('8.8.8.8', '::ffff:8.8.8.8', 'not-an-ip'):
                await tracking.tracking_service.save_pageview(db, page_path='/shared/secret?q=data',
                                                             session_id='8.8.8.8', client_ip=ip)
            views = (await db.scalars(select(PageView).order_by(PageView.id))).all()
            a, b, invalid = views
            assert a.ip == b.ip and len(a.ip) == 64 and a.ip != a.session_id
            assert len(a.session_id) == 64 and a.session_id == b.session_id
            assert (a.country, a.province) == ('A', 'B')
            assert invalid.ip is invalid.country is invalid.province is None
            assert all(v.page_path == '/shared/:token' and v.user_agent is None for v in views)
            db.add_all(PageView(page_path='/', created_at=cutoff - timedelta(seconds=i)) for i in range(6))
            await db.commit()
            assert await retention.purge_views(db, cutoff, batch_size=2) == 5
            assert await retention.purge_views(db, cutoff) == 0
            assert await db.scalar(select(func.min(PageView.created_at))) == cutoff
    postgres(scenario)


def test_resume_compensation_and_lost_ack(postgres, tmp_path, monkeypatch):
    monkeypatch.setattr(resume, 'UPLOAD_DIR', str(tmp_path))

    async def scenario(sessions):
        async with sessions() as db:
            user = User()
            db.add(user)
            await db.flush()
            folder = tmp_path / str(user.id)
            folder.mkdir()
            for name in ('normal.pdf', 'busy.pdf', 'lost.pdf'):
                file = folder / name
                file.write_bytes(b'test')
                record = Resume(user_id=user.id, file_url=f'uploads/resumes/{user.id}/{name}')
                db.add(record)
                await db.commit()
                if name == 'normal.pdf':
                    await resume.resume_service.delete_resume(db, record.id, user.id)
                    assert not file.exists() and await db.scalar(select(ResumeFileCleanup)) is None
                else:
                    with monkeypatch.context() as patch:
                        patch.setattr(cleanup, '_unlink', Mock(side_effect=PermissionError('busy')))
                        await resume.resume_service.delete_resume(db, record.id, user.id)
                    assert file.exists()
        async with sessions() as db:
            assert await db.scalar(select(Resume)) is None
            jobs = (await db.scalars(select(ResumeFileCleanup))).all()
            assert len(jobs) == 2 and all(j.attempts == 1 for j in jobs)
            assert await cleanup.sweep(db) == 0
            await db.execute(update(ResumeFileCleanup).values(next_attempt_at=func.now()))
            await db.commit()
            lost = next(j for j in jobs if j.filename == 'lost.pdf')
            assert await cleanup.process_cleanup(db, lost, datetime.now(timezone.utc))
            await db.rollback()  # disk removal succeeded, database acknowledgment did not
            assert not (folder / 'lost.pdf').exists()
        async with sessions() as db:
            assert await cleanup.sweep(db) == 2
            assert not list(folder.iterdir())
            assert await cleanup.sweep(db) == 0
            assert await db.scalar(select(ResumeFileCleanup)) is None
    postgres(scenario)


def test_admin_audit_atomicity_and_last_active_superadmin(postgres, monkeypatch):
    async def scenario(sessions):
        async with sessions() as db:
            actor = Admin(email='one@example.com', password='unused', role='superadmin', is_active=True)
            db.add_all([actor, Admin(email='two@example.com', password='unused', role='superadmin', is_active=False)])
            await db.commit()
            actor_id = actor.id
            await admin.update_admin(actor_id, AdminUpdate(first_name='saved'), db, actor)
            audit = (await db.scalars(select(AuditLog))).one()
            assert (audit.action, audit.target_type, audit.target_id, audit.admin_id, audit.detail) == (
                'update', 'admin', actor_id, actor_id, None)
            with monkeypatch.context() as patch:
                patch.setattr(admin, 'stage_audit', Mock(side_effect=RuntimeError('audit failed')))
                with pytest.raises(RuntimeError, match='audit failed'):
                    await admin.update_admin(actor_id, AdminUpdate(first_name='rollback'), db, actor)
        for values in ({'role': 'admin'}, {'is_active': False}, {'email': None}):
            async with sessions() as db:
                actor = await db.get(Admin, actor_id)
                assert actor.first_name == 'saved' and actor.is_active and actor.role == 'superadmin'
                with pytest.raises(APIException) as rejected:
                    await admin.update_admin(actor_id, AdminUpdate(**values), db, actor)
                assert rejected.value.status_code == 400
                assert await db.scalar(select(func.count()).select_from(AuditLog)) == 1
    postgres(scenario)
