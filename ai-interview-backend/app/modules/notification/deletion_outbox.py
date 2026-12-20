"""Send confirmations without holding a DB connection during SMTP."""
import asyncio
import logging
from datetime import timedelta
from uuid import UUID

from sqlalchemy import delete, func, select, update

from app.infrastructure.database.session import async_session
from app.models.account_deletion_outbox import AccountDeletionOutbox as Outbox
from app.modules.notification.email_templates import client_email_service

logger = logging.getLogger(__name__)
LEASE = timedelta(minutes=5)
SCAN_LIMIT = 20
SEND_CONCURRENCY = 4


def retry_delay(attempt: int) -> timedelta:
    # Preserve the original retry delays, then back off to once an hour.
    seconds = 60 * attempt if attempt <= 3 else 180 * 2 ** min(attempt - 3, 5)
    return timedelta(seconds=min(seconds, 3600))


def _due():
    return (Outbox.next_attempt_at <= func.now()) & (Outbox.expires_at > func.now())


async def deliver(event_id: UUID) -> str:
    # PostgreSQL rechecks the predicate after a concurrent UPDATE commits. The
    # incremented attempt also fences a slow worker whose lease was reclaimed.
    async with async_session() as db, db.begin():
        claimed = (await db.execute(
            update(Outbox).where(Outbox.id == event_id, _due())
            .values(attempts=Outbox.attempts + 1, next_attempt_at=func.now() + LEASE)
            .returning(Outbox.email, Outbox.attempts)
        )).one_or_none()
    if claimed is None:
        return "skipped"

    email, attempt = claimed
    owned = (Outbox.id == event_id) & (Outbox.attempts == attempt)
    try:
        await client_email_service.send_account_deleted(email)
    except Exception as exc:
        # SMTP errors may contain the recipient. Do not log the exception text.
        logger.warning("deletion mail deferred id=%s attempt=%d error=%s",
                       event_id, attempt, type(exc).__name__)
        action = update(Outbox).where(owned).values(next_attempt_at=func.now() + retry_delay(attempt))
        status = "deferred"
    else:
        action = delete(Outbox).where(owned)
        status = "sent"

    async with async_session() as db, db.begin():
        result = await db.execute(action)
        if not result.rowcount:
            logger.warning("deletion mail lease no longer owned id=%s attempt=%d", event_id, attempt)
            return "stale"
    return status


async def sweep() -> dict:
    # Clean expired addresses even when every remaining record is in backoff.
    async with async_session() as db, db.begin():
        expired = (await db.execute(delete(Outbox).where(Outbox.expires_at <= func.now()))).rowcount
        ids = (await db.scalars(
            select(Outbox.id).where(_due()).order_by(Outbox.next_attempt_at).limit(SCAN_LIMIT)
        )).all()
    if expired:
        logger.error("expired unsent deletion emails count=%d", expired)

    # Process directly: recovery does not require a second publish to Redis.
    results = []
    for start in range(0, len(ids), SEND_CONCURRENCY):
        batch = ids[start:start + SEND_CONCURRENCY]
        results.extend(await asyncio.gather(*(deliver(event_id) for event_id in batch), return_exceptions=True))
    for result in results:
        if isinstance(result, BaseException):
            raise result  # report DB failures after the other sends have finished
    return {"sent": results.count("sent"), "deferred": results.count("deferred"), "expired": expired}
