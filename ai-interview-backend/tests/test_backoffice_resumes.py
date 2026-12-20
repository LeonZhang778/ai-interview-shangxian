import asyncio
from datetime import datetime, timezone
import json
from types import SimpleNamespace

from app.api.backoffice.v1.resumes import _decode_json, get_resume_admin, list_resumes_admin, router
from app.schemas.backoffice.ai_provider import AIProviderResponse
from app.schemas.response import ApiResponse


def test_backoffice_resume_list_and_detail_routes_exist():
    paths = {(route.path, method) for route in router.routes for method in getattr(route, "methods", set())}
    assert ("", "GET") in paths
    assert ("/{resume_id}", "GET") in paths


def test_decode_json_preserves_plain_text_and_decodes_json():
    assert _decode_json('{"skills": ["Python"]}') == {"skills": ["Python"]}
    assert _decode_json("plain text") == "plain text"
    assert _decode_json(None) is None


def test_ai_provider_response_masks_api_key():
    now = datetime.now(timezone.utc)
    provider = SimpleNamespace(
        id=1, name="Test Provider", provider_type="text", base_url="https://example.test/v1",
        api_key="sensitive-secret", extra_headers=None, extra_options=None, selected_model="model-1",
        priority=1, models=[], is_active=False, last_test_status=None, last_test_message=None,
        created_at=now, updated_at=now,
    )
    response = AIProviderResponse.model_validate(provider)
    assert response.api_key == "********"


class _Result:
    def __init__(self, rows):
        self._rows = rows

    def first(self):
        return self._rows[0] if self._rows else None

    def all(self):
        return self._rows


class _AuditDb:
    def add(self, row):
        self.pending = row

    async def commit(self):
        self.audit = self.pending


class _ResumeListDb(_AuditDb):
    def __init__(self, resume, user):
        self.resume = resume
        self.user = user
        self.query_index = 0

    async def scalar(self, query):
        return 1

    async def execute(self, query):
        self.query_index += 1
        if self.query_index == 1:
            return _Result([(self.resume, self.user.id, self.user.email, self.user.first_name, self.user.last_name)])
        if self.query_index == 2:
            return _Result([(self.resume.id, 2)])
        return _Result([("completed", 1)])


def test_backoffice_resume_list_serializes_summary_and_interview_count():
    now = datetime.now(timezone.utc)
    resume = SimpleNamespace(
        id=7, user_id=3, file_name="resume.pdf", target_position="Python 工程师",
        status="completed", created_at=now, updated_at=now,
    )
    user = SimpleNamespace(id=3, email="candidate@example.test", first_name="Li", last_name="Ming")
    db = _ResumeListDb(resume, user)

    response = asyncio.run(
        list_resumes_admin(
            page=1, per_page=20, keyword=None, status=None, db=db, current_admin=SimpleNamespace(id=1)
        )
    )
    data = json.loads(response.body)["data"]
    assert (db.audit.action, db.audit.target_type) == ('list', 'resume')
    assert data["items"][0]["user_email"] == "candidate@example.test"
    assert data["items"][0]["interview_count"] == 2
    assert data["summary"]["completed"] == 1


def test_api_response_does_not_serialize_provider_secret():
    now = datetime.now(timezone.utc)
    provider = SimpleNamespace(
        id=1, name="Test Provider", provider_type="text", base_url="https://example.test/v1",
        api_key="sensitive-secret", extra_headers=None, extra_options=None, selected_model="model-1",
        priority=1, models=[], is_active=False, last_test_status=None, last_test_message=None,
        created_at=now, updated_at=now,
    )
    encoded = ApiResponse.success(data=AIProviderResponse.model_validate(provider))
    assert b"sensitive-secret" not in encoded.body
    assert b"********" in encoded.body


