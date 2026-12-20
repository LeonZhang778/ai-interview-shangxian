"""Reliable cleanup tasks for files left behind by account deletion."""

import logging
from pathlib import Path

from app.core.config import settings
from app.modules.resume.service import BACKEND_ROOT
from app.workers.celery_app import celery_app

logger = logging.getLogger(__name__)


def _allowed_roots() -> list[Path]:
    roots = [(BACKEND_ROOT / "uploads").resolve()]
    media_root = Path(settings.MEDIA_UPLOAD_DIR)
    if not media_root.is_absolute():
        media_root = BACKEND_ROOT / media_root
    resolved = media_root.resolve()
    if resolved not in roots:
        roots.append(resolved)
    return roots


def _safe_cleanup_path(path: str | Path) -> Path:
    candidate = Path(path).resolve()
    if not any(candidate == root or root in candidate.parents for root in _allowed_roots()):
        raise ValueError(f"拒绝删除 uploads 目录之外的文件: {candidate}")
    return candidate


@celery_app.task(
    name="app.modules.auth.deletion_tasks.retry_remove_file_task",
    bind=True,
    max_retries=5,
)
def retry_remove_file_task(self, path: str) -> dict:
    """Retry deleting one validated local upload file with exponential backoff."""
    target = _safe_cleanup_path(path)
    try:
        target.unlink(missing_ok=True)
        return {"status": "deleted", "path": str(target)}
    except OSError as exc:
        if self.request.retries < self.max_retries:
            countdown = min(60 * (2 ** self.request.retries), 3600)
            raise self.retry(countdown=countdown, exc=exc)
        logger.error("file cleanup failed after retries: %s", target, exc_info=True)
        raise


def dispatch_file_cleanup_retry(path: Path) -> None:
    """Queue a failed cleanup without affecting an already committed deletion."""
    try:
        retry_remove_file_task.delay(str(path))
    except Exception:
        logger.error("could not queue file cleanup retry: %s", path, exc_info=True)
