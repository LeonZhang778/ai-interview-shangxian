from sqlalchemy import func, select, update
from sqlalchemy.ext.asyncio import AsyncSession
from sqlalchemy.orm import joinedload

from app.models.learning_note import LearningNote
from app.models.note_interaction import PublicNoteCollection, PublicNoteComment, PublicNoteLike


class NoteInteractionRepository:
    async def get_note(self, db: AsyncSession, note_id: int) -> LearningNote | None:
        return await db.get(LearningNote, note_id)

    async def get_like(self, db: AsyncSession, note_id: int, user_id: int) -> PublicNoteLike | None:
        result = await db.execute(select(PublicNoteLike).where(
            PublicNoteLike.note_id == note_id, PublicNoteLike.user_id == user_id
        ))
        return result.scalar_one_or_none()

    async def get_collection(self, db: AsyncSession, note_id: int, user_id: int) -> PublicNoteCollection | None:
        result = await db.execute(select(PublicNoteCollection).where(
            PublicNoteCollection.note_id == note_id, PublicNoteCollection.user_id == user_id
        ))
        return result.scalar_one_or_none()

    async def add(self, db: AsyncSession, record: PublicNoteLike | PublicNoteCollection | PublicNoteComment) -> None:
        db.add(record)

    async def delete(self, db: AsyncSession, record) -> None:
        await db.delete(record)

    async def bump_note_counter(self, db: AsyncSession, note_id: int, field: str, delta: int) -> int:
        column = {
            "like_count": LearningNote.like_count,
            "collect_count": LearningNote.collect_count,
            "comment_count": LearningNote.comment_count,
        }[field]
        expression = func.coalesce(column, 0) + delta
        if delta < 0:
            expression = func.greatest(expression, 0)
        value = await db.scalar(
            update(LearningNote)
            .where(LearningNote.id == note_id)
            .values({field: expression})
            .returning(column)
            .execution_options(synchronize_session=False)
        )
        return int(value or 0)

    async def get_status(self, db: AsyncSession, note_id: int, user_id: int) -> tuple[bool, bool]:
        liked = await db.scalar(select(func.count()).select_from(PublicNoteLike).where(
            PublicNoteLike.note_id == note_id, PublicNoteLike.user_id == user_id
        ))
        collected = await db.scalar(select(func.count()).select_from(PublicNoteCollection).where(
            PublicNoteCollection.note_id == note_id, PublicNoteCollection.user_id == user_id
        ))
        return bool(liked), bool(collected)

    async def list_comments(self, db: AsyncSession, note_id: int, page: int, size: int):
        base = select(PublicNoteComment).where(
            PublicNoteComment.note_id == note_id,
            PublicNoteComment.parent_id.is_(None),
        )
        total = int(await db.scalar(select(func.count()).select_from(base.subquery())) or 0)
        result = await db.execute(
            base.options(joinedload(PublicNoteComment.author))
            .order_by(PublicNoteComment.created_at.desc())
            .offset((page - 1) * size)
            .limit(size)
        )
        comments = list(result.unique().scalars().all())
        ids = [comment.id for comment in comments]
        replies_map: dict[int, list[PublicNoteComment]] = {}
        if ids:
            replies_result = await db.execute(
                select(PublicNoteComment)
                .where(PublicNoteComment.parent_id.in_(ids))
                .options(joinedload(PublicNoteComment.author))
                .order_by(PublicNoteComment.created_at.asc())
            )
            for reply in replies_result.unique().scalars().all():
                replies_map.setdefault(reply.parent_id, []).append(reply)
        return comments, total, replies_map

    async def get_comment(self, db: AsyncSession, comment_id: int) -> PublicNoteComment | None:
        return await db.get(PublicNoteComment, comment_id)

    async def get_comment_with_author(self, db: AsyncSession, comment_id: int) -> PublicNoteComment:
        result = await db.execute(
            select(PublicNoteComment)
            .where(PublicNoteComment.id == comment_id)
            .options(joinedload(PublicNoteComment.author))
        )
        return result.unique().scalar_one()

    async def delete_comment(self, db: AsyncSession, comment: PublicNoteComment) -> None:
        await db.delete(comment)


note_interaction_repository = NoteInteractionRepository()