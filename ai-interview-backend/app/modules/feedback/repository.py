from datetime import datetime

from sqlalchemy import func, select
from sqlalchemy.ext.asyncio import AsyncSession

from app.models.feedback import Feedback


class FeedbackRepository:
    async def create(self, db: AsyncSession, item: Feedback) -> Feedback:
        db.add(item)
        await db.flush()
        await db.refresh(item)
        return item

    async def list_for_user(self, db: AsyncSession, *, user_id: int, page: int, per_page: int):
        query = select(Feedback).where(Feedback.user_id == user_id)
        total = int(await db.scalar(select(func.count()).select_from(query.subquery())) or 0)
        result = await db.execute(query.order_by(Feedback.created_at.desc()).offset((page - 1) * per_page).limit(per_page))
        return list(result.scalars().all()), total

    async def list_admin(self, db: AsyncSession, *, page: int, per_page: int, status: str | None, feedback_type: str | None):
        query = select(Feedback)
        count_query = select(func.count()).select_from(Feedback)
        if status:
            query = query.where(Feedback.status == status)
            count_query = count_query.where(Feedback.status == status)
        if feedback_type:
            query = query.where(Feedback.feedback_type == feedback_type)
            count_query = count_query.where(Feedback.feedback_type == feedback_type)
        total = int(await db.scalar(count_query) or 0)
        result = await db.execute(query.order_by(Feedback.created_at.desc()).offset((page - 1) * per_page).limit(per_page))
        return list(result.scalars().all()), total

    async def get_stats(self, db: AsyncSession) -> dict[str, int]:
        result = await db.execute(select(Feedback.status, func.count()).group_by(Feedback.status))
        return {str(row[0]): int(row[1]) for row in result.all()}

    async def get_by_id(self, db: AsyncSession, feedback_id: int) -> Feedback | None:
        return await db.get(Feedback, feedback_id)

    async def save(self, db: AsyncSession, item: Feedback) -> Feedback:
        await db.flush()
        return item


feedback_repository = FeedbackRepository()
