from fastapi import APIRouter, Depends
from sqlalchemy.ext.asyncio import AsyncSession

from app.api.backoffice.deps import require_superadmin
from app.shared.audit import log_audit, stage_audit
from app.infrastructure.database.session import get_db
from app.models.admin import Admin
from app.schemas.response import ApiResponse
from app.modules.interview.service import interview_service

router = APIRouter()


@router.get("")
async def list_interviews(
    page: int = 1,
    per_page: int = 20,
    status: str = None,
    db: AsyncSession = Depends(get_db),
    current_admin: Admin = Depends(require_superadmin),
):
    """List interview records for backoffice."""
    data = await interview_service.list_interviews_admin(db, page, per_page, status)
    await log_audit(db, current_admin.id, "list", "interview")
    return ApiResponse.success(data=data)


@router.get("/{interview_id}")
async def get_interview_detail(
    interview_id: int,
    db: AsyncSession = Depends(get_db),
    current_admin: Admin = Depends(require_superadmin),
):
    """Get an interview with its messages and report."""
    data = await interview_service.get_interview_admin_detail(db, interview_id)
    if data is None:
        return ApiResponse.failed(message="面试记录不存在", body_code=404, http_code=404)
    await log_audit(db, current_admin.id, "view", "interview", interview_id)
    return ApiResponse.success(data=data)


@router.delete("/{interview_id}")
async def delete_interview(
    interview_id: int,
    db: AsyncSession = Depends(get_db),
    current_admin: Admin = Depends(require_superadmin)
):
    """管理员删除面试记录"""
    stage_audit(db, current_admin.id, "delete", "interview", interview_id)
    result = await interview_service.delete_interview_admin(db, interview_id)
    return ApiResponse.success(data=result)
