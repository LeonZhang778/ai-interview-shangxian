from fastapi import APIRouter, Depends, Query
from sqlalchemy.ext.asyncio import AsyncSession
from app.infrastructure.database.session import get_db
from app.modules.announcement.service import announcement_service
from app.schemas.response import ApiResponse

router = APIRouter()

@router.get("")
async def get_announcements(page: int = Query(1, ge=1), size: int = Query(20, ge=1, le=50), db: AsyncSession = Depends(get_db)):
    return ApiResponse.success(data=await announcement_service.list_public(db, page=page, size=size))

@router.get("/latest")
async def get_latest_announcement(db: AsyncSession = Depends(get_db)):
    return ApiResponse.success(data=await announcement_service.latest_public(db))

@router.get("/{announcement_id}")
async def get_announcement_detail(announcement_id: int, db: AsyncSession = Depends(get_db)):
    data = await announcement_service.get_public(db, announcement_id)
    if data is None:
        return ApiResponse.failed(message="公告不存在", body_code=404, http_code=404)
    return ApiResponse.success(data=data)
