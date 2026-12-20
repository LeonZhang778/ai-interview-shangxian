from dataclasses import dataclass

from sqlalchemy import delete, func, or_, select
from sqlalchemy.ext.asyncio import AsyncSession

from app.models.experience import Experience, ExperienceTag
from app.models.learning_note import LearningNote
from app.models.interview import Interview
from app.models.user import User
from app.models.weakness_stat import WeaknessContribution


@dataclass
class WeaknessSummary:
    keyword: str
    count: int
    scored_count: int
    avg_score: float | None
    last_occurred_at: object | None


class WeaknessRepository:
    """Persistence queries for weakness statistics and practice suggestions."""

    async def lock_user(self, db: AsyncSession, user_id: int) -> bool:
        """Serialize a user's contribution updates and rebuilds in one transaction."""
        result = await db.execute(
            select(User.id).where(User.id == user_id).with_for_update()
        )
        return result.scalar_one_or_none() is not None

    async def get_interview_for_update(
        self, db: AsyncSession, interview_id: int, user_id: int
    ) -> Interview | None:
        result = await db.execute(
            select(Interview)
            .where(Interview.id == interview_id, Interview.user_id == user_id)
            .with_for_update()
        )
        return result.scalar_one_or_none()

    async def list_interviews_for_update(
        self, db: AsyncSession, user_id: int
    ) -> list[Interview]:
        result = await db.execute(
            select(Interview)
            .where(Interview.user_id == user_id)
            .order_by(Interview.id)
            .with_for_update()
        )
        return list(result.scalars().all())

    async def delete_interview_contributions(
        self, db: AsyncSession, user_id: int, interview_id: int
    ) -> None:
        await db.execute(delete(WeaknessContribution).where(
            WeaknessContribution.user_id == user_id,
            WeaknessContribution.interview_id == interview_id,
        ))

    async def delete_user_contributions(self, db: AsyncSession, user_id: int) -> None:
        await db.execute(delete(WeaknessContribution).where(
            WeaknessContribution.user_id == user_id,
        ))

    async def add_contributions(
        self, db: AsyncSession, *, user_id: int, interview: Interview,
        keywords: list[str], score: float | None, occurred_at,
    ) -> None:
        db.add_all([
            WeaknessContribution(
                user_id=user_id,
                interview_id=interview.id,
                keyword=keyword,
                overall_score=score,
                occurred_at=occurred_at,
            )
            for keyword in keywords
        ])

    async def list_for_user(self, db: AsyncSession, user_id: int, limit: int) -> list[WeaknessSummary]:
        result = await db.execute(
            select(
                WeaknessContribution.keyword.label("keyword"),
                func.count(WeaknessContribution.id).label("count"),
                func.count(WeaknessContribution.overall_score).label("scored_count"),
                func.avg(WeaknessContribution.overall_score).label("avg_score"),
                func.max(WeaknessContribution.occurred_at).label("last_occurred_at"),
            )
            .where(WeaknessContribution.user_id == user_id)
            .group_by(WeaknessContribution.keyword)
            .order_by(func.count(WeaknessContribution.id).desc(), func.max(WeaknessContribution.occurred_at).desc())
            .limit(limit)
        )
        return [WeaknessSummary(**row._mapping) for row in result.all()]

    async def count_mistake_notes(self, db: AsyncSession, user_id: int) -> int:
        return int(await db.scalar(
            select(func.count()).select_from(LearningNote).where(
                LearningNote.user_id == user_id,
                LearningNote.note_type == "mistake",
            )
        ) or 0)

    async def list_recent_mistake_notes(self, db: AsyncSession, user_id: int) -> list[LearningNote]:
        result = await db.execute(
            select(LearningNote)
            .where(LearningNote.user_id == user_id, LearningNote.note_type == "mistake")
            .order_by(LearningNote.updated_at.desc())
            .limit(10)
        )
        return list(result.scalars().all())

    async def search_practice_experiences(
        self, db: AsyncSession, keyword: str, limit: int = 3
    ) -> list[Experience]:
        tag_subquery = select(ExperienceTag.experience_id).where(
            ExperienceTag.tag.ilike(f"%{keyword}%")
        )
        result = await db.execute(
            select(Experience)
            .where(
                Experience.status == "published",
                or_(
                    Experience.title.ilike(f"%{keyword}%"),
                    Experience.content.ilike(f"%{keyword}%"),
                    Experience.company.ilike(f"%{keyword}%"),
                    Experience.position.ilike(f"%{keyword}%"),
                    Experience.id.in_(tag_subquery),
                ),
            )
            .order_by(Experience.like_count.desc(), Experience.view_count.desc())
            .limit(limit)
        )
        return list(result.scalars().all())


weakness_repository = WeaknessRepository()