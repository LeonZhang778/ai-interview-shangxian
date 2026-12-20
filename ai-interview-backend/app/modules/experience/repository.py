"""Persistence queries for experience browsing and moderation."""

from sqlalchemy import func, select
from sqlalchemy.ext.asyncio import AsyncSession
from sqlalchemy.orm import joinedload, selectinload

from app.models.experience import Experience, ExperienceComment, ExperienceTag
from app.models.user import User


class ExperienceRepository:
    async def _tags_by_ids(self, db: AsyncSession, experience_ids: list[int]) -> dict[int, list[str]]:
        if not experience_ids:
            return {}
        result = await db.execute(
            select(ExperienceTag).where(ExperienceTag.experience_id.in_(experience_ids))
        )
        tags: dict[int, list[str]] = {}
        for item in result.scalars().all():
            tags.setdefault(item.experience_id, []).append(item.tag)
        return tags

    async def list_published(
        self, db: AsyncSession, *, company: str | None, position: str | None,
        level: str | None, round_: str | None, q: str | None = None,
        sort: str, page: int, size: int,
    ) -> tuple[list[Experience], int, dict[int, list[str]]]:
        query = select(Experience).where(Experience.status == "published")
        for value, column in ((company, Experience.company), (position, Experience.position),
                              (level, Experience.level), (round_, Experience.round)):
            if value:
                query = query.where(column == value)
        # 关键词搜索：标题 / 公司 / 岗位，三者任一命中即可
        if q:
            from sqlalchemy import or_
            like = f"%{q.strip()}%"
            query = query.where(
                or_(
                    Experience.title.ilike(like),
                    Experience.company.ilike(like),
                    Experience.position.ilike(like),
                )
            )
        if sort == "popular":
            query = query.order_by(Experience.view_count.desc())
        elif sort == "collected":
            query = query.order_by(Experience.collect_count.desc())
        else:
            query = query.order_by(Experience.created_at.desc())
        total = int(await db.scalar(select(func.count()).select_from(query.subquery())) or 0)
        result = await db.execute(query.offset((page - 1) * size).limit(size))
        experiences = list(result.scalars().all())
        return experiences, total, await self._tags_by_ids(db, [item.id for item in experiences])

    async def list_by_author(
        self, db: AsyncSession, user_id: int, page: int, size: int,
        status: str | None = None,
    ) -> tuple[list[Experience], int, dict[int, list[str]]]:
        query = select(Experience).where(Experience.author_id == user_id)
        if status:
            query = query.where(Experience.status == status)
        query = query.order_by(Experience.created_at.desc())
        total = int(await db.scalar(select(func.count()).select_from(query.subquery())) or 0)
        result = await db.execute(query.offset((page - 1) * size).limit(size))
        experiences = list(result.scalars().all())
        return experiences, total, await self._tags_by_ids(db, [item.id for item in experiences])

    async def status_counts_by_author(self, db: AsyncSession, user_id: int) -> dict[str, int]:
        """我的投稿页状态 tab 的计数：全部 / 审核中 / 已发布 / 已驳回 / 草稿。"""
        result = await db.execute(
            select(Experience.status, func.count())
            .where(Experience.author_id == user_id)
            .group_by(Experience.status)
        )
        counts = {"all": 0}
        for status, n in result.fetchall():
            counts[status or "pending"] = int(n)
            counts["all"] += int(n)
        return counts

    async def get_review_notification_details(
        self, db: AsyncSession, experience_id: int
    ) -> tuple[int, str] | None:
        result = await db.execute(
            select(Experience.author_id, Experience.title).where(Experience.id == experience_id)
        )
        row = result.one_or_none()
        if row is None or row.author_id is None:
            return None
        return row.author_id, row.title

    async def list_for_admin(
        self, db: AsyncSession, status: str | None, page: int, size: int
    ) -> tuple[list[Experience], int, dict[int, list[str]], dict[int, str]]:
        query = select(Experience).order_by(Experience.created_at.desc())
        if status:
            query = query.where(Experience.status == status)
        total = int(await db.scalar(select(func.count()).select_from(query.subquery())) or 0)
        result = await db.execute(query.offset((page - 1) * size).limit(size))
        experiences = list(result.scalars().all())
        tags = await self._tags_by_ids(db, [item.id for item in experiences])
        author_ids = [item.author_id for item in experiences if item.author_id]
        authors: dict[int, str] = {}
        if author_ids:
            users = await db.execute(select(User).where(User.id.in_(author_ids)))
            authors = {user.id: user.first_name or user.email.split("@")[0] for user in users.scalars().all()}
        return experiences, total, tags, authors

    async def list_comments(
        self, db: AsyncSession, experience_id: int, page: int, size: int
    ) -> tuple[list[ExperienceComment], int, dict[int, list[ExperienceComment]]]:
        base = select(ExperienceComment).where(
            ExperienceComment.experience_id == experience_id,
            ExperienceComment.parent_id.is_(None),
        )
        total = int(await db.scalar(select(func.count()).select_from(base.subquery())) or 0)
        result = await db.execute(
            base.options(joinedload(ExperienceComment.author))
            .order_by(ExperienceComment.created_at.desc())
            .offset((page - 1) * size).limit(size)
        )
        comments = list(result.unique().scalars().all())
        replies: dict[int, list[ExperienceComment]] = {}
        ids = [item.id for item in comments]
        if ids:
            reply_result = await db.execute(
                select(ExperienceComment)
                .where(ExperienceComment.parent_id.in_(ids))
                .options(joinedload(ExperienceComment.author))
                .order_by(ExperienceComment.created_at.asc())
            )
            for reply in reply_result.unique().scalars().all():
                replies.setdefault(reply.parent_id, []).append(reply)
        return comments, total, replies

    async def get_filter_options(self, db: AsyncSession) -> dict[str, list]:
        columns = {
            "companies": (Experience.company, Experience.company.isnot(None)),
            "positions": (Experience.position, Experience.position.isnot(None)),
            "levels": (Experience.level, Experience.level.isnot(None)),
            "rounds": (Experience.round, Experience.round.isnot(None)),
        }
        options = {}
        for name, (column, extra_filter) in columns.items():
            result = await db.execute(
                select(column).where(Experience.status == "published", extra_filter)
                .distinct().order_by(column)
            )
            options[name] = [row[0] for row in result.fetchall()]
        return options


experience_repository = ExperienceRepository()
