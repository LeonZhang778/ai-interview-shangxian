from datetime import datetime, timezone
from typing import Any

from sqlalchemy.ext.asyncio import AsyncSession

from app.models.announcement import Announcement
from app.modules.announcement.repository import announcement_repository
from app.shared.audit import log_audit


def serialize_announcement(item: Announcement, *, admin: bool = False) -> dict[str, Any]:
    data = {
        "id": item.id, "title": item.title, "content": item.content,
        "type": item.announcement_type, "level": item.level or "P1",
        "is_pinned": item.is_pinned,
        "published_at": item.published_at.isoformat() if item.published_at else (item.created_at.isoformat() if item.created_at else None),
    }
    if admin:
        data.update({
            "is_active": item.is_active,
            "expired_at": item.expired_at.isoformat() if item.expired_at else None,
            "created_by": item.created_by,
            "created_at": item.created_at.isoformat() if item.created_at else None,
            "updated_at": item.updated_at.isoformat() if item.updated_at else None,
        })
    return data


class AnnouncementService:
    async def list_admin(self, db: AsyncSession, *, page: int, per_page: int, announcement_type: str | None, is_active: bool | None):
        rows, total = await announcement_repository.list_admin(db, page=page, per_page=per_page, announcement_type=announcement_type, is_active=is_active)
        return {"items": [serialize_announcement(row, admin=True) for row in rows], "total": total, "page": page, "per_page": per_page}

    async def list_public(self, db: AsyncSession, *, page: int, size: int):
        rows, total = await announcement_repository.list_public(db, now=datetime.now(timezone.utc), page=page, size=size)
        return {"items": [serialize_announcement(row) for row in rows], "total": total, "page": page, "per_page": size}

    async def latest_public(self, db: AsyncSession):
        row = await announcement_repository.latest_public(db, datetime.now(timezone.utc))
        return serialize_announcement(row) if row else None

    async def get_public(self, db: AsyncSession, announcement_id: int):
        row = await announcement_repository.get_public(db, announcement_id, datetime.now(timezone.utc))
        if not row:
            return None
        data = serialize_announcement(row)
        data["created_at"] = row.created_at.isoformat() if row.created_at else None
        return data

    async def create(self, db: AsyncSession, *, admin_id: int, title: str, content: str, announcement_type: str, level: str, is_pinned: bool, published_at: str | None, expired_at: str | None):
        row = Announcement(title=title, content=content, announcement_type=announcement_type, level=level, is_pinned=is_pinned, is_active=True, published_at=datetime.fromisoformat(published_at) if published_at else datetime.now(timezone.utc), expired_at=datetime.fromisoformat(expired_at) if expired_at else None, created_by=admin_id)
        await announcement_repository.create(db, row)
        await log_audit(db, admin_id, "create", "announcement", row.id)
        return {"id": row.id, "title": row.title, "is_active": row.is_active}

    async def update(self, db: AsyncSession, *, admin_id: int, announcement_id: int, values: dict[str, Any]):
        row = await announcement_repository.get_by_id(db, announcement_id)
        if not row:
            return None
        for key in ("title", "content", "announcement_type", "level", "is_pinned"):
            if values.get(key) is not None:
                setattr(row, key, values[key])
        for key in ("published_at", "expired_at"):
            if values.get(key) is not None:
                setattr(row, key, datetime.fromisoformat(values[key]) if values[key] else None)
        await announcement_repository.save(db, row)
        await log_audit(db, admin_id, "update", "announcement", announcement_id)
        return {"id": row.id, "title": row.title, "is_active": row.is_active}

    async def delete(self, db: AsyncSession, *, admin_id: int, announcement_id: int) -> bool:
        row = await announcement_repository.get_by_id(db, announcement_id)
        if not row:
            return False
        await announcement_repository.delete(db, row)
        await log_audit(db, admin_id, "delete", "announcement", announcement_id)
        return True

    async def toggle_pin(self, db: AsyncSession, *, admin_id: int, announcement_id: int):
        row = await announcement_repository.get_by_id(db, announcement_id)
        if not row:
            return None
        row.is_pinned = not row.is_pinned
        await announcement_repository.save(db, row)
        await log_audit(db, admin_id, "update", "announcement", announcement_id, f"{'置顶' if row.is_pinned else '取消置顶'}公告")
        return {"is_pinned": row.is_pinned}

    async def set_status(self, db: AsyncSession, *, admin_id: int, announcement_id: int, is_active: bool):
        row = await announcement_repository.get_by_id(db, announcement_id)
        if not row:
            return None
        row.is_active = is_active
        await announcement_repository.save(db, row)
        await log_audit(db, admin_id, "update", "announcement", announcement_id, f"{'上线' if is_active else '下线'}公告")
        return {"is_active": row.is_active}


announcement_service = AnnouncementService()
