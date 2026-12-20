from typing import Optional
from fastapi import APIRouter, Depends, Query
from sqlalchemy.ext.asyncio import AsyncSession
from app.api.backoffice.deps import get_current_admin
from app.shared.audit import log_audit, stage_audit
from app.infrastructure.database.session import get_db
from app.models.admin import Admin
from app.modules.feedback.service import feedback_service
from app.schemas.response import ApiResponse

router = APIRouter()

@router.get("")
async def list_feedbacks(page: int = Query(1, ge=1), per_page: int = Query(20, ge=1, le=100), status: Optional[str] = Query(None), feedback_type: Optional[str] = Query(None), db: AsyncSession = Depends(get_db), current_admin: Admin = Depends(get_current_admin)):
    data = await feedback_service.list_admin(db, page=page, per_page=per_page, status=status, feedback_type=feedback_type)
    await log_audit(db, current_admin.id, "list", "feedback")
    return ApiResponse.success(data=data)

@router.get("/stats")
async def feedback_stats(db: AsyncSession = Depends(get_db), current_admin: Admin = Depends(get_current_admin)):
    return ApiResponse.success(data=await feedback_service.stats(db))

@router.put("/{feedback_id}/status")
async def update_feedback_status(feedback_id: int, status: str, db: AsyncSession = Depends(get_db), current_admin: Admin = Depends(get_current_admin)):
    stage_audit(db, current_admin.id, "update_status", "feedback", feedback_id)
    data = await feedback_service.update_status(db, feedback_id, status)
    if data is None:
        return ApiResponse.failed(message="反馈不存在", body_code=404, http_code=404)
    return ApiResponse.success(data=data)

@router.put("/{feedback_id}/reply")
async def reply_feedback(feedback_id: int, admin_reply: str, db: AsyncSession = Depends(get_db), current_admin: Admin = Depends(get_current_admin)):
    stage_audit(db, current_admin.id, "reply", "feedback", feedback_id)
    data = await feedback_service.reply(db, feedback_id, admin_reply)
    if data is None:
        return ApiResponse.failed(message="反馈不存在", body_code=404, http_code=404)
    return ApiResponse.success(data=data)
