from datetime import datetime

from sqlalchemy import delete, func, select
from sqlalchemy.ext.asyncio import AsyncSession

from app.models.interview import Interview
from app.models.resume import Resume
from app.models.user import User


class UserRepository:
    @staticmethod
    def _keyword_filter(keyword: str | None):
        if not keyword:
            return None
        return (
            User.email.ilike(f"%{keyword}%")
            | User.first_name.ilike(f"%{keyword}%")
            | User.last_name.ilike(f"%{keyword}%")
        )

    async def list_users(
        self, db: AsyncSession, *, page: int, per_page: int, keyword: str | None
    ) -> tuple[list[User], int]:
        query = select(User)
        count_query = select(func.count()).select_from(User)
        keyword_filter = self._keyword_filter(keyword)
        if keyword_filter is not None:
            query = query.where(keyword_filter)
            count_query = count_query.where(keyword_filter)

        total = int(await db.scalar(count_query) or 0)
        result = await db.execute(
            query.order_by(User.created_at.desc())
            .offset((page - 1) * per_page)
            .limit(per_page)
        )
        return list(result.scalars().all()), total

    async def get_by_id(self, db: AsyncSession, user_id: int) -> User | None:
        return await db.get(User, user_id)

    async def get_platform_stats(self, db: AsyncSession) -> dict[str, int]:
        user_count = await db.scalar(select(func.count()).select_from(User))
        resume_count = await db.scalar(select(func.count()).select_from(Resume))
        interview_count = await db.scalar(select(func.count()).select_from(Interview))
        completed_count = await db.scalar(
            select(func.count()).select_from(Interview).where(Interview.status == "completed")
        )
        return {
            "user_count": int(user_count or 0),
            "resume_count": int(resume_count or 0),
            "interview_count": int(interview_count or 0),
            "completed_interview_count": int(completed_count or 0),
        }

    async def lock_inactive_guests(
        self, db: AsyncSession, cutoff: datetime, limit: int
    ) -> list[tuple[int, str | None]]:
        rows = await db.execute(
            select(User.id, User.avatar)
            .where(User.is_guest.is_(True), User.last_active_at < cutoff)
            .order_by(User.id)
            .limit(limit)
            .with_for_update()
        )
        return [(user_id, avatar) for user_id, avatar in rows]

    async def delete_guest_users(self, db: AsyncSession, user_ids: list[int]) -> int:
        deleted = await db.scalars(
            delete(User).where(User.is_guest.is_(True), User.id.in_(user_ids)).returning(User.id)
        )
        return len(deleted.all())


user_repository = UserRepository()
