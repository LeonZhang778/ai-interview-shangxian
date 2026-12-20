from fastapi import APIRouter, Depends, Request
from sqlalchemy.ext.asyncio import AsyncSession
from app.infrastructure.database.session import get_db
from app.api.backoffice.deps import get_current_admin
from app.schemas.backoffice.auth import Token, Login, RefreshToken, Logout, AdminInfo
from app.modules.backoffice.auth import backoffice_auth_service
from app.schemas.response import ApiResponse
from app.models.admin import Admin
from app.shared.utils.request import get_client_ip

router = APIRouter()


@router.post("/login", response_model=Token)
async def login(
    login_data: Login,
    request: Request,
    db: AsyncSession = Depends(get_db)
):
    """管理员登录"""
    client_ip = get_client_ip(request)
    result = await backoffice_auth_service.login(
        db, login_data.email, login_data.password, client_ip=client_ip
    )
    return ApiResponse.success(data=result)


@router.post("/refresh", response_model=Token)
async def refresh(
    request: RefreshToken,
    db: AsyncSession = Depends(get_db)
):
    """刷新管理员token"""
    result = await backoffice_auth_service.refresh_token(db, request.refresh_token)
    return ApiResponse.success(data=result)


@router.post("/logout")
async def logout(
    request: Logout,
    db: AsyncSession = Depends(get_db),
):
    """管理员登出"""
    await backoffice_auth_service.logout(db, request.refresh_token)
    return ApiResponse.success(data={"message": "退出登录成功"})


@router.get("/me", response_model=AdminInfo)
async def get_current_admin_info(
    current_admin: Admin = Depends(get_current_admin)
):
    """获取当前管理员信息"""
    return ApiResponse.success(data=AdminInfo.model_validate(current_admin))
