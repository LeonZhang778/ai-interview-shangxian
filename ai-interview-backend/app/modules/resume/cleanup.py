"""Only server-owned file names in the original user's directory may be unlinked."""
import logging
from datetime import datetime, timedelta, timezone
from pathlib import Path, PurePosixPath, PureWindowsPath
from uuid import uuid4

from sqlalchemy import delete, select

from app.models.resume_file_cleanup import ResumeFileCleanup
from app.shared.exceptions.http import ValidationError

logger = logging.getLogger(__name__)


def _check_name(owner_id: int, name: str) -> None:
    from app.modules.resume.service import ALLOWED_EXTENSIONS

    if (owner_id <= 0 or len(name) > 255 or any(c in name for c in ('/', '\\', ':', '\0'))
            or Path(name).suffix.lower() not in ALLOWED_EXTENSIONS):
        raise ValidationError(message="简历文件路径无效")


def stage_cleanup(db, owner_id: int, file_url: str) -> ResumeFileCleanup:
    from app.modules.resume.service import UPLOAD_DIR

    path = PurePosixPath(file_url.replace('\\', '/'))
    _check_name(owner_id, path.name)
    expected = PurePosixPath('uploads', 'resumes', str(owner_id), path.name)
    # Legacy Windows paths refer to a different mount on Linux. Never resolve a
    # symlink here: a transient mount error must not lose the deletion intent.
    if PureWindowsPath(file_url).is_absolute():
        valid = tuple(p.lower() for p in path.parts[-4:-1]) == expected.parts[:3]
    else:
        valid = path == expected or path == PurePosixPath(Path(UPLOAD_DIR).as_posix()) / str(owner_id) / path.name
    if not valid or '..' in path.parts:
        raise ValidationError(message="简历文件路径与所属用户不匹配")
    job = ResumeFileCleanup(id=uuid4(), owner_id=owner_id, filename=path.name, attempts=0,
                            next_attempt_at=datetime.now(timezone.utc) + timedelta(minutes=1))
    db.add(job)
    return job


def _unlink(job: ResumeFileCleanup) -> None:
    from app.modules.resume.service import UPLOAD_DIR

    _check_name(job.owner_id, job.filename)
    root = Path(UPLOAD_DIR)
    owner = root / str(job.owner_id)
    path = owner / job.filename
    if (not root.is_dir() or root.is_symlink() or owner.is_symlink() or path.is_symlink()
            or path.resolve() != root.resolve() / str(job.owner_id) / job.filename):
        raise OSError("Unavailable or unsafe resume directory")
    path.unlink(missing_ok=True)


async def process_cleanup(db, job: ResumeFileCleanup, now: datetime) -> bool:
    try:
        _unlink(job)
    except (OSError, RuntimeError, ValidationError):
        job.attempts += 1
        job.next_attempt_at = now + timedelta(minutes=min(360, 2 ** min(job.attempts - 1, 9)))
        logger.warning("Resume cleanup pending: job=%s attempt=%d", job.id, job.attempts)
        return False
    await db.execute(delete(ResumeFileCleanup).where(ResumeFileCleanup.id == job.id))
    return True


async def sweep(db, limit: int = 100) -> int:
    now = datetime.now(timezone.utc)
    jobs = await db.scalars(
        select(ResumeFileCleanup).where(ResumeFileCleanup.next_attempt_at <= now)
        .order_by(ResumeFileCleanup.next_attempt_at, ResumeFileCleanup.id).limit(limit)
        .with_for_update(skip_locked=True)
    )
    removed = 0
    for job in jobs.all():
        removed += await process_cleanup(db, job, now)
    await db.commit()
    return removed
