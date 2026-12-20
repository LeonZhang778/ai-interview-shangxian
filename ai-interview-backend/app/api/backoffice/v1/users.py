from fastapi import APIRouter, Depends, Query
from sqlalchemy.ext.asyncio import AsyncSession

from app.api.backoffice.deps import get_current_admin, require_superadmin
from app.shared.audit import log_audit
from app.infrastructure.database.session import get_db
from app.models.admin import Admin
from app.modules.user.service import user_service
from app.schemas.response import ApiResponse

router = APIRouter()


@router.get("")
async def list_users(
    page: int = 1,
    per_page: int = 20,
    keyword: str = None,
    db: AsyncSession = Depends(get_db),
    current_admin: Admin = Depends(require_superadmin),
):
    """获取用户列表"""
    data = await user_service.list_users(db, page=page, per_page=per_page, keyword=keyword)
    await log_audit(db, current_admin.id, "list", "user")
    return ApiResponse.success(data=data)


@router.put("/{user_id}/toggle-active")
async def toggle_user_active(
    user_id: int,
    db: AsyncSession = Depends(get_db),
    current_admin: Admin = Depends(require_superadmin),
):
    """启用/禁用用户"""
    is_active = await user_service.toggle_active(db, admin_id=current_admin.id, user_id=user_id)
    if is_active is None:
        return ApiResponse.failed(message="用户不存在", body_code=404, http_code=404)
    return ApiResponse.success(data={"is_active": is_active})


@router.get("/stats")
async def get_stats(
    db: AsyncSession = Depends(get_db),
    current_admin: Admin = Depends(get_current_admin),
):
    """获取平台统计数据"""
    return ApiResponse.success(data=await user_service.get_platform_stats(db))


@router.delete("/guests/cleanup")
async def cleanup_guest_users(
    days: int = Query(30, ge=7, le=365, description="清理多少天未活跃的游客"),
    db: AsyncSession = Depends(get_db),
    current_admin: Admin = Depends(require_superadmin),
):
    """清理长期未活跃的游客用户"""
    data = await user_service.cleanup_guest_users(db, admin_id=current_admin.id, days=days)
    return ApiResponse.success(data=data)
