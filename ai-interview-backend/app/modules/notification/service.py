import logging
from typing import Dict, Optional
from datetime import datetime, UTC
from sqlalchemy.ext.asyncio import AsyncSession
from app.models.notification import Notification
from app.modules.notification.repository import notification_repository

logger = logging.getLogger(__name__)


class NotificationService:

    @staticmethod
    async def create_notification(
        db: AsyncSession,
        user_id: int,
        title: str,
        content: Optional[str] = None,
        notification_type: str = "system",
        related_id: Optional[int] = None,
        related_type: Optional[str] = None,
        commit: bool = True,
    ) -> None:
        """创建通知"""
        try:
            notification = Notification(
                user_id=user_id,
                title=title,
                content=content,
                notification_type=notification_type,
                related_id=related_id,
                related_type=related_type,
            )
            await notification_repository.add(db, notification)
            if commit:
                await db.commit()
        except Exception as e:
            logger.warning(f"Failed to create notification: {e}")
            await db.rollback()

    @staticmethod
    async def enqueue_notification(
        db: AsyncSession,
        user_id: int,
        title: str,
        content: Optional[str] = None,
        notification_type: str = "system",
        related_id: Optional[int] = None,
        related_type: Optional[str] = None,
    ) -> None:
        """投递非事务依赖通知；队列不可用时退回同步创建。"""
        try:
            from app.modules.notification.tasks import create_notification_task
            create_notification_task.delay(
                user_id=user_id,
                title=title,
                content=content,
                notification_type=notification_type,
                related_id=related_id,
                related_type=related_type,
            )
        except Exception as e:
            logger.warning(f"Failed to enqueue notification, fallback to sync create: {e}")
            await NotificationService.create_notification(
                db=db,
                user_id=user_id,
                title=title,
                content=content,
                notification_type=notification_type,
                related_id=related_id,
                related_type=related_type,
                commit=True,
            )

    @staticmethod
    async def get_notifications(
        db: AsyncSession,
        user_id: int,
        page: int = 1,
        size: int = 20,
    ) -> Dict:
        """获取通知列表"""
        notifications, total = await notification_repository.list_for_user(db, user_id, page, size)

        items = [
            {
                "id": n.id,
                "title": n.title,
                "content": n.content,
                "type": n.notification_type,
                "related_id": n.related_id,
                "related_type": n.related_type,
                "is_read": n.is_read,
                "created_at": n.created_at.isoformat() if n.created_at else None,
            }
            for n in notifications
        ]

        return {"items": items, "total": total, "page": page, "size": size}

    @staticmethod
    async def get_unread_count(db: AsyncSession, user_id: int) -> int:
        """获取未读通知数量"""
        return await notification_repository.count_unread(db, user_id)

    @staticmethod
    async def mark_read(db: AsyncSession, user_id: int, notification_id: int) -> None:
        """标记单条通知已读"""
        notification = await notification_repository.get_by_id(db, notification_id)
        if notification and notification.user_id == user_id and not notification.is_read:
            notification.is_read = True
            notification.read_at = datetime.now(UTC)
            await db.commit()

    @staticmethod
    async def mark_all_read(db: AsyncSession, user_id: int) -> int:
        """标记所有通知已读"""
        updated = await notification_repository.mark_all_read(db, user_id, datetime.now(UTC))
        if updated:
            await db.commit()
        return updated

    @staticmethod
    async def delete_notification(db: AsyncSession, user_id: int, notification_id: int) -> None:
        """删除通知"""
        notification = await notification_repository.get_by_id(db, notification_id)
        if notification and notification.user_id == user_id:
            await notification_repository.delete(db, notification)
            await db.commit()


notification_service = NotificationService()
