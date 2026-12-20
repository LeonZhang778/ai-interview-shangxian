import logging
from typing import Dict, Optional
from sqlalchemy.ext.asyncio import AsyncSession
from sqlalchemy import select, func, update
from sqlalchemy.orm import selectinload, joinedload
from app.models.experience import Experience, ExperienceTag, UserCollection, UserLike, ExperienceComment
from app.models.user import User
from app.shared.exceptions.http import NotFoundError, AuthorizationError
from app.shared.utils.counters import bump_counter
from app.modules.experience.repository import experience_repository

logger = logging.getLogger(__name__)

MAX_TAGS = 5


def normalize_tags(tags, drop=()) -> list:
    """标签去重与归一化：去空白、去重（忽略大小写与全半角差异）、保序、限量。

    drop 用于剔除与「公司/岗位/级别/轮次」等字段重复的标签，
    避免同一信息在详情页出现两次（面包屑/字段 chip 已承载该信息）。
    """
    dropped = {str(d).strip().casefold() for d in drop if d}
    seen = set()
    out = []
    for raw in tags or []:
        tag = str(raw or "").strip()
        if not tag:
            continue
        key = tag.casefold()
        if key in seen or key in dropped:
            continue
        seen.add(key)
        out.append(tag)
        if len(out) >= MAX_TAGS:
            break
    return out


def display_name(user) -> str:
    """用户展示名：库里 first_name/last_name 是分开存的，只取 first_name 会丢姓。

    优先拼「姓 + 名」，都没有时回退邮箱前缀。
    """
    if not user:
        return "匿名用户"
    last = (getattr(user, "last_name", None) or "").strip()
    first = (getattr(user, "first_name", None) or "").strip()
    if first and last and last != first:
        return f"{last}{first}"
    name = first or last
    email = getattr(user, "email", None) or ""
    return name or (email.split("@")[0] if email else "匿名用户")


def build_summary(content: str, limit: int = 120) -> str:
    """从正文首段生成摘录，避免所有卡片都是同一句模板文案。

    跳过 Markdown 标题行（## 面试流程 这类结构标记），取第一段有内容的正文；
    截断到 limit 字并补省略号。正文为空时返回空串，由前端隐藏该行。
    """
    for raw in (content or "").split("\n"):
        line = raw.strip()
        if not line:
            continue
        if line.startswith("#") or line.startswith("```"):
            continue
        line = line.lstrip("-*+> ").strip()
        if not line:
            continue
        return line if len(line) <= limit else line[:limit].rstrip() + "…"
    return ""


