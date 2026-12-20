import asyncio
from typing import Optional, Dict
from sqlalchemy.ext.asyncio import AsyncSession

from datetime import datetime, timedelta, UTC
from app.models.user import User
from app.models.token import Token
from app.core.security import AuthBase
from app.core.config import settings
from app.infrastructure.database.session import transaction
from app.shared.exceptions.http import APIException
from app.modules.auth.redis_verification import redis_verification_service
from app.modules.auth.repository import auth_repository
from app.modules.auth.login_guard import client_login_guard
from app.modules.notification.email_tasks import (
    send_verification_email_task,
    dispatch_email_task,
)
from app.modules.auth.account_deletion import delete_user_account
import re
import uuid


class ClientAuthService(AuthBase):
    @staticmethod
    def validate_password(password: str) -> bool:
        """验证密码强度"""
        if len(password) < 8:
            raise APIException(status_code=400, message="密码至少8个字符")

        if not re.search(r'[A-Za-z]', password):
            raise APIException(status_code=400, message="密码必须包含至少一个字母")

        if not re.search(r'\d', password):
            raise APIException(status_code=400, message="密码必须包含至少一个数字")

        if not re.search(r'[!@#$%^&*(),.?":{}|<>]', password):
            raise APIException(status_code=400, message="密码必须包含至少一个特殊字符")

        return True

    @staticmethod
    async def create_guest_user(db: AsyncSession) -> Dict:
        """创建游客用户，无需注册即可使用"""
        async with transaction(db):
            guest_id = uuid.uuid4().hex[:8]
            email = f"guest_{guest_id}@guest.local"
            random_password = uuid.uuid4().hex

            user = User(
                email=email,
                hashed_password=await asyncio.to_thread(User.get_password_hash, random_password),
                first_name="游客",
                last_name="",
                is_guest=True,
                is_active=True,
                is_verified=False,
            )
            await auth_repository.add_user(db, user)

            access_token = AuthBase.create_access_token(
                str(user.id),
                scope="client",
                expires_delta=timedelta(minutes=settings.ACCESS_TOKEN_EXPIRE_MINUTES)
            )
            refresh_token = AuthBase.create_refresh_token(str(user.id))

            hashed_token = await AuthBase.hash_token_async(refresh_token)
            token_record = Token(
                user_id=user.id,
                token=hashed_token,
                expires_at=datetime.now(UTC) + timedelta(days=7),
                is_active=True
            )
            await auth_repository.add_token(db, token_record)

            return {
                "access_token": access_token,
                "refresh_token": refresh_token,
                "token_type": "bearer",
                "user": {
                    "id": user.id,
                    "email": user.email,
                    "first_name": user.first_name,
                    "last_name": "",
                    "is_guest": True,
                    "is_verified": False,
                }
            }

    @staticmethod
    async def get_active_user(db: AsyncSession, user_id: int) -> Optional[User]:
        """Load an active user for optional authentication adapters."""
        user = await auth_repository.get_user_by_id(db, user_id)
        return user if user and user.is_active else None

    @staticmethod
    async def authenticate_user(db: AsyncSession, email: str, password: str) -> Optional[User]:
        """用户身份验证"""
        user = await auth_repository.get_user_by_email(db, email)

        if not user or not await asyncio.to_thread(user.verify_password, password):
            return None
        return user

    @staticmethod
    async def register_user(db: AsyncSession, user_data: Dict) -> Dict:
        """用户注册（带验证码验证）"""
        email = user_data["email"]
        code = user_data.get("code")

        # 1. 先验证验证码
        if not code:
            raise APIException(status_code=400, message="请输入验证码")
        await redis_verification_service.verify_code(email, code, "registration")

        # 2. 验证通过，创建用户
        async with transaction(db):
            if await auth_repository.get_user_by_email(db, email):
                raise APIException(status_code=400, message="该邮箱已被注册")

            ClientAuthService.validate_password(user_data["password"])

            user = User(
                email=email,
                hashed_password=await asyncio.to_thread(User.get_password_hash, user_data["password"]),
                first_name=user_data.get("first_name"),
                last_name=user_data.get("last_name"),
                phone=user_data.get("phone"),
                phone_country_code=user_data.get("phone_country_code"),
                university=user_data.get("university"),
                career_goal=user_data.get("career_goal"),
                contract_types=user_data.get("contract_types"),
                location=user_data.get("location"),
                is_active=True,
                is_verified=True,
                email_verified_at=datetime.now(UTC)
            )

            await auth_repository.add_user(db, user)

            # 3. 生成 token 并返回（自动登录）
            access_token = AuthBase.create_access_token(
                str(user.id),
                scope="client",
                expires_delta=timedelta(minutes=settings.ACCESS_TOKEN_EXPIRE_MINUTES)
            )
            refresh_token = AuthBase.create_refresh_token(str(user.id))

            # 存储 refresh token
            from app.models.token import Token
            hashed_token = await AuthBase.hash_token_async(refresh_token)
            token_record = Token(
                user_id=user.id,
                token=hashed_token,
                expires_at=datetime.now(UTC) + timedelta(days=7),
                is_active=True
            )
            await auth_repository.add_token(db, token_record)

            user_profile = {
                "id": user.id,
                "email": user.email,
                "first_name": user.first_name,
                "last_name": user.last_name,
                "is_verified": True,
                "university": user.university,
                "career_goal": user.career_goal,
                "location": user.location
            }

            return {
                "access_token": access_token,
                "refresh_token": refresh_token,
                "token_type": "bearer",
                "user": user_profile
            }

    @staticmethod
    async def send_verification_code(db: AsyncSession, email: str, code_type: str) -> Dict:
        """发送验证码"""
        user = None

        if code_type == "password-reset":
            # 密码重置：用户必须已存在
            user = await auth_repository.get_user_by_email(db, email)
            if not user:
                raise APIException(status_code=404, message="该邮箱未注册")
        elif code_type == "registration":
            # 注册：检查邮箱是否已被注册
            existing = await auth_repository.get_user_by_email(db, email)
            if existing:
                raise APIException(status_code=400, message="该邮箱已被注册")

        # 检查发送频率限制
        await redis_verification_service.check_send_rate_limit(email)

        # 生成并存储验证码
        code = await redis_verification_service.generate_and_store_code(
            email, code_type, user.id if user else None
        )

        # 异步发送邮件（Celery 不可用时自动回退到线程池）
        dispatch_email_task(
            send_verification_email_task,
            email,
            code,
            code_type,
            user.first_name if user else None
        )

        return {
            "message": "验证码已发送至您的邮箱",
            "expires_in": 600,
            "can_resend_at": 60
        }

    @staticmethod
    async def verify_email_and_login(db: AsyncSession, email: str, code: str) -> Dict:
        """验证邮箱并自动登录"""
        # 验证验证码
        await redis_verification_service.verify_code(email, code, "registration")

        async with transaction(db):
            # 获取用户
            user = await auth_repository.get_user_by_email(db, email)

            if not user:
                raise APIException(status_code=404, message="用户不存在")

            # 标记邮箱已验证
            user.is_verified = True
            user.email_verified_at = datetime.now(UTC)

            # 清除该用户的所有旧令牌
            await auth_repository.deactivate_active_tokens(db, user.id)

            # 生成令牌并登录
            access_token = AuthBase.create_access_token(
                str(user.id),
                scope="client",
                expires_delta=timedelta(minutes=settings.ACCESS_TOKEN_EXPIRE_MINUTES)
            )
            refresh_token = AuthBase.create_refresh_token(str(user.id))

            # 存储 refresh token
            hashed_token = await AuthBase.hash_token_async(refresh_token)
            token = Token(
                user_id=user.id,
                token=hashed_token,
                expires_at=datetime.now(UTC) + timedelta(days=7),
                is_active=True
            )
            await auth_repository.add_token(db, token)

            return {
                "access_token": access_token,
                "refresh_token": refresh_token,
                "token_type": "bearer",
                "user": {
                    "id": user.id,
                    "email": user.email,
                    "first_name": user.first_name,
                    "last_name": user.last_name,
                    "is_verified": True,
                    "university": user.university,
                    "career_goal": user.career_goal,
                    "location": user.location
                }
            }

    @staticmethod
    async def login(
        db: AsyncSession,
        email: str,
        password: str,
        remember_me: bool = False,
        client_ip: Optional[str] = None,
    ) -> Dict:
        """用户登录"""
        # 先查失败次数：已锁定就直接拒绝，连密码校验都不必做
        await client_login_guard.assert_allowed(email, client_ip)

        async with transaction(db):
            user = await ClientAuthService.authenticate_user(db, email, password)
            if not user:
                await client_login_guard.record_failure(email, client_ip)
                raise APIException(status_code=400, message="邮箱或密码错误")

            if not user.is_active:
                raise APIException(status_code=400, message="账号已被禁用")

            # 凭据正确：清零该邮箱的失败计数，避免零散的历史失败把正常用户逐步逼近锁定
            await client_login_guard.clear(email)

            # 清除该用户的所有旧令牌
            await auth_repository.deactivate_active_tokens(db, user.id)

            # 生成新的 access token 和 refresh token
            access_token = AuthBase.create_access_token(
                str(user.id),
                scope="client",
                expires_delta=timedelta(minutes=settings.ACCESS_TOKEN_EXPIRE_MINUTES)
            )

            # 根据 remember_me 设置 refresh token 过期时间
            refresh_expires = timedelta(days=30 if remember_me else 7)
            refresh_token = AuthBase.create_refresh_token(
                str(user.id),
                expires_delta=refresh_expires
            )

            # 存储新的  refresh token
            hashed_token = await AuthBase.hash_token_async(refresh_token)
            token = Token(
                user_id=user.id,
                token=hashed_token,
                expires_at=datetime.now(UTC) + refresh_expires,
                is_active=True
            )
            await auth_repository.add_token(db, token)

            # 更新最后活跃时间
            user.last_active_at = datetime.now(UTC)

            return {
                "access_token": access_token,
                "refresh_token": refresh_token,
                "token_type": "bearer",
                "user": {
                    "id": user.id,
                    "email": user.email,
                    "first_name": user.first_name,
                    "last_name": user.last_name,
                    "is_verified": user.is_verified,
                    "university": user.university,
                    "career_goal": user.career_goal,
                    "location": user.location
                }
            }

    @staticmethod
    async def refresh_token(db: AsyncSession, refresh_token: str) -> Dict:
        """刷新用户令牌"""
        payload = AuthBase.verify_token(refresh_token, scope="refresh")
        if not payload:
            raise APIException(status_code=401, message="无效的刷新令牌")

        user_id = int(payload.get("sub"))
        token = await auth_repository.get_active_token(db, user_id)

        if not token or not await AuthBase.verify_token_hash_async(refresh_token, token.token):
            raise APIException(status_code=401, message="无效或已过期的刷新令牌")

        # 检查用户状态
        user = await auth_repository.get_user_by_id(db, user_id)

        if not user or not user.is_active or not user.is_verified:
            raise APIException(status_code=401, message="用户状态异常")

        # 更新令牌使用时间
        token.last_used_at = datetime.now(UTC)
        await db.commit()

        # 生成新的 access token
        access_token = AuthBase.create_access_token(
            user_id,
            scope="client",
            expires_delta=timedelta(minutes=settings.ACCESS_TOKEN_EXPIRE_MINUTES)
        )

        return {
            "access_token": access_token,
            "token_type": "bearer"
        }

    @staticmethod
    async def logout(db: AsyncSession, refresh_token: str) -> None:
        """用户登出"""
        payload = AuthBase.verify_token(refresh_token, scope="refresh")
        if not payload:
            return  # 忽略无效令牌

        user_id = int(payload.get("sub"))
        token = await auth_repository.get_active_token(db, user_id)

        if token and await AuthBase.verify_token_hash_async(refresh_token, token.token):
            token.is_active = False
            await db.commit()

    @staticmethod
    async def verify_password_reset_code(db: AsyncSession, email: str, code: str) -> str:
        """验证密码重置验证码"""
        # 验证验证码
        await redis_verification_service.verify_code(email, code, "password-reset")

        # 检查用户是否存在
        user = await auth_repository.get_user_by_email(db, email)

        if not user:
            raise APIException(status_code=404, message="用户不存在")

        # 生成密码重置令牌（短期有效）
        reset_token = AuthBase.create_access_token(
            str(user.id),
            scope="password-reset",
            expires_delta=timedelta(minutes=15)  # 15分钟有效
        )

        return reset_token

    @staticmethod
    async def reset_password(db: AsyncSession, reset_token: str, new_password: str) -> None:
        """重置密码"""
        payload = AuthBase.verify_token(reset_token, scope="password-reset")
        if not payload:
            raise APIException(status_code=401, message="无效的重置令牌")

        # 验证新密码强度
        ClientAuthService.validate_password(new_password)

        user_id = int(payload.get("sub"))
        async with transaction(db):
            # 获取用户
            user = await auth_repository.get_user_by_id(db, user_id)

            if not user:
                raise APIException(status_code=404, message="用户不存在")

            # 更新密码
            user.hashed_password = await asyncio.to_thread(User.get_password_hash, new_password)

            # 清除所有现有令牌（强制重新登录）
            await auth_repository.deactivate_active_tokens(db, user.id)


    @staticmethod
    async def delete_account(db: AsyncSession, user: User, password: Optional[str] = None) -> Dict:
        """Verify the current password and permanently delete the account."""
        if not user.is_guest:
            if not password or not await asyncio.to_thread(user.verify_password, password):
                raise APIException(status_code=400, message="当前密码不正确")
        return await delete_user_account(db, user)

    @staticmethod
    async def update_profile(db: AsyncSession, user: User, values: Dict) -> None:
        for key, value in values.items():
            setattr(user, key, value)
        await db.commit()
        await db.refresh(user)

    @staticmethod
    async def set_avatar(db: AsyncSession, user: User, avatar_url: str) -> None:
        user.avatar = avatar_url
        await db.commit()

    @staticmethod
    async def change_password(db: AsyncSession, user: User, old_password: str, new_password: str) -> bool:
        if not await asyncio.to_thread(user.verify_password, old_password):
            return False
        user.hashed_password = await asyncio.to_thread(User.get_password_hash, new_password)
        await db.commit()
        return True


client_auth_service = ClientAuthService()
