import asyncio
from pathlib import Path
from types import SimpleNamespace

import pytest

from app.api.client.v1.auth import router as auth_router
from app.api.client.v1.experience import router as experience_router
from app.api.client.v1.resume import router as resume_router
from app.models.account_deletion_outbox import AccountDeletionOutbox
from app.models.user import User
from app.modules.notification import email_tasks
from app.modules.auth import account_deletion
from app.modules.auth.service import ClientAuthService
from app.modules.experience.service import ExperienceService
from app.modules.resume import service as resume_service_module
from app.modules.resume.service import ResumeService
from app.shared.exceptions.http import APIException, AuthorizationError, NotFoundError


class _ScalarResult:
    def __init__(self, values=()):
        self.values = list(values)

    def all(self):
        return self.values

    def first(self):
        return self.values[0] if self.values else None


class _Result:
    def __init__(self, scalar_values=(), rows=()):
        self._scalar_values = list(scalar_values)
        self._rows = list(rows)

    def one_or_none(self):
        return self._rows[0] if self._rows else None

    def scalars(self):
        return _ScalarResult(self._scalar_values)

    def all(self):
        return self._rows


class _Db:
    def __init__(self, query_results=(), deleted_user=None):
        self.deleted_user = deleted_user
        self.added = []
        self.rolled_back = False
        self.query_results = list(query_results)
        self.statements = []
        self.deleted = []
        self.committed = False

    async def execute(self, statement):
        self.statements.append(statement)
        if getattr(statement, "is_delete", False) and statement.table.name == User.__tablename__:
            return _Result(rows=[self.deleted_user] if self.deleted_user else [])
        if getattr(statement, "is_select", False) and self.query_results:
            return self.query_results.pop(0)
        return _Result()

    async def get(self, model, identity):
        return self.record

    async def delete(self, record):
        self.deleted.append(record)

    def add(self, record):
        assert not self.committed
        self.added.append(record)

    async def rollback(self):
        self.rolled_back = True

    async def commit(self):
        self.committed = True


class _ResumeRepository:
    def __init__(self, record):
        self.record = record

    async def get_by_id_for_user(self, db, resume_id, user_id):
        if self.record and self.record.id == resume_id and self.record.user_id == user_id:
            return self.record
        return None


def test_deletion_routes_are_registered():
    route_methods = {
        (route.path, method)
        for router in (auth_router, resume_router, experience_router)
        for route in router.routes
        for method in getattr(route, "methods", set())
    }
    assert ("/me", "DELETE") in route_methods
    assert ("/{resume_id}", "DELETE") in route_methods
    assert ("/my/submissions/{experience_id}", "DELETE") in route_methods


def test_delete_resume_requires_ownership_and_removes_source_file(tmp_path, monkeypatch):
    uploads = tmp_path / "uploads" / "resumes"
    owner_dir = uploads / "7"
    owner_dir.mkdir(parents=True)
    source = owner_dir / "resume.pdf"
    source.write_bytes(b"resume")
    monkeypatch.setattr(resume_service_module, "BACKEND_ROOT", tmp_path)
    monkeypatch.setattr(resume_service_module, "UPLOAD_DIR", str(uploads))
    resume = SimpleNamespace(id=12, user_id=7, file_url="uploads/resumes/7/resume.pdf")
    monkeypatch.setattr(resume_service_module, "resume_repository", _ResumeRepository(resume))
    db = _Db()

    result = asyncio.run(ResumeService.delete_resume(db, 12, 7))

    assert result["resume_id"] == 12
    assert db.committed
    assert len(db.deleted) == 1 and db.deleted[0] is resume
    assert not source.exists()

    with pytest.raises(NotFoundError):
        asyncio.run(ResumeService.delete_resume(_Db(), 12, 99))


def test_delete_experience_requires_ownership_and_unlinks_interviews():
    experience = SimpleNamespace(id=21, author_id=4)
    db = _Db()
    db.record = experience

    with pytest.raises(AuthorizationError):
        asyncio.run(ExperienceService.delete_my_experience(db, 5, 21))
    assert not db.statements
    assert not db.deleted
    assert not db.committed

    result = asyncio.run(ExperienceService.delete_my_experience(db, 4, 21))
    assert result["id"] == 21
    assert db.committed
    assert db.deleted == [experience]
    assert len(db.statements) == 5


def test_account_deletion_removes_rows_and_uploaded_resume_after_commit(tmp_path, monkeypatch):
    uploads = tmp_path / "uploads" / "resumes"
    owner_dir = uploads / "9"
    owner_dir.mkdir(parents=True)
    source = owner_dir / "cv.pdf"
    source.write_bytes(b"private resume")
    monkeypatch.setattr(resume_service_module, "BACKEND_ROOT", tmp_path)
    monkeypatch.setattr(resume_service_module, "UPLOAD_DIR", str(uploads))
    monkeypatch.setattr(account_deletion, "BACKEND_ROOT", tmp_path)

    resume = SimpleNamespace(id=31, user_id=9, file_url="uploads/resumes/9/cv.pdf")
    db = _Db(query_results=[_Result(scalar_values=[resume])], deleted_user=(None, True))
    user = SimpleNamespace(id=9, avatar="/uploads/avatars/9-avatar.png")

    result = asyncio.run(account_deletion.delete_user_account(db, user))

    assert result["message"]
    assert db.committed
    assert not source.exists()
    assert any(getattr(statement, "is_delete", False) for statement in db.statements)