class ExperienceService:

    @staticmethod
    async def get_experiences(
        db: AsyncSession,
        company: Optional[str] = None,
        position: Optional[str] = None,
        level: Optional[str] = None,
        round_: Optional[str] = None,
        q: Optional[str] = None,
        sort: str = "latest",
        page: int = 1,
        size: int = 20
    ) -> Dict:
        """获取面经列表，支持关键词搜索、筛选和分页"""
        experiences, total, tags_map = await experience_repository.list_published(
            db, company=company, position=position, level=level, round_=round_,
            q=q, sort=sort, page=page, size=size,
        )

        items = [
            {
                "id": e.id,
                "title": e.title,
                "company": e.company,
                "position": e.position,
                "level": e.level,
                "round": e.round,
                "summary": e.summary,
                "view_count": e.view_count,
                "like_count": e.like_count,
                "collect_count": e.collect_count,
                "tags": tags_map.get(e.id, []),
                "created_at": e.created_at.strftime("%Y-%m-%d") if e.created_at else None
            }
            for e in experiences
        ]

        return {
            "items": items,
            "total": total,
            "page": page,
            "size": size,
            "has_more": (page * size) < total
        }

    @staticmethod
    async def get_experience_detail(
        db: AsyncSession,
        experience_id: int,
        user_id: Optional[int] = None
    ) -> Dict:
        """获取面经详情，同时增加阅读量"""
        query = select(Experience).where(
            Experience.id == experience_id,
            Experience.status == "published"
        ).options(selectinload(Experience.tags))
        result = await db.execute(query)
        experience = result.scalar_one_or_none()

        if not experience:
            raise NotFoundError(message="面经不存在")

        # 增加阅读量：数据库端原子自增，并发浏览不会互相覆盖
        view_count = await bump_counter(db, Experience, experience_id, Experience.view_count, 1)
        await db.commit()

        # 获取作者信息
        author_name = "匿名用户"
        if not experience.is_anonymous and experience.author_id:
            from app.models.user import User
            user_query = select(User).where(User.id == experience.author_id)
            user_result = await db.execute(user_query)
            user = user_result.scalar_one_or_none()
            if user:
                author_name = display_name(user)

        # 获取相关面经（同公司或同岗位的其他文章）
        related_query = select(Experience).where(
            Experience.id != experience_id,
            Experience.status == "published"
        )
        # 优先同公司，其次同岗位
        related_query = related_query.where(
            (Experience.company == experience.company) | (Experience.position == experience.position)
        ).order_by(Experience.view_count.desc()).limit(3)

        related_result = await db.execute(related_query)
        related_experiences = related_result.scalars().all()

        # 获取相关面经的标签
        related_ids = [r.id for r in related_experiences]
        related_tags_map = {}
        if related_ids:
            tag_query = select(ExperienceTag).where(ExperienceTag.experience_id.in_(related_ids))
            tag_result = await db.execute(tag_query)
            for t in tag_result.scalars().all():
                related_tags_map.setdefault(t.experience_id, []).append(t.tag)

        related_items = [
            {
                "id": r.id,
                "title": r.title,
                "company": r.company,
                "position": r.position,
                "level": r.level,
                "round": r.round,
                "summary": r.summary,
                "view_count": r.view_count,
                "like_count": r.like_count,
                "collect_count": r.collect_count,
                "tags": related_tags_map.get(r.id, []),
                "created_at": r.created_at.strftime("%Y-%m-%d") if r.created_at else None
            }
            for r in related_experiences
        ]

        # 标签去重：入库可能重复写入，渲染阶段兜底
        # 与公司/岗位/级别/轮次重复的标签不再作为「话题标签」输出，
        # 这些信息已由面包屑与字段 chip 承载，避免首屏重复三遍。
        raw_tags = [t.tag for t in experience.tags]
        facets = [experience.company, experience.position, experience.level, experience.round]
        tags = normalize_tags(raw_tags, drop=[f for f in facets if f])

        return {
            "id": experience.id,
            "title": experience.title,
            "company": experience.company,
            "position": experience.position,
            "level": experience.level,
            "round": experience.round,
            "content": experience.content,
            "summary": experience.summary,
            "view_count": view_count,
            "like_count": experience.like_count,
            "collect_count": experience.collect_count,
            "is_anonymous": experience.is_anonymous,
            "author_name": author_name,
            "tags": tags,
            "related": related_items,
            "related_total": len(related_items),
            "created_at": experience.created_at.strftime("%Y-%m-%d") if experience.created_at else None
        }

    @staticmethod
    async def like_experience(
        db: AsyncSession,
        experience_id: int,
        user_id: int
    ) -> Dict:
        """点赞/取消点赞面经（toggle）"""
        experience = await db.get(Experience, experience_id)
        if not experience or experience.status != "published":
            raise NotFoundError(message="面经不存在")

        result = await db.execute(
            select(UserLike).where(
                UserLike.user_id == user_id,
                UserLike.experience_id == experience_id
            )
        )
        existing = result.scalar_one_or_none()

        if existing:
            await db.delete(existing)
            delta = -1
            liked = False
        else:
            db.add(UserLike(user_id=user_id, experience_id=experience_id))
            delta = 1
            liked = True

        # 计数在数据库端原子增减：并发点赞不会互相覆盖，列值为 NULL 也不会抛 TypeError
        like_count = await bump_counter(db, Experience, experience_id, Experience.like_count, delta)
        await db.commit()
        return {"liked": liked, "like_count": like_count}

    @staticmethod
    async def collect_experience(
        db: AsyncSession,
        experience_id: int,
        user_id: int
    ) -> Dict:
        """收藏/取消收藏面经"""
        experience = await db.get(Experience, experience_id)
        if not experience or experience.status != "published":
            raise NotFoundError(message="面经不存在")

        # 检查是否已收藏
        query = select(UserCollection).where(
            UserCollection.user_id == user_id,
            UserCollection.experience_id == experience_id
        )
        result = await db.execute(query)
        existing = result.scalar_one_or_none()

        if existing:
            # 取消收藏
            await db.delete(existing)
            delta = -1
            collected = False
        else:
            # 添加收藏
            collection = UserCollection(user_id=user_id, experience_id=experience_id)
            db.add(collection)
            delta = 1
            collected = True

        collect_count = await bump_counter(db, Experience, experience_id, Experience.collect_count, delta)
        await db.commit()

        return {
            "collected": collected,
            "collect_count": collect_count
        }

    @staticmethod
    async def get_comments(
        db: AsyncSession,
        experience_id: int,
        page: int = 1,
        size: int = 20
    ) -> Dict:
        """获取评论列表（顶级评论 + 嵌套回复）"""
        # 只查顶级评论
        comments, total, replies_map = await experience_repository.list_comments(
            db, experience_id, page, size
        )

        items = []
        for c in comments:
            replies_data = []
            for r in replies_map.get(c.id, []):
                replies_data.append({
                    "id": r.id,
                    "content": r.content,
                    "user": {"id": r.author.id, "first_name": display_name(r.author), "avatar": r.author.avatar},
                    "parent_id": r.parent_id,
                    "like_count": r.like_count,
                    "created_at": r.created_at.isoformat(),
                })
            items.append({
                "id": c.id,
                "content": c.content,
                "user": {"id": c.author.id, "first_name": display_name(c.author), "avatar": c.author.avatar},
                "parent_id": None,
                "replies": replies_data,
                "like_count": c.like_count,
                "created_at": c.created_at.isoformat(),
            })

        return {"items": items, "total": total, "page": page, "per_page": size}

    @staticmethod
    async def create_comment(
        db: AsyncSession,
        experience_id: int,
        user_id: int,
        content: str,
        parent_id: Optional[int] = None
    ) -> Dict:
        """发表评论"""
        experience = await db.get(Experience, experience_id)
        if not experience or experience.status != "published":
            raise NotFoundError(message="面经不存在")

        if parent_id:
            parent = await db.get(ExperienceComment, parent_id)
            if not parent or parent.experience_id != experience_id:
                raise NotFoundError(message="父评论不存在")

        comment = ExperienceComment(
            experience_id=experience_id,
            user_id=user_id,
            parent_id=parent_id,
            content=content,
        )
        db.add(comment)
        await db.commit()
        await db.refresh(comment)

        return {
            "id": comment.id,
            "content": comment.content,
            "user": {"id": comment.author.id, "first_name": display_name(comment.author), "avatar": comment.author.avatar},
            "parent_id": comment.parent_id,
            "replies": [],
            "like_count": 0,
            "created_at": comment.created_at.isoformat(),
        }

    @staticmethod
    async def delete_comment(
        db: AsyncSession,
        comment_id: int,
        user_id: int
    ) -> None:
        """删除自己的评论"""
        comment = await db.get(ExperienceComment, comment_id)
        if not comment:
            raise NotFoundError(message="评论不存在")
        if comment.user_id != user_id:
            from app.shared.exceptions.http import AuthorizationError
            raise AuthorizationError(message="只能删除自己的评论")

        await db.delete(comment)
        await db.commit()

    @staticmethod
    async def check_user_liked(db: AsyncSession, user_id: int, experience_id: int) -> bool:
        """检查用户是否已点赞"""
        result = await db.execute(
            select(UserLike).where(
                UserLike.user_id == user_id,
                UserLike.experience_id == experience_id
            )
        )
        return result.scalar_one_or_none() is not None

    @staticmethod
    async def check_user_collected(db: AsyncSession, user_id: int, experience_id: int) -> bool:
        """检查用户是否已收藏"""
        result = await db.execute(
            select(UserCollection).where(
                UserCollection.user_id == user_id,
                UserCollection.experience_id == experience_id
            )
        )
        return result.scalar_one_or_none() is not None

    @staticmethod
    async def get_filter_options(db: AsyncSession) -> Dict:
        """获取筛选选项（所有出现过的公司、岗位、级别、轮次）"""
        return await experience_repository.get_filter_options(db)

    @staticmethod
    async def submit_experience(
        db: AsyncSession,
        user_id: int,
        title: str,
        company: str,
        position: str,
        content: str,
        level: Optional[str] = None,
        round_: Optional[str] = None,
        summary: Optional[str] = None,
        tags: Optional[list] = None,
        is_anonymous: bool = False,
    ) -> Dict:
        """用户提交面经投稿"""
        experience = Experience(
            title=title,
            company=company,
            position=position,
            content=content,
            level=level,
            round=round_,
            summary=(summary or "").strip() or build_summary(content),
            author_id=user_id,
            is_anonymous=is_anonymous,
            status="pending",
        )
        db.add(experience)
        await db.commit()
        await db.refresh(experience)

        # 添加标签（去重、限量，且不重复公司/岗位等已由字段承载的信息）
        clean_tags = normalize_tags(tags, drop=[company, position, level, round_])
        if clean_tags:
            for tag_name in clean_tags:
                db.add(ExperienceTag(experience_id=experience.id, tag=tag_name))
            await db.commit()

        return {
            "id": experience.id,
            "title": experience.title,
            "status": experience.status,
        }

    @staticmethod
    async def get_my_experiences(
        db: AsyncSession,
        user_id: int,
        page: int = 1,
        size: int = 20,
        status: Optional[str] = None,
    ) -> Dict:
        """获取我的投稿列表（支持按状态筛选）"""
        experiences, total, tags_map = await experience_repository.list_by_author(
            db, user_id, page, size, status=status
        )
        status_counts = await experience_repository.status_counts_by_author(db, user_id)

        items = [
            {
                "id": e.id,
                "title": e.title,
                "company": e.company,
                "position": e.position,
                "status": e.status,
                "tags": normalize_tags(tags_map.get(e.id, []), drop=[e.company, e.position, e.level, e.round]),
                "like_count": e.like_count,
                "collect_count": e.collect_count,
                "view_count": e.view_count,
                "created_at": e.created_at.strftime("%Y-%m-%d %H:%M") if e.created_at else None,
            }
            for e in experiences
        ]

        return {
            "items": items,
            "total": total,
            "page": page,
            "size": size,
            "has_more": (page * size) < total,
            "status_counts": status_counts,
        }

    @staticmethod
    async def get_my_experience_detail(
        db: AsyncSession,
        user_id: int,
        experience_id: int,
    ) -> Dict:
        """获取当前用户自己的投稿详情"""
        query = (
            select(Experience)
            .where(Experience.id == experience_id)
            .options(selectinload(Experience.tags))
        )
        result = await db.execute(query)
        experience = result.scalar_one_or_none()

        if not experience:
            raise NotFoundError(message="面经不存在")
        if experience.author_id != user_id:
            raise AuthorizationError(message="只能查看自己的投稿")

        return {
            "id": experience.id,
            "title": experience.title,
            "company": experience.company,
            "position": experience.position,
            "level": experience.level,
            "round": experience.round,
            "content": experience.content,
            "summary": experience.summary,
            "status": experience.status,
            "is_anonymous": experience.is_anonymous,
            "tags": [t.tag for t in experience.tags],
            "created_at": experience.created_at.strftime("%Y-%m-%d %H:%M") if experience.created_at else None,
        }

    @staticmethod
    async def update_my_experience(
        db: AsyncSession,
        user_id: int,
        experience_id: int,
        title: str,
        company: str,
        position: str,
        content: str,
        level: Optional[str] = None,
        round_: Optional[str] = None,
        summary: Optional[str] = None,
        tags: Optional[list] = None,
        is_anonymous: bool = False,
    ) -> Dict:
        """更新当前用户自己的投稿，并重新置为待审核"""
        query = (
            select(Experience)
            .where(Experience.id == experience_id)
            .options(selectinload(Experience.tags))
        )
        result = await db.execute(query)
        experience = result.scalar_one_or_none()

        if not experience:
            raise NotFoundError(message="面经不存在")
        if experience.author_id != user_id:
            raise AuthorizationError(message="只能修改自己的投稿")

        experience.title = title
        experience.company = company
        experience.position = position
        experience.content = content
        experience.level = level
        experience.round = round_
        experience.summary = (summary or "").strip() or build_summary(content)
        experience.is_anonymous = is_anonymous
        experience.status = "pending"

        for tag in list(experience.tags):
            await db.delete(tag)
        await db.flush()

        for tag_name in normalize_tags(tags, drop=[company, position, level, round_]):
            db.add(ExperienceTag(experience_id=experience.id, tag=tag_name))

        await db.commit()
        await db.refresh(experience)

        return {"id": experience.id, "status": experience.status}


    @staticmethod
    async def delete_my_experience(
        db: AsyncSession,
        user_id: int,
        experience_id: int,
    ) -> Dict:
        """Delete a community submission owned by the current user."""
        from sqlalchemy import delete as sql_delete, update as sql_update
        from app.models.interview import Interview

        experience = await db.get(Experience, experience_id)
        if not experience:
            raise NotFoundError(message="面经不存在")
        if experience.author_id != user_id:
            raise AuthorizationError(message="只能删除自己的投稿")

        await db.execute(
            sql_update(Interview)
            .where(Interview.experience_id == experience_id)
            .values(experience_id=None)
        )
        await db.execute(sql_delete(ExperienceComment).where(ExperienceComment.experience_id == experience_id))
        await db.execute(sql_delete(UserLike).where(UserLike.experience_id == experience_id))
        await db.execute(sql_delete(UserCollection).where(UserCollection.experience_id == experience_id))
        await db.execute(sql_delete(ExperienceTag).where(ExperienceTag.experience_id == experience_id))
        await db.delete(experience)
        await db.commit()
        return {"id": experience_id, "message": "面经已删除"}

    @staticmethod
    async def admin_list_experiences(
        db: AsyncSession,
        status: Optional[str] = None,
        page: int = 1,
        size: int = 20,
    ) -> Dict:
        """管理员获取面经列表（含待审核）"""
        experiences, total, tags_map, authors_map = await experience_repository.list_for_admin(
            db, status, page, size
        )

        items = [
            {
                "id": e.id,
                "title": e.title,
                "company": e.company,
                "position": e.position,
                "status": e.status,
                "is_anonymous": e.is_anonymous,
                "author_name": authors_map.get(e.author_id, "未知") if not e.is_anonymous else "匿名",
                "tags": tags_map.get(e.id, []),
                "view_count": e.view_count,
                "like_count": e.like_count,
                "created_at": e.created_at.strftime("%Y-%m-%d %H:%M") if e.created_at else None,
            }
            for e in experiences
        ]

        return {"items": items, "total": total, "page": page, "size": size}

    @staticmethod
    async def admin_review_experience(
        db: AsyncSession,
        experience_id: int,
        action: str,
    ) -> Dict:
        """管理员审核面经（approve/reject）"""
        experience = await db.get(Experience, experience_id)
        if not experience:
            raise NotFoundError(message="面经不存在")

        if action == "approve":
            experience.status = "published"
        elif action == "reject":
            experience.status = "rejected"
        else:
            from app.shared.exceptions.http import ValidationError
            raise ValidationError(message="无效的操作")

        await db.flush()
        return {"id": experience.id, "status": experience.status}

    @staticmethod
    async def get_review_notification_details(
        db: AsyncSession, experience_id: int
    ) -> tuple[int, str] | None:
        return await experience_repository.get_review_notification_details(db, experience_id)

    @staticmethod
    async def admin_get_experience_detail(
        db: AsyncSession,
        experience_id: int,
    ) -> Dict:
        """管理员获取面经详情"""
        query = select(Experience).where(Experience.id == experience_id).options(selectinload(Experience.tags))
        result = await db.execute(query)
        experience = result.scalar_one_or_none()

        if not experience:
            raise NotFoundError(message="面经不存在")

        author_name = "匿名用户"
        if not experience.is_anonymous and experience.author_id:
            user_query = select(User).where(User.id == experience.author_id)
            user_result = await db.execute(user_query)
            user = user_result.scalar_one_or_none()
            if user:
                author_name = display_name(user)

        return {
            "id": experience.id,
            "title": experience.title,
            "company": experience.company,
            "position": experience.position,
            "level": experience.level,
            "round": experience.round,
            "content": experience.content,
            "summary": experience.summary,
            "status": experience.status,
            "is_anonymous": experience.is_anonymous,
            "author_name": author_name,
            "tags": [t.tag for t in experience.tags],
            "view_count": experience.view_count,
            "like_count": experience.like_count,
            "collect_count": experience.collect_count,
            "created_at": experience.created_at.strftime("%Y-%m-%d %H:%M") if experience.created_at else None,
        }

    @staticmethod
    async def admin_delete_experience(
        db: AsyncSession,
        experience_id: int,
    ) -> Dict:
        """管理员删除面经"""
        from sqlalchemy import delete as sql_delete, update as sql_update
        from app.models.interview import Interview

        experience = await db.get(Experience, experience_id)
        if not experience:
            raise NotFoundError(message="面经不存在")
        title = experience.title

        # 先清理关联的面试记录（置空 experience_id）
        await db.execute(
            sql_update(Interview).where(Interview.experience_id == experience_id).values(experience_id=None)
        )
        # 删除关联数据
        await db.execute(sql_delete(ExperienceComment).where(ExperienceComment.experience_id == experience_id))
        await db.execute(sql_delete(UserLike).where(UserLike.experience_id == experience_id))
        await db.execute(sql_delete(UserCollection).where(UserCollection.experience_id == experience_id))
        await db.execute(sql_delete(ExperienceTag).where(ExperienceTag.experience_id == experience_id))

        await db.delete(experience)
        await db.flush()
        return {"id": experience_id, "title": title}

    @staticmethod
    async def admin_batch_review(
        db: AsyncSession,
        experience_ids: list,
        action: str,
    ) -> Dict:
        """管理员批量审核面经"""
        from sqlalchemy import delete as sql_delete, update as sql_update
        from app.models.interview import Interview

        if action not in ("approve", "reject", "delete"):
            from app.shared.exceptions.http import ValidationError
            raise ValidationError(message="无效的操作")

        count = 0
        for eid in experience_ids:
            experience = await db.get(Experience, eid)
            if not experience:
                continue
            if action == "delete":
                # 先清理关联的面试记录（置空 experience_id）
                await db.execute(
                    sql_update(Interview).where(Interview.experience_id == eid).values(experience_id=None)
                )
                # 删除关联数据
                await db.execute(sql_delete(ExperienceComment).where(ExperienceComment.experience_id == eid))
                await db.execute(sql_delete(UserLike).where(UserLike.experience_id == eid))
                await db.execute(sql_delete(UserCollection).where(UserCollection.experience_id == eid))
                await db.execute(sql_delete(ExperienceTag).where(ExperienceTag.experience_id == eid))
                await db.delete(experience)
            elif action == "approve":
                experience.status = "published"
            elif action == "reject":
                experience.status = "rejected"
            count += 1

        await db.flush()
        return {"affected": count, "action": action}

    # ==================== 收藏夹分组 ====================

    @staticmethod
    async def get_user_collections(
        db: AsyncSession,
        user_id: int,
        group_id: Optional[int] = None,
        page: int = 1,
        size: int = 20
    ) -> Dict:
        """获取用户的收藏列表（可按分组筛选）"""
        from app.models.experience import CollectionGroup

        query = (
            select(UserCollection)
            .where(UserCollection.user_id == user_id)
            .options(
                joinedload(UserCollection.group),
                selectinload(UserCollection.experience).joinedload(Experience.author),
                selectinload(UserCollection.experience).selectinload(Experience.tags)
            )
        )

        if group_id is not None:
            if group_id == 0:
                query = query.where(UserCollection.group_id.is_(None))
            else:
                query = query.where(UserCollection.group_id == group_id)

        # 总数
        count_query = select(func.count()).select_from(UserCollection).where(
            UserCollection.user_id == user_id
        )
        if group_id is not None:
            if group_id == 0:
                count_query = count_query.where(UserCollection.group_id.is_(None))
            else:
                count_query = count_query.where(UserCollection.group_id == group_id)

        total_result = await db.execute(count_query)
        total = total_result.scalar()

        # 分页查询
        query = query.order_by(UserCollection.created_at.desc())
        query = query.offset((page - 1) * size).limit(size)
        result = await db.execute(query)
        collections = result.scalars().unique().all()

        items = []
        for c in collections:
            exp = c.experience
            if not exp:
                continue
            items.append({
                "group_id": c.group_id,
                "group_name": c.group.name if c.group else None,
                "experience": {
                    "id": exp.id,
                    "title": exp.title,
                    "company": exp.company,
                    "position": exp.position,
                    "summary": exp.summary,
                    "view_count": exp.view_count,
                    "like_count": exp.like_count,
                    "collect_count": exp.collect_count,
                    "author_name": display_name(exp.author) if exp.author and not exp.is_anonymous else "匿名用户",
                    "tags": [t.tag for t in exp.tags] if exp.tags else [],
                    "created_at": exp.created_at.strftime("%Y-%m-%d %H:%M") if exp.created_at else None,
                }
            })

        return {"items": items, "total": total, "page": page, "size": size}

    @staticmethod
    async def get_collection_groups(
        db: AsyncSession,
        user_id: int
    ) -> list:
        """获取用户的收藏分组列表"""
        from app.models.experience import CollectionGroup

        query = (
            select(CollectionGroup)
            .where(CollectionGroup.user_id == user_id)
            .order_by(CollectionGroup.sort_order, CollectionGroup.id)
        )
        result = await db.execute(query)
        groups = result.scalars().all()

        # 统计每个分组的收藏数
        items = []
        for g in groups:
            count_query = select(func.count()).select_from(UserCollection).where(
                UserCollection.user_id == user_id,
                UserCollection.group_id == g.id
            )
            count_result = await db.execute(count_query)
            count = count_result.scalar()
            items.append({
                "id": g.id,
                "name": g.name,
                "sort_order": g.sort_order,
                "count": count
            })

        # 未分组数量
        ungrouped_query = select(func.count()).select_from(UserCollection).where(
            UserCollection.user_id == user_id,
            UserCollection.group_id.is_(None)
        )
        ungrouped_result = await db.execute(ungrouped_query)
        ungrouped_count = ungrouped_result.scalar()

        return {"groups": items, "ungrouped_count": ungrouped_count}

    @staticmethod
    async def create_collection_group(
        db: AsyncSession,
        user_id: int,
        name: str
    ) -> Dict:
        """创建收藏分组"""
        from app.models.experience import CollectionGroup

        group = CollectionGroup(user_id=user_id, name=name)
        db.add(group)
        await db.commit()
        await db.refresh(group)
        return {"id": group.id, "name": group.name, "sort_order": group.sort_order, "count": 0}

    @staticmethod
    async def update_collection_group(
        db: AsyncSession,
        user_id: int,
        group_id: int,
        name: Optional[str] = None,
        sort_order: Optional[int] = None
    ) -> Dict:
        """更新收藏分组"""
        from app.models.experience import CollectionGroup

        group = await db.get(CollectionGroup, group_id)
        if not group or group.user_id != user_id:
            raise NotFoundError(message="分组不存在")

        if name is not None:
            group.name = name
        if sort_order is not None:
            group.sort_order = sort_order

        await db.commit()
        return {"id": group.id, "name": group.name, "sort_order": group.sort_order}

    @staticmethod
    async def delete_collection_group(
        db: AsyncSession,
        user_id: int,
        group_id: int
    ) -> Dict:
        """删除收藏分组（分组内的收藏项不会被删除，只是变为未分组）"""
        from app.models.experience import CollectionGroup

        group = await db.get(CollectionGroup, group_id)
        if not group or group.user_id != user_id:
            raise NotFoundError(message="分组不存在")

        # 将该分组下的收藏项设为未分组
        await db.execute(
            update(UserCollection).where(
                UserCollection.group_id == group_id
            ).values(group_id=None)
        )

        await db.delete(group)
        await db.commit()
        return {"id": group_id}

    @staticmethod
    async def move_collection(
        db: AsyncSession,
        user_id: int,
        experience_id: int,
        group_id: Optional[int]
    ) -> Dict:
        """移动收藏到指定分组"""
        from app.models.experience import CollectionGroup

        query = select(UserCollection).where(
            UserCollection.user_id == user_id,
            UserCollection.experience_id == experience_id
        )
        result = await db.execute(query)
        collection = result.scalar_one_or_none()

        if not collection:
            raise NotFoundError(message="收藏不存在")

        if group_id is not None and group_id != 0:
            group = await db.get(CollectionGroup, group_id)
            if not group or group.user_id != user_id:
                raise NotFoundError(message="分组不存在")
            collection.group_id = group_id
        else:
            collection.group_id = None

        await db.commit()
        return {"experience_id": experience_id, "group_id": collection.group_id}


experience_service = ExperienceService()
