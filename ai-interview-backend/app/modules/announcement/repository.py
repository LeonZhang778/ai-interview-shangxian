from datetime import datetime

from sqlalchemy import func, or_, select
from sqlalchemy.ext.asyncio import AsyncSession

from app.models.announcement import Announcement


class AnnouncementRepository:
    async def list_admin(
        self, db: AsyncSession, *, page: int, per_page: int,
        announcement_type: str | None, is_active: bool | None,
    ) -> tuple[list[Announcement], int]:
        query = select(Announcement)
        count_query = select(func.count()).select_from(Announcement)
        if announcement_type:
            query = query.where(Announcement.announcement_type == announcement_type)
            count_query = count_query.where(Announcement.announcement_type == announcement_type)
        if is_active is not None:
            query = query.where(Announcement.is_active == is_active)
            count_query = count_query.where(Announcement.is_active == is_active)
        total = int(await db.scalar(count_query) or 0)
        result = await db.execute(
            query.order_by(Announcement.is_pinned.desc(), Announcement.created_at.desc())
            .offset((page - 1) * per_page).limit(per_page)
        )
        return list(result.scalars().all()), total

    @staticmethod
    def _public_query(now: datetime):
        return (select(Announcement)
            .where(Announcement.is_active.is_(True))
            .where(or_(Announcement.published_at.is_(None), Announcement.published_at <= now))
            .where(or_(Announcement.expired_at.is_(None), Announcement.expired_at > now)))

    async def list_public(self, db: AsyncSession, *, now: datetime, page: int, size: int):
        query = self._public_query(now)
        total = int(await db.scalar(select(func.count()).select_from(query.subquery())) or 0)
        result = await db.execute(query.order_by(
            Announcement.level.asc(), Announcement.is_pinned.desc(), Announcement.published_at.desc()
        ).offset((page - 1) * size).limit(size))
        return list(result.scalars().all()), total

    async def latest_public(self, db: AsyncSession, now: datetime) -> Announcement | None:
        result = await db.execute(self._public_query(now).order_by(
            Announcement.level.asc(), Announcement.is_pinned.desc(), Announcement.published_at.desc()
        ).limit(1))
        return result.scalar_one_or_none()

    async def get_public(self, db: AsyncSession, announcement_id: int, now: datetime) -> Announcement | None:
        result = await db.execute(self._public_query(now).where(Announcement.id == announcement_id))
        return result.scalar_one_or_none()

    async def get_by_id(self, db: AsyncSession, announcement_id: int) -> Announcement | None:
        return await db.get(Announcement, announcement_id)

    async def create(self, db: AsyncSession, announcement: Announcement) -> Announcement:
        db.add(announcement)
        await db.flush()
        await db.refresh(announcement)
        return announcement

    async def save(self, db: AsyncSession, announcement: Announcement) -> Announcement:
        await db.flush()
        return announcement

    async def delete(self, db: AsyncSession, announcement: Announcement) -> None:
        await db.delete(announcement)
        await db.flush()


announcement_repository = AnnouncementRepository()