def test_backoffice_resume_detail_decodes_profile():
    now = datetime.now(timezone.utc)
    resume = SimpleNamespace(
        id=7, user_id=3, file_name="resume.pdf", target_position="Engineer",
        status="completed", created_at=now, updated_at=now,
        parsed_content='{"skills": ["Python"]}', analysis="Feedback",
    )
    user = SimpleNamespace(id=3, email="candidate@example.test", first_name="Li", last_name="Ming")
    db = _ResumeListDb(resume, user)
    response = asyncio.run(get_resume_admin(7, db=db, current_admin=SimpleNamespace(id=1)))
    assert (db.audit.action, db.audit.target_id, db.audit.detail) == ('view', 7, None)
    data = json.loads(response.body)["data"]
    assert data["user_name"] == "Li Ming"
    assert data["parsed_content"] == {"skills": ["Python"]}
    assert data["analysis"] == "Feedback"


def test_backoffice_original_is_private_and_bound_to_resume_id(tmp_path, monkeypatch):
    from fastapi import FastAPI
    from fastapi.testclient import TestClient
    from sqlalchemy import create_engine

    from app.api.backoffice.deps import get_current_admin
    from app.infrastructure.database.session import get_db
    from app.modules.resume import service

    uploads = tmp_path / 'uploads' / 'resumes'
    monkeypatch.setattr(service, 'BACKEND_ROOT', tmp_path)
    monkeypatch.setattr(service, 'UPLOAD_DIR', str(uploads))
    (uploads / '3').mkdir(parents=True)
    (uploads / '4').mkdir()
    (uploads / '3' / 'a.pdf').write_bytes(b'%PDF-first')
    (uploads / '3' / 'b.pdf').write_bytes(b'%PDF-second')
    (uploads / '4' / 'a.pdf').write_bytes(b'%PDF-other')
    (uploads / '3' / 'empty.pdf').touch()
    (uploads / '3' / 'blank.html').write_bytes(b'html')
    (tmp_path / 'outside.pdf').write_bytes(b'private')
    rows = [
        (1, 'uploads/resumes/3/a.pdf', 'failed'),
        (2, r'C:\old\uploads\resumes\3\b.pdf', 'parsing'),
        (3, 'uploads/resumes/4/a.pdf', 'completed'),
        (4, 'uploads/resumes/3/../../../outside.pdf', 'completed'),
        (5, 'uploads/resumes/3/missing.pdf', 'completed'),
        (6, None, 'completed'),
        (7, 'uploads/resumes/3/empty.pdf', 'completed'),
        (8, 'uploads/resumes/3/blank.html', 'completed'),
    ]
    engine = create_engine('sqlite:///' + (tmp_path / 'test.db').as_posix())
    with engine.begin() as conn:
        conn.exec_driver_sql('CREATE TABLE resumes (id INTEGER PRIMARY KEY, user_id INTEGER, file_name TEXT, file_url TEXT, status TEXT)')
        conn.exec_driver_sql("INSERT INTO resumes VALUES (?, 3, '中文简历.pdf', ?, ?)", rows)

    audits = []

    class Db(_AuditDb):
        async def commit(self):
            await super().commit()
            audits.append((self.audit.action, self.audit.target_id))

        async def execute(self, query):
            with engine.connect() as conn:
                return _Result(conn.execute(query).all())

    app = FastAPI()
    app.include_router(router, prefix='/resumes')
    app.dependency_overrides[get_db] = Db
    with TestClient(app) as client:
        assert client.get('/resumes/1/original').status_code == 401
        app.dependency_overrides[get_current_admin] = lambda: SimpleNamespace(id=2, role='admin')
        assert client.get('/resumes/1/original').status_code == 403
        app.dependency_overrides[get_current_admin] = lambda: SimpleNamespace(id=1, role='superadmin')
        for resume_id, expected in [(1, b'%PDF-first'), (2, b'%PDF-second')]:
            response = client.get(f'/resumes/{resume_id}/original')
            assert response.status_code == 200
            assert response.content == expected
            assert response.headers['content-type'] == 'application/pdf'
            assert response.headers['cache-control'] == 'private, no-store'
            assert response.headers['x-content-type-options'] == 'nosniff'
            assert 'attachment' in response.headers['content-disposition']
            assert 'uploads' not in response.headers['content-disposition']
        for resume_id in [3, 4, 5, 6, 999]:
            assert client.get(f'/resumes/{resume_id}/original').status_code == 404
        for resume_id in [7, 8]:
            assert client.get(f'/resumes/{resume_id}/original').status_code == 400
    assert audits == [('download', 1), ('download', 2)]
    engine.dispose()
