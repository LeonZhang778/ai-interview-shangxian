from datetime import datetime, timedelta, timezone
from typing import Any

from sqlalchemy.ext.asyncio import AsyncSession

from app.modules.user.repository import user_repository
from app.shared.audit import log_audit


class UserService:
    async def list_users(
        self, db: AsyncSession, *, page: int, per_page: int, keyword: str | None
    ) -> dict[str, Any]:
        users, total = await user_repository.list_users(
            db, page=page, per_page=per_page, keyword=keyword
        )
        items = [
            {
                "id": user.id,
                "email": user.email,
                "first_name": user.first_name,
                "last_name": user.last_name,
                "is_active": user.is_active,
                "is_verified": user.is_verified,
                "created_at": user.created_at.isoformat() if user.created_at else None,
            }
            for user in users
        ]
        return {"items": items, "total": total, "page": page, "per_page": per_page}

    async def get_platform_stats(self, db: AsyncSession) -> dict[str, int]:
        return await user_repository.get_platform_stats(db)

    async def toggle_active(
        self, db: AsyncSession, *, admin_id: int, user_id: int
    ) -> bool | None:
        user = await user_repository.get_by_id(db, user_id)
        if user is None:
            return None

        user.is_active = not user.is_active
        action = "enable" if user.is_active else "disable"
        await log_audit(db, admin_id, action, "user", user_id)
        return user.is_active

    async def cleanup_guest_users(
        self, db: AsyncSession, *, admin_id: int, days: int
    ) -> dict[str, Any]:
        cutoff = datetime.now(timezone.utc) - timedelta(days=days)
        count = await user_repository.count_inactive_guests(db, cutoff)
        if count == 0:
            return {"deleted": 0, "message": "没有需要清理的游客用户"}

        user_ids = await user_repository.list_inactive_guest_ids(db, cutoff)
        if user_ids:
            await user_repository.delete_guest_users(db, user_ids)

        await log_audit(
            db,
            admin_id,
            "cleanup",
            "guest_users",
            None,
            f"清理 {count} 个超过 {days} 天未活跃的游客用户",
        )
        return {"deleted": count}


user_service = UserService()
