from datetime import datetime
from math import ceil

from sqlalchemy import func, select
from sqlalchemy.ext.asyncio import AsyncSession

from app.models.flashcard import Flashcard
from app.models.learning_note import LearningNote


class FlashcardRepository:
    """Persistence operations for learning flashcards."""

    async def list_due(self, db: AsyncSession, user_id: int, now: datetime, limit: int) -> list[Flashcard]:
        result = await db.execute(
            select(Flashcard)
            .where(Flashcard.user_id == user_id, Flashcard.next_review_at <= now)
            .order_by(Flashcard.next_review_at.asc())
            .limit(limit)
        )
        return list(result.scalars().all())

    async def get_stats(self, db: AsyncSession, user_id: int, now: datetime, today_start: datetime) -> dict[str, int]:
        total = await db.scalar(select(func.count()).select_from(Flashcard).where(Flashcard.user_id == user_id)) or 0
        due = await db.scalar(select(func.count()).select_from(Flashcard).where(
            Flashcard.user_id == user_id, Flashcard.next_review_at <= now
        )) or 0
        mastered = await db.scalar(select(func.count()).select_from(Flashcard).where(
            Flashcard.user_id == user_id, Flashcard.interval >= 21
        )) or 0
        reviewed_today = await db.scalar(select(func.count()).select_from(Flashcard).where(
            Flashcard.user_id == user_id, Flashcard.last_reviewed_at >= today_start
        )) or 0
        return {"total": int(total), "due": int(due), "mastered": int(mastered), "reviewed_today": int(reviewed_today)}

    async def get_by_id(self, db: AsyncSession, card_id: int) -> Flashcard | None:
        return await db.get(Flashcard, card_id)

    async def get_note(self, db: AsyncSession, note_id: int) -> LearningNote | None:
        return await db.get(LearningNote, note_id)

    async def count_auto_for_note(self, db: AsyncSession, user_id: int, note_id: int) -> int:
        count = await db.scalar(select(func.count()).select_from(Flashcard).where(
            Flashcard.user_id == user_id,
            Flashcard.note_id == note_id,
            Flashcard.source == "auto",
        ))
        return int(count or 0)

    async def create_many(self, db: AsyncSession, cards: list[Flashcard]) -> None:
        for card in cards:
            db.add(card)
        await db.flush()
        for card in cards:
            await db.refresh(card)

    async def list_for_user(self, db: AsyncSession, user_id: int, page: int, size: int) -> tuple[list[Flashcard], int]:
        query = select(Flashcard).where(Flashcard.user_id == user_id).order_by(Flashcard.created_at.desc())
        total = int(await db.scalar(select(func.count()).select_from(query.subquery())) or 0)
        result = await db.execute(query.offset((page - 1) * size).limit(size))
        return list(result.scalars().all()), total


flashcard_repository = FlashcardRepository()