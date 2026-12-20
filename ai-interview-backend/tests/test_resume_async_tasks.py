import asyncio
from pathlib import Path
from types import SimpleNamespace

import pytest
from docx import Document

from app.exceptions.http_exceptions import ValidationError
from app.models.resume import Resume
from app.modules.resume import service as resume_module
from app.modules.resume.service import ResumeService


class FakeDb:
    def __init__(self, resume=None):
        self.resume = resume
        self.added = None
        self.commits = 0

    def add(self, obj):
        self.added = obj
        obj.id = 42
        self.resume = obj

    async def flush(self):
        return None

    async def commit(self):
        self.commits += 1

    async def refresh(self, obj):
        return None

    async def execute(self, query):
        return SimpleNamespace(scalar_one_or_none=lambda: self.resume)


def test_upload_and_parse_creates_resume_and_enqueues_task(tmp_path, monkeypatch):
    calls = []

    upload_dir = tmp_path / "uploads" / "resumes"
    monkeypatch.setattr(resume_module, "BACKEND_ROOT", tmp_path)
    monkeypatch.setattr(resume_module, "UPLOAD_DIR", str(upload_dir))

    from app.modules.resume import tasks as resume_tasks
    monkeypatch.setattr(resume_tasks.parse_resume_task, "delay", lambda *args: calls.append(args))

    db = FakeDb()
    result = asyncio.run(ResumeService.upload_and_parse(
        db=db,
        user_id=7,
        file_content=b"%PDF-1.4",
        file_name="resume.pdf",
        target_position="后端开发",
    ))

    assert result["resume_id"] == 42
    assert result["status"] == "parsing"
    assert calls == [(42, 7)]
    assert db.resume.file_name == "resume.pdf"
    assert db.resume.file_url.endswith(".pdf")


def test_upload_rejects_mismatched_content_before_saving(tmp_path, monkeypatch):
    upload_dir = tmp_path / "uploads" / "resumes"
    monkeypatch.setattr(resume_module, "BACKEND_ROOT", tmp_path)
    monkeypatch.setattr(resume_module, "UPLOAD_DIR", str(upload_dir))
    db = FakeDb()

    with pytest.raises(ValidationError, match="PDF 格式"):
        asyncio.run(
            ResumeService.upload_and_parse(
                db=db,
                user_id=7,
                file_content=b"not a PDF",
                file_name="resume.pdf",
                target_position="后端开发",
            )
        )

    assert db.commits == 0
    assert not (tmp_path / "uploads").exists()


def test_extract_docx_text_reads_paragraphs(tmp_path):
    path = tmp_path / "resume.docx"
    document = Document()
    document.add_paragraph("项目经验")
    document.add_paragraph("FastAPI 后端开发")
    document.save(path)

    text = ResumeService._extract_resume_text(str(path))

    assert "项目经验" in text
    assert "FastAPI 后端开发" in text


def test_parse_markdown_keeps_markdown_source_type(tmp_path):
    path = tmp_path / "resume.md"
    path.write_text("# Resume\n\nPython backend engineer", encoding="utf-8")

    parsed = resume_module.parse_document(str(path), path.name)

    assert parsed.source_type == "md"
    assert "Python backend engineer" in parsed.text


def test_parse_resume_record_marks_completed(monkeypatch, tmp_path):
    upload_dir = tmp_path / "uploads" / "resumes"
    monkeypatch.setattr(resume_module, "BACKEND_ROOT", tmp_path)
    monkeypatch.setattr(resume_module, "UPLOAD_DIR", str(upload_dir))
    path = upload_dir / "7" / "resume.docx"
    path.parent.mkdir(parents=True)
    document = Document()
    document.add_paragraph("Python 后端开发")
    document.save(path)

    async def fake_parse_resume(text):
        assert "Python" in text
        return {"name": "张三"}

    async def fake_analyze_resume(parsed, target_position):
        assert parsed["name"] == "张三"
        assert target_position == "后端开发"
        return {"score": 8}

    monkeypatch.setattr(resume_module.AIService, "parse_resume", fake_parse_resume)
    monkeypatch.setattr(resume_module.AIService, "analyze_resume", fake_analyze_resume)

    resume = Resume(
        id=42,
        user_id=7,
        file_url="uploads/resumes/7/resume.docx",
        file_name="resume.docx",
        target_position="后端开发",
        status="parsing",
    )
    db = FakeDb(resume)

    asyncio.run(ResumeService.parse_resume_record(db, 42, 7))

    assert resume.status == "completed"
    assert '"name": "张三"' in resume.parsed_content
    assert '"score": 8' in resume.analysis


def test_windows_resume_path_resolves_to_shared_upload_mount(tmp_path, monkeypatch):
    upload_dir = tmp_path / "uploads" / "resumes"
    monkeypatch.setattr(resume_module, "BACKEND_ROOT", tmp_path)
    monkeypatch.setattr(resume_module, "UPLOAD_DIR", str(upload_dir))
    expected = upload_dir / "3" / "resume.pdf"
    expected.parent.mkdir(parents=True)
    expected.write_bytes(b"%PDF-1.4")

    resolved = resume_module._resolve_resume_file_path(
        r"D:\ai-interview\ai-interview-backend\uploads\resumes\3\resume.pdf"
    )

    assert Path(resolved) == expected.resolve()


def test_resume_path_resolver_rejects_paths_outside_upload_mount(tmp_path, monkeypatch):
    upload_dir = tmp_path / "uploads" / "resumes"
    monkeypatch.setattr(resume_module, "BACKEND_ROOT", tmp_path)
    monkeypatch.setattr(resume_module, "UPLOAD_DIR", str(upload_dir))

    with pytest.raises(ValidationError, match="路径无效"):
        resume_module._resolve_resume_file_path("uploads/resumes/../../secrets.txt")


def test_retry_parse_resume_checks_ownership_status_and_queues_task(tmp_path, monkeypatch):
    from app.modules.resume import tasks as resume_tasks

    upload_dir = tmp_path / "uploads" / "resumes"
    monkeypatch.setattr(resume_module, "BACKEND_ROOT", tmp_path)
    monkeypatch.setattr(resume_module, "UPLOAD_DIR", str(upload_dir))
    source = upload_dir / "7" / "resume.pdf"
    source.parent.mkdir(parents=True)
    source.write_bytes(b"%PDF-1.4")
    resume = Resume(
        id=42,
        user_id=7,
        file_url=r"D:\old-checkout\uploads\resumes\7\resume.pdf",
        file_name="resume.pdf",
        target_position="后端开发",
        status="failed",
    )
    db = FakeDb(resume)
    calls = []
    monkeypatch.setattr(resume_tasks.parse_resume_task, "delay", lambda *args: calls.append(args))

    result = asyncio.run(ResumeService.retry_parse_resume(db, 42, 7))

    assert result == {"resume_id": 42, "status": "parsing", "message": "已重新提交简历解析"}
    assert resume.status == "parsing"
    assert db.commits == 1
    assert calls == [(42, 7)]


def test_retry_parse_resume_does_not_queue_another_users_resume(tmp_path, monkeypatch):
    upload_dir = tmp_path / "uploads" / "resumes"
    monkeypatch.setattr(resume_module, "BACKEND_ROOT", tmp_path)
    monkeypatch.setattr(resume_module, "UPLOAD_DIR", str(upload_dir))
    resume = Resume(id=42, user_id=8, file_url="uploads/resumes/8/missing.pdf", status="failed")
    db = FakeDb(resume)

    with pytest.raises(Exception, match="不存在"):
        asyncio.run(ResumeService.retry_parse_resume(db, 42, 7))

    assert db.commits == 0
