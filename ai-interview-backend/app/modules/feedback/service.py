from datetime import datetime, timezone

from sqlalchemy.ext.asyncio import AsyncSession

from app.models.feedback import Feedback
from app.modules.feedback.repository import feedback_repository


def serialize_feedback(item: Feedback, *, admin: bool = False) -> dict:
    data = {
        "id": item.id, "content": item.content, "feedback_type": item.feedback_type,
        "contact": item.contact, "page_url": item.page_url, "screenshot_url": item.screenshot_url,
        "status": item.status, "admin_reply": item.admin_reply,
        "resolved_at": item.resolved_at.isoformat() if item.resolved_at else None,
        "created_at": item.created_at.isoformat() if item.created_at else None,
    }
    if admin:
        data["user_id"] = item.user_id
    return data


class FeedbackService:
    async def submit(self, db: AsyncSession, *, user_id: int | None, content: str, feedback_type: str, contact: str | None, page_url: str | None, screenshot_url: str | None) -> int:
        item = Feedback(user_id=user_id, content=content, feedback_type=feedback_type, contact=contact, page_url=page_url, screenshot_url=screenshot_url, status="pending")
        await feedback_repository.create(db, item)
        await db.commit()
        return item.id

    async def list_user(self, db: AsyncSession, *, user_id: int, page: int, per_page: int) -> dict:
        rows, total = await feedback_repository.list_for_user(db, user_id=user_id, page=page, per_page=per_page)
        return {"items": [serialize_feedback(row) for row in rows], "total": total, "page": page, "per_page": per_page}

    async def list_admin(self, db: AsyncSession, *, page: int, per_page: int, status: str | None, feedback_type: str | None) -> dict:
        rows, total = await feedback_repository.list_admin(db, page=page, per_page=per_page, status=status, feedback_type=feedback_type)
        return {"items": [serialize_feedback(row, admin=True) for row in rows], "total": total, "page": page, "per_page": per_page}

    async def stats(self, db: AsyncSession) -> dict[str, int]:
        stats = await feedback_repository.get_stats(db)
        result = {key: stats.get(key, 0) for key in ("pending", "processing", "resolved", "ignored")}
        result["total"] = sum(stats.values())
        return result

    async def update_status(self, db: AsyncSession, feedback_id: int, status: str) -> dict | None:
        item = await feedback_repository.get_by_id(db, feedback_id)
        if not item:
            return None
        item.status = status
        if status == "resolved":
            item.resolved_at = datetime.now(timezone.utc)
        await feedback_repository.save(db, item)
        await db.commit()
        return {"id": item.id, "status": item.status}

    async def reply(self, db: AsyncSession, feedback_id: int, admin_reply: str) -> dict | None:
        item = await feedback_repository.get_by_id(db, feedback_id)
        if not item:
            return None
        item.admin_reply = admin_reply
        item.status = "resolved"
        item.resolved_at = datetime.now(timezone.utc)
        await feedback_repository.save(db, item)
        await db.commit()
        return {"id": item.id}


feedback_service = FeedbackService()
