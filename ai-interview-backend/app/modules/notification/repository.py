from sqlalchemy import func, select, update
from sqlalchemy.ext.asyncio import AsyncSession

from app.models.notification import Notification


class NotificationRepository:
    """Database operations for user notifications."""

    async def add(self, db: AsyncSession, notification: Notification) -> None:
        db.add(notification)

    async def list_for_user(self, db: AsyncSession, user_id: int, page: int, size: int) -> tuple[list[Notification], int]:
        base_query = select(Notification).where(Notification.user_id == user_id)
        total = int(await db.scalar(select(func.count()).select_from(base_query.subquery())) or 0)
        result = await db.execute(
            base_query.order_by(Notification.created_at.desc())
            .offset((page - 1) * size)
            .limit(size)
        )
        return list(result.scalars().all()), total

    async def count_unread(self, db: AsyncSession, user_id: int) -> int:
        count = await db.scalar(
            select(func.count()).select_from(Notification).where(
                Notification.user_id == user_id,
                Notification.is_read.is_(False),
            )
        )
        return int(count or 0)

    async def get_by_id(self, db: AsyncSession, notification_id: int) -> Notification | None:
        return await db.get(Notification, notification_id)

    async def mark_all_read(self, db: AsyncSession, user_id: int, read_at) -> int:
        result = await db.execute(
            update(Notification)
            .where(Notification.user_id == user_id, Notification.is_read.is_(False))
            .values(is_read=True, read_at=read_at)
        )
        return int(result.rowcount or 0)

    async def delete(self, db: AsyncSession, notification: Notification) -> None:
        await db.delete(notification)


notification_repository = NotificationRepository()