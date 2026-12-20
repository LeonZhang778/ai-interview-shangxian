from sqlalchemy import and_, func, or_, select
from sqlalchemy.ext.asyncio import AsyncSession

from app.models.learning_note import LearningNote
from app.models.notebook import Notebook


class NotebookRepository:
    async def get_tree_data(self, db: AsyncSession, user_id: int) -> tuple[list[Notebook], list[tuple[int, int]]]:
        result = await db.execute(
            select(Notebook)
            .where(Notebook.user_id == user_id)
            .order_by(Notebook.sort_order, Notebook.id)
        )
        notebooks = list(result.scalars().all())
        counts = await db.execute(
            select(LearningNote.notebook_id, func.count(LearningNote.id))
            .where(LearningNote.user_id == user_id, LearningNote.notebook_id.isnot(None))
            .group_by(LearningNote.notebook_id)
        )
        return notebooks, list(counts.all())

    async def get_by_id(self, db: AsyncSession, notebook_id: int) -> Notebook | None:
        return await db.get(Notebook, notebook_id)

    async def create(self, db: AsyncSession, notebook: Notebook) -> Notebook:
        db.add(notebook)
        await db.flush()
        await db.refresh(notebook)
        return notebook

    async def save(self, db: AsyncSession) -> None:
        await db.flush()

    async def list_children(self, db: AsyncSession, user_id: int, parent_id: int) -> list[Notebook]:
        result = await db.execute(select(Notebook).where(
            Notebook.user_id == user_id, Notebook.parent_id == parent_id
        ))
        return list(result.scalars().all())

    async def list_notes(self, db: AsyncSession, user_id: int, notebook_id: int) -> list[LearningNote]:
        result = await db.execute(select(LearningNote).where(
            LearningNote.user_id == user_id, LearningNote.notebook_id == notebook_id
        ))
        return list(result.scalars().all())

    async def delete(self, db: AsyncSession, notebook: Notebook) -> None:
        await db.delete(notebook)


class NoteRecommendationRepository:
    async def get_by_id(self, db: AsyncSession, note_id: int) -> LearningNote | None:
        return await db.get(LearningNote, note_id)

    async def find_related_candidates(
        self, db: AsyncSession, note: LearningNote, user_id: int | None, tags: list[str], limit: int
    ) -> list[LearningNote]:
        conditions = [LearningNote.id != note.id]
        if user_id:
            conditions.append(or_(
                LearningNote.user_id == user_id,
                and_(LearningNote.visibility == "public", LearningNote.status == "published"),
            ))
        else:
            conditions.extend([LearningNote.visibility == "public", LearningNote.status == "published"])
        if tags:
            tag_filters = []
            for tag in tags:
                tag_filters.extend([
                    LearningNote.tags == tag,
                    LearningNote.tags.ilike(f"{tag},%"),
                    LearningNote.tags.ilike(f"%,{tag}"),
                    LearningNote.tags.ilike(f"%,{tag},%"),
                ])
            conditions.append(or_(*tag_filters))
        else:
            conditions.append(or_(
                LearningNote.note_type == note.note_type,
                LearningNote.title.ilike(f"%{note.title[:20]}%"),
            ))
        result = await db.execute(
            select(LearningNote).where(*conditions)
            .order_by(LearningNote.updated_at.desc())
            .limit(max(limit * 4, limit))
        )
        return list(result.scalars().all())

    async def find_for_keywords(
        self, db: AsyncSession, user_id: int, keywords: list[str], limit: int
    ) -> list[LearningNote]:
        filters = []
        for keyword in keywords[:10]:
            filters.extend([
                LearningNote.title.ilike(f"%{keyword}%"),
                LearningNote.tags.ilike(f"%{keyword}%"),
                LearningNote.content.ilike(f"%{keyword}%"),
            ])
        result = await db.execute(
            select(LearningNote)
            .where(LearningNote.user_id == user_id, or_(*filters))
            .order_by(LearningNote.updated_at.desc())
            .limit(limit)
        )
        return list(result.scalars().all())


notebook_repository = NotebookRepository()
note_recommendation_repository = NoteRecommendationRepository()

class LearningExportRepository:
    async def get_note_for_user(self, db: AsyncSession, note_id: int, user_id: int) -> LearningNote | None:
        result = await db.execute(select(LearningNote).where(LearningNote.id == note_id, LearningNote.user_id == user_id))
        return result.scalar_one_or_none()

    async def get_note_with_notebook(self, db: AsyncSession, note_id: int, user_id: int):
        result = await db.execute(select(LearningNote, Notebook.name).outerjoin(Notebook, LearningNote.notebook_id == Notebook.id).where(LearningNote.id == note_id, LearningNote.user_id == user_id))
        return result.first()

    async def get_owned_notebook(self, db: AsyncSession, notebook_id: int, user_id: int) -> Notebook | None:
        result = await db.execute(select(Notebook).where(Notebook.id == notebook_id, Notebook.user_id == user_id))
        return result.scalar_one_or_none()

    async def list_child_ids(self, db: AsyncSession, parent_ids: list[int], user_id: int) -> list[int]:
        result = await db.scalars(select(Notebook.id).where(Notebook.user_id == user_id, Notebook.parent_id.in_(parent_ids)))
        return list(result.all())

    async def list_export_rows(self, db: AsyncSession, user_id: int, notebook_ids: list[int] | None):
        query = select(LearningNote, Notebook.name).outerjoin(Notebook, LearningNote.notebook_id == Notebook.id).where(LearningNote.user_id == user_id)
        if notebook_ids is not None:
            query = query.where(LearningNote.notebook_id.in_(notebook_ids))
        result = await db.execute(query.order_by(LearningNote.notebook_id, LearningNote.created_at))
        return list(result.all())


learning_export_repository = LearningExportRepository()