def test_account_deletion_restricts_avatar_file_cleanup_to_uploads(tmp_path, monkeypatch):
    monkeypatch.setattr(account_deletion, "BACKEND_ROOT", tmp_path)
    (tmp_path / "uploads").mkdir()
    valid = tmp_path / "uploads" / "avatars" / "avatar.png"
    valid.parent.mkdir()
    valid.touch()

    assert account_deletion._safe_upload_path("/uploads/avatars/avatar.png") == valid
    assert account_deletion._safe_upload_path("/uploads/../../outside.txt") is None
    assert account_deletion._safe_upload_path("https://example.test/avatar.png") is None


def test_delete_account_requires_registered_user_password(monkeypatch):
    user = SimpleNamespace(is_guest=False, verify_password=lambda password: False)
    with pytest.raises(APIException):
        asyncio.run(ClientAuthService.delete_account(_Db(), user, "wrong-password"))


def test_failed_file_cleanup_is_queued_for_retry(tmp_path, monkeypatch):
    target = tmp_path / "uploads" / "resumes" / "retry.pdf"
    target.parent.mkdir(parents=True)
    target.write_bytes(b"resume")
    queued = []

    monkeypatch.setattr(account_deletion, "dispatch_file_cleanup_retry", lambda path: queued.append(path))
    monkeypatch.setattr(Path, "unlink", lambda self, missing_ok=False: (_ for _ in ()).throw(OSError("locked")))

    account_deletion._remove_file(target)

    assert queued == [target]


def test_file_cleanup_retry_rejects_path_outside_uploads(tmp_path, monkeypatch):
    from app.modules.auth import deletion_tasks

    monkeypatch.setattr(deletion_tasks, "BACKEND_ROOT", tmp_path)
    outside = tmp_path / "outside.txt"
    outside.write_text("do not delete", encoding="utf-8")

    with pytest.raises(ValueError):
        deletion_tasks._safe_cleanup_path(outside)


def test_file_cleanup_task_retries_when_delete_is_temporarily_locked(tmp_path, monkeypatch):
    from celery.exceptions import Retry
    from app.modules.auth import deletion_tasks

    monkeypatch.setattr(deletion_tasks, "BACKEND_ROOT", tmp_path)
    target = tmp_path / "uploads" / "resume.pdf"
    target.parent.mkdir(parents=True)
    target.write_bytes(b"resume")
    monkeypatch.setattr(Path, "unlink", lambda self, missing_ok=False: (_ for _ in ()).throw(OSError("locked")))
    retried = []

    def fake_retry(*, countdown, exc):
        retried.append((countdown, exc))
        raise RuntimeError("retry scheduled")

    monkeypatch.setattr(deletion_tasks.retry_remove_file_task, "retry", fake_retry)

    with pytest.raises(RuntimeError, match="retry scheduled"):
        deletion_tasks.retry_remove_file_task.run(str(target))
    assert retried and retried[0][0] == 60


def _account(is_guest=False):
    return SimpleNamespace(id=91, avatar=None, is_guest=is_guest, email="deleted@example.test",
                           first_name="测试用户", verify_password=lambda password: True)


def test_registered_account_deletion_queues_confirmation_email(monkeypatch):
    user = _account()
    db = _Db(deleted_user=(user.email, False))
    queued = []

    def publish(*, args, retry):
        queued.append((db.committed, args, retry))

    monkeypatch.setattr(email_tasks.deliver_deletion_email_task, "apply_async", publish)
    result = asyncio.run(ClientAuthService.delete_account(db, user, "valid-password"))

    assert result["message"]
    event, = db.added
    assert isinstance(event, AccountDeletionOutbox)
    assert event.email == user.email
    assert queued == [(True, (str(event.id),), False)]


def test_guest_account_does_not_queue_confirmation_email(monkeypatch):
    db = _Db(deleted_user=("guest@example.test", True))
    monkeypatch.setattr(account_deletion, "dispatch_deletion_email", lambda *args: pytest.fail("guest mail"))
    asyncio.run(ClientAuthService.delete_account(db, _account(is_guest=True)))
    assert db.committed and not db.added


def test_account_deletion_failure_does_not_queue_confirmation_email(monkeypatch):
    user = _account()
    db = _Db(deleted_user=(user.email, False))

    async def fail_commit():
        assert len(db.added) == 1
        raise RuntimeError("database transaction failed")

    monkeypatch.setattr(db, "commit", fail_commit)
    monkeypatch.setattr(account_deletion, "dispatch_deletion_email", lambda *args: pytest.fail("uncommitted"))
    with pytest.raises(RuntimeError, match="database transaction failed"):
        asyncio.run(ClientAuthService.delete_account(db, user, "valid-password"))
    assert db.rolled_back and not db.committed


def test_concurrent_second_deletion_creates_no_event(monkeypatch):
    db = _Db(deleted_user=None)
    monkeypatch.setattr(account_deletion, "dispatch_deletion_email", lambda *args: pytest.fail("duplicate"))
    with pytest.raises(NotFoundError):
        asyncio.run(ClientAuthService.delete_account(db, _account(), "valid-password"))
    assert db.rolled_back and not db.added


def test_broker_failure_keeps_committed_event_without_exposing_email(monkeypatch, caplog):
    user = _account()
    db = _Db(deleted_user=(user.email, False))

    def unavailable(**kwargs):
        raise ConnectionError(user.email)

    monkeypatch.setattr(email_tasks.deliver_deletion_email_task, "apply_async", unavailable)
    result = asyncio.run(ClientAuthService.delete_account(db, user, "valid-password"))
    assert result["message"] and db.committed and not db.rolled_back
    assert db.added[0].email == user.email
    assert str(db.added[0].id) in caplog.text and user.email not in caplog.text
