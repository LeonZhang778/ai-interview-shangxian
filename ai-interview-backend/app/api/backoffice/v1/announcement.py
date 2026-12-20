from typing import Optional
from fastapi import APIRouter, Depends, Query
from sqlalchemy.ext.asyncio import AsyncSession
from app.api.backoffice.deps import get_current_admin
from app.infrastructure.database.session import get_db
from app.models.admin import Admin
from app.modules.announcement.service import announcement_service
from app.schemas.response import ApiResponse

router = APIRouter()

@router.get("")
async def list_announcements(page: int = Query(1, ge=1), per_page: int = Query(20, ge=1, le=100), announcement_type: Optional[str] = Query(None), is_active: Optional[bool] = Query(None), db: AsyncSession = Depends(get_db), current_admin: Admin = Depends(get_current_admin)):
    return ApiResponse.success(data=await announcement_service.list_admin(db, page=page, per_page=per_page, announcement_type=announcement_type, is_active=is_active))

@router.post("")
async def create_announcement(title: str, content: str, announcement_type: str = "info", level: str = "P1", is_pinned: bool = False, published_at: Optional[str] = None, expired_at: Optional[str] = None, db: AsyncSession = Depends(get_db), current_admin: Admin = Depends(get_current_admin)):
    data = await announcement_service.create(db, admin_id=current_admin.id, title=title, content=content, announcement_type=announcement_type, level=level, is_pinned=is_pinned, published_at=published_at, expired_at=expired_at)
    return ApiResponse.success(data=data)

@router.put("/{announcement_id}")
async def update_announcement(announcement_id: int, title: Optional[str] = None, content: Optional[str] = None, announcement_type: Optional[str] = None, level: Optional[str] = None, is_pinned: Optional[bool] = None, published_at: Optional[str] = None, expired_at: Optional[str] = None, db: AsyncSession = Depends(get_db), current_admin: Admin = Depends(get_current_admin)):
    values = {"title": title, "content": content, "announcement_type": announcement_type, "level": level, "is_pinned": is_pinned, "published_at": published_at, "expired_at": expired_at}
    data = await announcement_service.update(db, admin_id=current_admin.id, announcement_id=announcement_id, values=values)
    if data is None:
        return ApiResponse.failed(message="公告不存在", body_code=404, http_code=404)
    return ApiResponse.success(data=data)

@router.delete("/{announcement_id}")
async def delete_announcement(announcement_id: int, db: AsyncSession = Depends(get_db), current_admin: Admin = Depends(get_current_admin)):
    if not await announcement_service.delete(db, admin_id=current_admin.id, announcement_id=announcement_id):
        return ApiResponse.failed(message="公告不存在", body_code=404, http_code=404)
    return ApiResponse.success(message="删除成功")

@router.put("/{announcement_id}/pin")
async def toggle_pin(announcement_id: int, db: AsyncSession = Depends(get_db), current_admin: Admin = Depends(get_current_admin)):
    data = await announcement_service.toggle_pin(db, admin_id=current_admin.id, announcement_id=announcement_id)
    if data is None:
        return ApiResponse.failed(message="公告不存在", body_code=404, http_code=404)
    return ApiResponse.success(data=data)

@router.put("/{announcement_id}/status")
async def toggle_status(announcement_id: int, is_active: bool, db: AsyncSession = Depends(get_db), current_admin: Admin = Depends(get_current_admin)):
    data = await announcement_service.set_status(db, admin_id=current_admin.id, announcement_id=announcement_id, is_active=is_active)
    if data is None:
        return ApiResponse.failed(message="公告不存在", body_code=404, http_code=404)
    return ApiResponse.success(data=data)
