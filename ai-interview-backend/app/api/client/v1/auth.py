import asyncio
from fastapi import APIRouter, Depends, UploadFile, File, Request
from sqlalchemy.ext.asyncio import AsyncSession
from app.infrastructure.database.session import get_db
from app.api.client.deps import get_current_user
from app.schemas.client.auth import (
    UserRegister, RegisterResponse, Login, AuthToken, AccessToken,
    RefreshTokenRequest, LogoutRequest, SendVerificationCode, SendCodeResponse,
    VerifyEmail, SendPasswordResetCode, VerifyPasswordResetCode,
    PasswordResetToken, ResetPassword
)
from app.schemas.client.user import UserProfile
from app.modules.auth.service import client_auth_service
from app.infrastructure.database.settings import get_setting_bool
from app.schemas.response import ApiResponse
from app.models.user import User
from app.shared.utils.file_names import matches_image_signature, safe_uuid_filename
from app.shared.utils.request import get_client_ip
from pydantic import BaseModel
from typing import Optional
import os

router = APIRouter()


@router.post("/register", response_model=AuthToken)
async def register(
    user_data: UserRegister,
    db: AsyncSession = Depends(get_db)
):
    """用户注册（直接注册并登录）"""
    if not await get_setting_bool("register_enabled", True):
        return ApiResponse.failed(message="注册功能已关闭", body_code=403, http_code=403)
    result = await client_auth_service.register_user(
        db, user_data.model_dump()
    )
    return ApiResponse.success(data=result)


@router.post("/guest", response_model=AuthToken)
async def guest_login(db: AsyncSession = Depends(get_db)):
    """游客模式，无需注册即可体验"""
    if not await get_setting_bool("guest_enabled", True):
        return ApiResponse.failed(message="游客模式已关闭", body_code=403, http_code=403)
    result = await client_auth_service.create_guest_user(db)
    return ApiResponse.success(data=result)


@router.post("/send-verification-code", response_model=SendCodeResponse)
async def send_verification_code(
    request: SendVerificationCode,
    db: AsyncSession = Depends(get_db)
):
    """发送验证码"""
    if request.code_type == "registration" and not await get_setting_bool("register_enabled", True):
        return ApiResponse.failed(message="注册功能已关闭", body_code=403, http_code=403)
    result = await client_auth_service.send_verification_code(
        db, request.email, request.code_type
    )
    return ApiResponse.success(data=result)


@router.post("/verify-email", response_model=AuthToken)
async def verify_email(
    request: VerifyEmail,
    db: AsyncSession = Depends(get_db)
):
    """验证邮箱并自动登录"""
    result = await client_auth_service.verify_email_and_login(
        db, request.email, request.code
    )
    return ApiResponse.success(data=result)


@router.post("/login", response_model=AuthToken)
async def login(
    login_data: Login,
    request: Request,
    db: AsyncSession = Depends(get_db)
):
    """用户登录"""
    result = await client_auth_service.login(
        db, login_data.email, login_data.password, login_data.remember_me,
        client_ip=get_client_ip(request),
    )
    return ApiResponse.success(data=result)


@router.post("/refresh", response_model=AccessToken)
async def refresh_token(
    request: RefreshTokenRequest,
    db: AsyncSession = Depends(get_db)
):
    """刷新用户令牌"""
    result = await client_auth_service.refresh_token(db, request.refresh_token)
    return ApiResponse.success(data=result)


@router.post("/logout")
async def logout(
    request: LogoutRequest,
    db: AsyncSession = Depends(get_db)
):
    """用户登出"""
    await client_auth_service.logout(db, request.refresh_token)
    return ApiResponse.success_without_data()


@router.post("/password-reset/send-code")
async def send_password_reset_code(
    request: SendPasswordResetCode,
    db: AsyncSession = Depends(get_db)
):
    """发送密码重置验证码"""
    result = await client_auth_service.send_verification_code(
        db, request.email, "password-reset"
    )
    return ApiResponse.success(data=result)


@router.post("/password-reset/verify-code", response_model=PasswordResetToken)
async def verify_password_reset_code(
    request: VerifyPasswordResetCode,
    db: AsyncSession = Depends(get_db)
):
    """验证密码重置验证码"""
    reset_token = await client_auth_service.verify_password_reset_code(
        db, request.email, request.code
    )
    return ApiResponse.success(data={
        "reset_token": reset_token,
        "expires_in": 900  # 15 minutes
    })


