from fastapi import APIRouter, Depends, Query
from sqlalchemy.ext.asyncio import AsyncSession

from app.api.backoffice.deps import get_current_admin
from app.infrastructure.database.session import get_db
from app.models.admin import Admin
from app.models.interview import Interview
from app.models.page_view import PageView
from app.models.user import User
from app.modules.backoffice import analytics as analytics_service
from app.schemas.response import ApiResponse

router = APIRouter()


@router.get("/overview")
async def overview(
    db: AsyncSession = Depends(get_db),
    current_admin: Admin = Depends(get_current_admin),
):
    return ApiResponse.success(data=await analytics_service.get_overview(db))


@router.get("/user-trend")
async def user_trend(
    days: int = Query(30, ge=1, le=365),
    db: AsyncSession = Depends(get_db),
    current_admin: Admin = Depends(get_current_admin),
):
    return ApiResponse.success(data=await analytics_service.get_daily_trend(db, User.created_at, days))


@router.get("/interview-trend")
async def interview_trend(
    days: int = Query(30, ge=1, le=365),
    db: AsyncSession = Depends(get_db),
    current_admin: Admin = Depends(get_current_admin),
):
    return ApiResponse.success(data=await analytics_service.get_daily_trend(db, Interview.created_at, days))


@router.get("/pageview-trend")
async def pageview_trend(
    days: int = Query(30, ge=1, le=365),
    db: AsyncSession = Depends(get_db),
    current_admin: Admin = Depends(get_current_admin),
):
    """Daily pageview trend (PV)."""
    return ApiResponse.success(data=await analytics_service.get_daily_trend(db, PageView.created_at, days))


@router.get("/geo-distribution")
async def geo_distribution(
    db: AsyncSession = Depends(get_db),
    current_admin: Admin = Depends(get_current_admin),
):
    return ApiResponse.success(data=await analytics_service.get_geo_distribution(db))


@router.get("/active-users")
async def active_users(
    db: AsyncSession = Depends(get_db),
    current_admin: Admin = Depends(get_current_admin),
):
    return ApiResponse.success(data=await analytics_service.get_active_users(db))


@router.get("/pv-trend")
async def pv_trend(
    days: int = Query(30, ge=1, le=365),
    db: AsyncSession = Depends(get_db),
    current_admin: Admin = Depends(get_current_admin),
):
    """Daily pageview trend."""
    return ApiResponse.success(data=await analytics_service.get_daily_trend(db, PageView.created_at, days))
