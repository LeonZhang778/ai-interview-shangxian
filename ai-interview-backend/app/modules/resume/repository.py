"""Persistence operations for resume records."""

from sqlalchemy import select
from sqlalchemy.ext.asyncio import AsyncSession

from app.models.resume import Resume


class ResumeRepository:
    """Resume queries used by the resume service and worker tasks."""

    async def create(self, db: AsyncSession, resume: Resume) -> Resume:
        db.add(resume)
        await db.flush()
        await db.refresh(resume)
        return resume

    async def save(self, db: AsyncSession, resume: Resume) -> None:
        await db.flush()

    async def get_by_id_for_user(
        self, db: AsyncSession, resume_id: int, user_id: int
    ) -> Resume | None:
        result = await db.execute(
            select(Resume).where(Resume.id == resume_id, Resume.user_id == user_id)
        )
        return result.scalar_one_or_none()

    async def list_by_user(self, db: AsyncSession, user_id: int) -> list[Resume]:
        result = await db.execute(
            select(Resume)
            .where(Resume.user_id == user_id)
            .order_by(Resume.created_at.desc())
        )
        return list(result.scalars().all())


resume_repository = ResumeRepository()
