from pathlib import Path

from fastapi.responses import FileResponse
from fastapi import APIRouter, Depends, Query
from sqlalchemy import func, or_, select
from sqlalchemy.ext.asyncio import AsyncSession
from typing import Optional
import json

from app.api.backoffice.deps import require_superadmin
from app.shared.audit import log_audit
from app.infrastructure.database.session import get_db
from app.models.admin import Admin
from app.models.interview import Interview
from app.models.resume import Resume
from app.models.user import User
from app.schemas.response import ApiResponse
from app.modules.resume import service as resume_service
from app.shared.exceptions.http import NotFoundError, ValidationError
from app.shared.utils.file_names import sanitize_display_filename

router = APIRouter()


def _decode_json(value):
    if not isinstance(value, str):
        return value
    try:
        return json.loads(value)
    except (TypeError, ValueError):
        return value


def _name(first_name: Optional[str], last_name: Optional[str]) -> str:
    return " ".join(part for part in (first_name, last_name) if part).strip()


@router.get("")
async def list_resumes_admin(
    page: int = Query(1, ge=1),
    per_page: int = Query(20, ge=1, le=100),
    keyword: Optional[str] = Query(None, max_length=200),
    status: Optional[str] = Query(None, pattern="^(pending|parsing|completed|failed)$"),
    db: AsyncSession = Depends(get_db),
    current_admin: Admin = Depends(require_superadmin),
):
    """Search and paginate uploaded resumes for the backoffice."""
    filters = []
    if status:
        filters.append(Resume.status == status)
    if keyword and keyword.strip():
        term = f"%{keyword.strip()}%"
        filters.append(or_(
            Resume.file_name.ilike(term),
            Resume.target_position.ilike(term),
            User.email.ilike(term),
            User.first_name.ilike(term),
            User.last_name.ilike(term),
        ))

    total = await db.scalar(
        select(func.count(Resume.id)).select_from(Resume)
        .join(User, User.id == Resume.user_id)
        .where(*filters)
    )
    result = await db.execute(
        select(Resume, User.id, User.email, User.first_name, User.last_name)
        .join(User, User.id == Resume.user_id)
        .where(*filters)
        .order_by(Resume.created_at.desc(), Resume.id.desc())
        .offset((page - 1) * per_page)
        .limit(per_page)
    )
    rows = result.all()
    resume_ids = [row[0].id for row in rows]
    interview_counts = {}
    if resume_ids:
        count_result = await db.execute(
            select(Interview.resume_id, func.count(Interview.id))
            .where(Interview.resume_id.in_(resume_ids))
            .group_by(Interview.resume_id)
        )
        interview_counts = {resume_id: count for resume_id, count in count_result.all()}

    status_result = await db.execute(
        select(Resume.status, func.count(Resume.id)).group_by(Resume.status)
    )
    status_counts = {key: count for key, count in status_result.all()}
    items = []
    for row in rows:
        resume, user_id, user_email, first_name, last_name = row
        items.append({
            "id": resume.id,
            "user_id": user_id,
            "user_email": user_email,
            "user_name": _name(first_name, last_name),
            "file_name": resume.file_name,
            "target_position": resume.target_position,
            "status": resume.status,
            "interview_count": int(interview_counts.get(resume.id, 0)),
            "created_at": resume.created_at,
            "updated_at": resume.updated_at,
        })
    await log_audit(db, current_admin.id, "list", "resume")
    return ApiResponse.success(data={
        "items": items,
        "total": int(total or 0),
        "page": page,
        "per_page": per_page,
        "summary": {
            "total": sum(status_counts.values()),
            "pending": int(status_counts.get("pending", 0)),
            "parsing": int(status_counts.get("parsing", 0)),
            "completed": int(status_counts.get("completed", 0)),
            "failed": int(status_counts.get("failed", 0)),
        },
    })


_ORIGINAL_TYPES = {
    ".pdf": "application/pdf",
    ".docx": "application/vnd.openxmlformats-officedocument.wordprocessingml.document",
    ".txt": "text/plain",
    ".text": "text/plain",
    ".md": "text/plain",
}


@router.get("/{resume_id}/original", response_class=FileResponse)
async def get_resume_original_admin(
    resume_id: int,
    db: AsyncSession = Depends(get_db),
    current_admin: Admin = Depends(require_superadmin),
):
    """Read the stored upload independently of the AI parsing status."""
    result = await db.execute(
        select(Resume.user_id, Resume.file_url, Resume.file_name).where(Resume.id == resume_id)
    )
    row = result.first()
    if not row:
        raise NotFoundError(message="简历不存在")
    user_id, file_url, file_name = row
    missing = "简历原件不存在，请联系用户重新上传"
    try:
        path = Path(resume_service._resolve_resume_file_path(file_url or ""))
        owner_dir = Path(resume_service.UPLOAD_DIR).resolve() / str(user_id)
        if path.parent != owner_dir or not path.is_file():
            raise NotFoundError(message=missing)
        stat = path.stat()
    except (ValidationError, ValueError, OSError, RuntimeError) as exc:
        raise NotFoundError(message=missing) from exc

    extension = path.suffix.lower()
    if extension not in _ORIGINAL_TYPES:
        raise ValidationError(message="暂不支持该简历格式")
    if not stat.st_size:
        raise ValidationError(message="简历原件为空，请联系用户重新上传")
    name = sanitize_display_filename(file_name, f"resume-{resume_id}{extension}")
    if not name.lower().endswith(extension):
        name += extension
    await log_audit(db, current_admin.id, "download", "resume", resume_id)
    return FileResponse(
        path, media_type=_ORIGINAL_TYPES[extension], filename=name, stat_result=stat,
        headers={"Cache-Control": "private, no-store", "X-Content-Type-Options": "nosniff"},
    )


@router.get("/{resume_id}")
async def get_resume_admin(
    resume_id: int,
    db: AsyncSession = Depends(get_db),
    current_admin: Admin = Depends(require_superadmin),
):
    """Load one resume's parsed profile on explicit admin request."""
    result = await db.execute(
        select(Resume, User.id, User.email, User.first_name, User.last_name)
        .join(User, User.id == Resume.user_id)
        .where(Resume.id == resume_id)
    )
    row = result.first()
    if not row:
        raise NotFoundError(message="简历不存在")
    resume, user_id, user_email, first_name, last_name = row
    await log_audit(db, current_admin.id, "view", "resume", resume_id)
    return ApiResponse.success(data={
        "id": resume.id,
        "user_id": user_id,
        "user_email": user_email,
        "user_name": _name(first_name, last_name),
        "file_name": resume.file_name,
        "target_position": resume.target_position,
        "status": resume.status,
        "parsed_content": _decode_json(resume.parsed_content),
        "analysis": _decode_json(resume.analysis),
        "created_at": resume.created_at,
        "updated_at": resume.updated_at,
    })
