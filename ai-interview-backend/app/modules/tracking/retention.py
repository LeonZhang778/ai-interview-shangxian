"""Daily UTC retention for access statistics and application-owned log files."""
import logging
import re
from datetime import datetime, timedelta, timezone
from pathlib import Path

from sqlalchemy import delete, select

from app.core.async_runner import run_async
from app.infrastructure.database.session import async_session
from app.models.page_view import PageView
from app.workers.celery_app import celery_app

ROOT = Path(__file__).resolve().parents[3]
LOG_NAME = re.compile(
    r"(?:app|sqlalchemy)_\d{8}\.log(?:\.\d{4}-\d{2}-\d{2})?|redis_failed_logs(?:_\d{8})?\.txt"
)
logger = logging.getLogger(__name__)


def purge_files(folder: Path, cutoff: datetime) -> int:
    if folder.is_symlink() or not folder.is_dir():
        return 0
    removed = failed = 0
    for entry in folder.iterdir():
        if not LOG_NAME.fullmatch(entry.name) or entry.is_symlink():
            continue
        try:
            # A long-running process can still be writing to a file named for its start date.
            if entry.is_file() and entry.stat().st_mtime < cutoff.timestamp():
                entry.unlink(missing_ok=True)
                removed += 1
        except OSError:
            failed += 1
    if failed:
        raise OSError(f"{failed} expired log files could not be removed")
    return removed


async def purge_views(db, cutoff: datetime, batch_size: int = 1000) -> int:
    if batch_size <= 0:
        raise ValueError("batch_size must be positive")
    total = 0
    while True:
        ids = (select(PageView.id).where(PageView.created_at < cutoff)
               .order_by(PageView.created_at, PageView.id).limit(batch_size)
               .with_for_update(skip_locked=True))
        result = await db.execute(delete(PageView).where(PageView.id.in_(ids))
                                  .execution_options(synchronize_session=False))
        await db.commit()
        total += result.rowcount
        if result.rowcount < batch_size:
            return total


async def _purge():
    cutoff = datetime.now(timezone.utc) - timedelta(days=90)
    async with async_session() as db:
        views = await purge_views(db, cutoff)
    # Older consumer versions wrote under app/logs, not the shared logs mount.
    files = sum(purge_files(folder, cutoff) for folder in (ROOT / 'logs', ROOT / 'app' / 'logs'))
    logger.info("Retention removed %d page views and %d log files", views, files)
    return {'views': views, 'files': files}


@celery_app.task(name="tracking.purge_technical_logs", autoretry_for=(Exception,),
                 retry_backoff=60, max_retries=3, ignore_result=True)
def purge_technical_logs():
    return run_async(_purge())
