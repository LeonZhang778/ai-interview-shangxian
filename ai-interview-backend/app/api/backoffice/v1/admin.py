from fastapi import APIRouter, Depends, status
from sqlalchemy.ext.asyncio import AsyncSession
from app.infrastructure.database.session import get_db, transaction
from app.schemas.backoffice.admin import AdminCreate, AdminResponse, AdminUpdate, AdminChangePassword, ResetPassword
from app.modules.backoffice.admin import admin_service
from app.api.backoffice.deps import get_current_admin, require_superadmin
from app.shared.audit import log_audit, stage_audit
from app.models.admin import Admin
from app.schemas.response import ApiResponse
from app.schemas.paginator import Paginator
from typing import List
from app.shared.exceptions.http import APIException


router = APIRouter()


@router.post("", response_model=AdminResponse)
async def create_admin(
    admin_data: AdminCreate,
    db: AsyncSession = Depends(get_db),
    current_admin: Admin = Depends(require_superadmin)
):
    """Create new admin (superadmin only)"""
    async with transaction(db):
        result = await admin_service.create_admin(db, admin_data)
        stage_audit(db, current_admin.id, "create", "admin", result.id)
        return ApiResponse.success(data=result)


@router.get("", response_model=List[AdminResponse])
async def list_admins(
    page: int = 1,
    per_page: int = 10,
    email: str = None,
    sort_by: str = None,
    sort_order: str = "desc",
    db: AsyncSession = Depends(get_db),
    current_admin: Admin = Depends(require_superadmin)
):
    """Get all admin list (superadmin only)

    Args:
        page: Page number, starting from 1
        per_page: Number of items per page
        email: Optional email filter
        sort_by: Sort field, supports email or created_at
        sort_order: Sort direction, asc or desc
    """
    query = await admin_service.get_admins_query(db, email=email, sort_by=sort_by, sort_order=sort_order)

    paginator = Paginator(query, db)
    result = await paginator.paginate(page, per_page)
    result = result.map(AdminResponse)
        
    await log_audit(db, current_admin.id, "list", "admin")
    return result.response()


@router.get("/{admin_id}", response_model=AdminResponse)
async def get_admin(
    admin_id: int,
    db: AsyncSession = Depends(get_db),
    current_admin: Admin = Depends(get_current_admin)
):
    """Get admin details (superadmin or the admin themselves)"""
    # Verify permissions: superadmin can view any admin, regular admin can only view themselves
    if not current_admin.role == "superadmin" and current_admin.id != admin_id:
        raise APIException(
            status_code=403,
            message="Not enough permissions"
        )
    
    result = await admin_service.get_admin(db, admin_id)
    if not result:
        raise APIException(
            status_code=status.HTTP_404_NOT_FOUND,
            message="Admin not found"
        )
    
    await log_audit(db, current_admin.id, "view", "admin", admin_id)
    return ApiResponse.success(data=result)


@router.put("/{admin_id}", response_model=AdminResponse)
async def update_admin(
    admin_id: int,
    admin_data: AdminUpdate,
    db: AsyncSession = Depends(get_db),
    current_admin: Admin = Depends(get_current_admin)
):
    """Update admin information (superadmin or the admin themselves)"""
    # Verify permissions: superadmin can update any admin, regular admin can only update themselves
    if not current_admin.role == "superadmin" and current_admin.id != admin_id:
        raise APIException(
            status_code=403,
            message="Not enough permissions"
        )
    
    fields = admin_data.model_fields_set
    if "password" in fields:
        raise APIException(status_code=403, message="请使用专用修改密码或重置密码接口")
    if current_admin.role != "superadmin" and fields - {"email", "first_name", "last_name"}:
        raise APIException(status_code=403, message="无权修改角色或启用状态")

    async with transaction(db):
        result = await admin_service.update_admin(db, admin_id, admin_data.model_dump(exclude_unset=True))
        if not result:
            raise APIException(
                status_code=status.HTTP_404_NOT_FOUND,
                message="Admin not found"
            )
        
        stage_audit(db, current_admin.id, "update", "admin", admin_id)
        return ApiResponse.success(data={"message": "管理员信息更新成功"})


@router.delete("/{admin_id}")
async def delete_admin(
    admin_id: int,
    db: AsyncSession = Depends(get_db),
    current_admin: Admin = Depends(require_superadmin)
):
    """Delete admin (superadmin only)"""
    # Cannot delete yourself
    if current_admin.id == admin_id:
        raise APIException(
            status_code=status.HTTP_400_BAD_REQUEST,
            message="Cannot delete yourself"
        )
    
    async with transaction(db):
        result = await admin_service.delete_admin(db, admin_id)
        if not result:
            raise APIException(
                status_code=status.HTTP_404_NOT_FOUND,
                message="Admin not found"
            )
        
        stage_audit(db, current_admin.id, "delete", "admin", admin_id)
        return ApiResponse.success(data={"message": "管理员删除成功"})


@router.post("/{admin_id}/change-password")
async def change_password(
    admin_id: int,
    password_data: AdminChangePassword,
    db: AsyncSession = Depends(get_db),
    current_admin: Admin = Depends(get_current_admin)
):
    """Change admin password (admin themselves only)"""
    # Can only change your own password
    if current_admin.id != admin_id:
        raise APIException(
            status_code=status.HTTP_403_FORBIDDEN,
            message="Can only change your own password"
        )
    
    async with transaction(db):
        result = await admin_service.change_password(
            db, 
            admin_id, 
            password_data.current_password, 
            password_data.new_password
        )
        
        if not result:
            raise APIException(status_code=404, message="Admin not found")
        stage_audit(db, current_admin.id, "change_password", "admin", admin_id)
        return ApiResponse.success(data={"message": "密码修改成功"})


@router.post("/{admin_id}/reset-password")
async def reset_password(
    admin_id: int,
    password_data: ResetPassword,
    db: AsyncSession = Depends(get_db),
    current_admin: Admin = Depends(require_superadmin)
):
    """Reset admin password (superadmin only)."""
    async with transaction(db):
        result = await admin_service.reset_password(
            db, 
            admin_id, 
            password_data.password
        )
        if not result:
            raise APIException(status_code=status.HTTP_404_NOT_FOUND, message="Admin not found")
        
        stage_audit(db, current_admin.id, "reset_password", "admin", admin_id)
        return ApiResponse.success(data={"message": "密码重置成功"})