@router.post("/password-reset/reset")
async def reset_password(
    request: ResetPassword,
    db: AsyncSession = Depends(get_db)
):
    """重置密码"""
    await client_auth_service.reset_password(
        db, request.reset_token, request.new_password
    )
    return ApiResponse.success(data={"message": "密码重置成功，请重新登录"})


@router.get("/me", response_model=UserProfile)
async def get_current_user_info(
    current_user: User = Depends(get_current_user)
):
    """获取当前用户信息"""
    return ApiResponse.success(data={
        "id": current_user.id,
        "email": current_user.email,
        "first_name": current_user.first_name,
        "last_name": current_user.last_name,
        "avatar": current_user.avatar,
        "phone": current_user.phone,
        "phone_country_code": current_user.phone_country_code,
        "university": current_user.university,
        "career_goal": current_user.career_goal,
        "contract_types": current_user.contract_types,
        "location": current_user.location,
        "gender": current_user.gender,
        "is_guest": current_user.is_guest,
        "is_verified": current_user.is_verified,
        "email_verified_at": current_user.email_verified_at.isoformat() if current_user.email_verified_at else None,
        "last_active_at": current_user.last_active_at.isoformat() if current_user.last_active_at else None
    })


class ProfileUpdate(BaseModel):
    first_name: Optional[str] = None
    last_name: Optional[str] = None
    phone: Optional[str] = None
    university: Optional[str] = None
    career_goal: Optional[str] = None
    location: Optional[str] = None
    gender: Optional[str] = None


@router.put("/me")
async def update_profile(
    data: ProfileUpdate,
    current_user: User = Depends(get_current_user),
    db: AsyncSession = Depends(get_db)
):
    """更新当前用户资料"""
    update_data = data.model_dump(exclude_unset=True)
    await client_auth_service.update_profile(db, current_user, update_data)
    return ApiResponse.success(data={"message": "资料更新成功"})


AVATAR_DIR = "uploads/avatars"
os.makedirs(AVATAR_DIR, exist_ok=True)


@router.post("/me/avatar")
async def upload_avatar(
    file: UploadFile = File(...),
    current_user: User = Depends(get_current_user),
    db: AsyncSession = Depends(get_db)
):
    """上传用户头像"""
    allowed_types = {
        "image/jpeg": "jpg",
        "image/png": "png",
        "image/webp": "webp",
        "image/gif": "gif",
    }
    if file.content_type not in allowed_types:
        return ApiResponse.failed(message="仅支持 jpg/png/webp/gif 图片", body_code=1001)

    content = await file.read()
    if len(content) > 5 * 1024 * 1024:
        return ApiResponse.failed(message="文件大小不能超过5MB", body_code=1001)
    if not matches_image_signature(content, file.content_type):
        return ApiResponse.failed(message="图片文件内容无效", body_code=1001)

    _, storage_name = safe_uuid_filename(
        file.filename or "",
        set(allowed_types.values()),
        allowed_types[file.content_type],
    )
    ext = allowed_types[file.content_type]
    filename = f"{current_user.id}_{storage_name.rsplit('.', 1)[0]}.{ext}"
    filepath = os.path.join(AVATAR_DIR, filename)

    with open(filepath, "wb") as f:
        f.write(content)

    avatar_url = f"/uploads/avatars/{filename}"
    await client_auth_service.set_avatar(db, current_user, avatar_url)
    return ApiResponse.success(data={"avatar": avatar_url})


class ChangePassword(BaseModel):
    old_password: str
    new_password: str


class DeleteAccountRequest(BaseModel):
    password: Optional[str] = None


@router.delete("/me")
async def delete_account(
    data: DeleteAccountRequest = DeleteAccountRequest(),
    current_user: User = Depends(get_current_user),
    db: AsyncSession = Depends(get_db),
):
    """注销当前账号并删除账号关联数据。"""
    result = await client_auth_service.delete_account(db, current_user, data.password)
    return ApiResponse.success(data=result)


@router.post("/me/change-password")
async def change_password(
    data: ChangePassword,
    current_user: User = Depends(get_current_user),
    db: AsyncSession = Depends(get_db)
):
    """修改用户密码"""
    if len(data.new_password) < 6:
        return ApiResponse.error(message="新密码至少6位")

    if not await client_auth_service.change_password(db, current_user, data.old_password, data.new_password):
        return ApiResponse.error(message="当前密码不正确")
    return ApiResponse.success(data={"message": "密码修改成功"})
