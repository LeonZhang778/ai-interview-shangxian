from datetime import datetime

from sqlalchemy import func, select, update
from sqlalchemy.ext.asyncio import AsyncSession

from app.models.experience import Experience
from app.models.interview import Interview
from app.models.interview_message import InterviewMessage
from app.models.resume import Resume


class ReportRepository:
    """Persistence operations needed by interview report generation."""

    async def claim_regeneration(self, db: AsyncSession, interview_id: int, cutoff: datetime) -> bool:
        result = await db.execute(
            update(Interview)
            .where(
                Interview.id == interview_id,
                Interview.report_status.in_(("pending", "failed")),
                Interview.updated_at < cutoff,
            )
            .values(report_status="pending", updated_at=func.now())
            .returning(Interview.id)
        )
        claimed = result.first() is not None
        return claimed

    async def get_interview(self, db: AsyncSession, interview_id: int) -> Interview | None:
        return await db.get(Interview, interview_id)

    async def get_resume(self, db: AsyncSession, resume_id: int) -> Resume | None:
        return await db.get(Resume, resume_id)

    async def get_experience(self, db: AsyncSession, experience_id: int) -> Experience | None:
        return await db.get(Experience, experience_id)

    async def list_candidate_messages(self, db: AsyncSession, interview_id: int) -> list[InterviewMessage]:
        result = await db.execute(
            select(InterviewMessage).where(
                InterviewMessage.interview_id == interview_id,
                InterviewMessage.role == "candidate",
            )
        )
        return list(result.scalars().all())

    async def save(self, db: AsyncSession, interview: Interview) -> None:
        """Mutations are flushed by the owning service transaction."""

    async def mark_failed(self, db: AsyncSession, interview_id: int) -> None:
        await db.execute(
            update(Interview)
            .where(Interview.id == interview_id, Interview.report_status != "ready")
            .values(report_status="failed", updated_at=func.now())
        )
        await db.flush()


report_repository = ReportRepository()