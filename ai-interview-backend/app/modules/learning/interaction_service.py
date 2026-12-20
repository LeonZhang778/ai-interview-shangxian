import logging
from math import ceil
from typing import Dict, Optional

from sqlalchemy.ext.asyncio import AsyncSession

from app.shared.exceptions.http import AuthorizationError, NotFoundError, ValidationError
from app.models.learning_note import LearningNote
from app.models.note_interaction import (
    PublicNoteCollection,
    PublicNoteComment,
    PublicNoteLike,
)
from app.modules.notification.service import notification_service
from app.modules.learning.interaction_repository import note_interaction_repository

logger = logging.getLogger(__name__)


class NoteInteractionService:
    @staticmethod
    def _is_public(note: LearningNote) -> bool:
        return note.visibility == "public" and note.status == "published"

    @staticmethod
    def _user_payload(user) -> Dict:
        return {
            "id": user.id,
            "first_name": user.first_name or "",
            "last_name": user.last_name or "",
            "avatar": user.avatar,
        }

    @staticmethod
    async def _get_public_note(db: AsyncSession, note_id: int) -> LearningNote:
        note = await note_interaction_repository.get_note(db, note_id)
        if not note or not NoteInteractionService._is_public(note):
            raise NotFoundError(message="公开笔记不存在")
        return note

    @staticmethod
    async def toggle_like(db: AsyncSession, note_id: int, user_id: int) -> Dict:
        note = await NoteInteractionService._get_public_note(db, note_id)
        existing = await note_interaction_repository.get_like(db, note_id, user_id)

        if existing:
            await note_interaction_repository.delete(db, existing)
            delta = -1
            liked = False
        else:
            await note_interaction_repository.add(db, PublicNoteLike(note_id=note_id, user_id=user_id))
            delta = 1
            liked = True
            if note.user_id != user_id:
                await notification_service.create_notification(
                    db=db,
                    user_id=note.user_id,
                    title="有人点赞了你的公开笔记",
                    content=f"你的笔记《{note.title}》收到了新的点赞",
                    notification_type="note_interaction",
                    related_id=note.id,
                    related_type="learning_note",
                    commit=False,
                )

        # 计数在数据库端原子增减：并发点赞不会互相覆盖
        like_count = await note_interaction_repository.bump_note_counter(db, note_id, "like_count", delta)
        await db.commit()
        return {"liked": liked, "like_count": like_count}

    @staticmethod
    async def toggle_collect(db: AsyncSession, note_id: int, user_id: int) -> Dict:
        note = await NoteInteractionService._get_public_note(db, note_id)
        existing = await note_interaction_repository.get_collection(db, note_id, user_id)

        if existing:
            await note_interaction_repository.delete(db, existing)
            delta = -1
            collected = False
        else:
            await note_interaction_repository.add(db, PublicNoteCollection(note_id=note_id, user_id=user_id))
            delta = 1
            collected = True
            if note.user_id != user_id:
                await notification_service.create_notification(
                    db=db,
                    user_id=note.user_id,
                    title="有人收藏了你的公开笔记",
                    content=f"你的笔记《{note.title}》被收藏了",
                    notification_type="note_interaction",
                    related_id=note.id,
                    related_type="learning_note",
                    commit=False,
                )

        collect_count = await note_interaction_repository.bump_note_counter(db, note_id, "collect_count", delta)
        await db.commit()
        return {"collected": collected, "collect_count": collect_count}

    @staticmethod
    async def get_interaction_status(db: AsyncSession, note_id: int, user_id: int) -> Dict:
        await NoteInteractionService._get_public_note(db, note_id)
        liked, collected = await note_interaction_repository.get_status(db, note_id, user_id)
        return {"liked": liked, "collected": collected}

    @staticmethod
    async def get_comments(
        db: AsyncSession,
        note_id: int,
        page: int = 1,
        size: int = 20,
    ) -> Dict:
        await NoteInteractionService._get_public_note(db, note_id)
        comments, total, replies_map = await note_interaction_repository.list_comments(db, note_id, page, size)

        items = []
        for comment in comments:
            replies = [
                {
                    "id": reply.id,
                    "content": reply.content,
                    "parent_id": reply.parent_id,
                    "like_count": reply.like_count or 0,
                    "user": NoteInteractionService._user_payload(reply.author),
                    "created_at": reply.created_at.isoformat() if reply.created_at else None,
                }
                for reply in replies_map.get(comment.id, [])
            ]
            items.append({
                "id": comment.id,
                "content": comment.content,
                "parent_id": None,
                "like_count": comment.like_count or 0,
                "user": NoteInteractionService._user_payload(comment.author),
                "replies": replies,
                "created_at": comment.created_at.isoformat() if comment.created_at else None,
            })

        return {
            "items": items,
            "total": total,
            "page": page,
            "per_page": size,
            "last_page": ceil(total / size) if size > 0 else 0,
        }

    @staticmethod
    async def create_comment(
        db: AsyncSession,
        note_id: int,
        user_id: int,
        content: str,
        parent_id: Optional[int] = None,
    ) -> Dict:
        note = await NoteInteractionService._get_public_note(db, note_id)
        content = (content or "").strip()
        if not content:
            raise ValidationError(message="评论内容不能为空")
        if len(content) > 500:
            raise ValidationError(message="评论内容不能超过 500 字")

        if parent_id:
            parent = await note_interaction_repository.get_comment(db, parent_id)
            if not parent or parent.note_id != note_id:
                raise NotFoundError(message="父评论不存在")

        comment = PublicNoteComment(
            note_id=note_id,
            user_id=user_id,
            parent_id=parent_id,
            content=content,
        )
        await note_interaction_repository.add(db, comment)
        # 评论数在数据库端原子自增，并发评论不会互相覆盖
        await note_interaction_repository.bump_note_counter(db, note_id, "comment_count", 1)

        if note.user_id != user_id:
            await notification_service.create_notification(
                db=db,
                user_id=note.user_id,
                title="你的公开笔记有新评论",
                content=f"你的笔记《{note.title}》收到了新的评论",
                notification_type="note_interaction",
                related_id=note.id,
                related_type="learning_note",
                commit=False,
            )

        await db.commit()
        saved = await note_interaction_repository.get_comment_with_author(db, comment.id)
        return {
            "id": saved.id,
            "content": saved.content,
            "parent_id": saved.parent_id,
            "like_count": saved.like_count or 0,
            "user": NoteInteractionService._user_payload(saved.author),
            "created_at": saved.created_at.isoformat() if saved.created_at else None,
        }

    @staticmethod
    async def delete_comment(db: AsyncSession, comment_id: int, user_id: int) -> None:
        comment = await note_interaction_repository.get_comment(db, comment_id)
        if not comment:
            raise NotFoundError(message="评论不存在")
        if comment.user_id != user_id:
            raise AuthorizationError(message="只能删除自己的评论")

        # 评论数原子递减（GREATEST 夹到 0，删到负数不会发生）
        # 顺带省掉一次 LearningNote 的读取：原先只为拿它做减一
        await note_interaction_repository.bump_note_counter(db, comment.note_id, "comment_count", -1)
        await note_interaction_repository.delete_comment(db, comment)
        await db.commit()


note_interaction_service = NoteInteractionService()
