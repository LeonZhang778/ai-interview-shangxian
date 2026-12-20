"""Persistence operations for interview records."""

from sqlalchemy import func, select
from sqlalchemy.ext.asyncio import AsyncSession

from app.models.interview import Interview
from app.models.interview_message import InterviewMessage
from app.models.user import User


class InterviewRepository:
    """Interview queries that can be shared by HTTP and worker flows."""

    async def get_by_id_for_user(
        self, db: AsyncSession, interview_id: int, user_id: int
    ) -> Interview | None:
        result = await db.execute(
            select(Interview).where(
                Interview.id == interview_id,
                Interview.user_id == user_id,
            )
        )
        return result.scalar_one_or_none()

    async def list_for_admin(
        self, db: AsyncSession, page: int, per_page: int, status: str | None = None
    ) -> tuple[list[tuple[Interview, str]], int]:
        query = (
            select(Interview, User.email)
            .join(User, Interview.user_id == User.id)
            .order_by(Interview.created_at.desc())
        )
        count_query = select(func.count()).select_from(Interview)
        if status:
            query = query.where(Interview.status == status)
            count_query = count_query.where(Interview.status == status)

        total = int(await db.scalar(count_query) or 0)
        result = await db.execute(
            query.offset((page - 1) * per_page).limit(per_page)
        )
        return list(result.all()), total

    async def get_by_id(self, db: AsyncSession, interview_id: int) -> Interview | None:
        return await db.get(Interview, interview_id)

    async def list_messages(self, db: AsyncSession, interview_id: int) -> list[InterviewMessage]:
        result = await db.execute(
            select(InterviewMessage)
            .where(InterviewMessage.interview_id == interview_id)
            .order_by(InterviewMessage.id)
        )
        return list(result.scalars().all())

    async def count_in_progress(self, db: AsyncSession, user_id: int) -> int:
        count = await db.scalar(
            select(func.count())
            .select_from(Interview)
            .where(Interview.user_id == user_id, Interview.status == "in_progress")
        )
        return int(count or 0)



    async def get_for_report_export(self, db: AsyncSession, interview_id: int, user_id: int) -> Interview | None:
        result = await db.execute(select(Interview).where(Interview.id == interview_id, Interview.user_id == user_id))
        return result.scalar_one_or_none()

    async def list_completed_for_user(self, db: AsyncSession, user_id: int) -> list[Interview]:
        result = await db.execute(select(Interview).where(Interview.user_id == user_id, Interview.status == "completed").order_by(Interview.created_at.asc(), Interview.id.asc()))
        return list(result.scalars().all())

interview_repository = InterviewRepository()
