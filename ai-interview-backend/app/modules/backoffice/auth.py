import asyncio
from typing import Optional, Dict
from sqlalchemy.ext.asyncio import AsyncSession
from datetime import datetime, timedelta, UTC
from app.models.admin import Admin
from app.models.token import AdminToken
from app.core.security import AuthBase
from app.core.config import settings
from app.infrastructure.database.session import transaction
from app.shared.exceptions.http import APIException
from app.shared.audit import stage_audit
from app.modules.auth.login_guard import backoffice_login_guard
from app.modules.backoffice.repository import backoffice_auth_repository


class BackofficeAuthService(AuthBase):
    @staticmethod
    async def get_admin_by_email(db: AsyncSession, email: str) -> Optional[Admin]:
        """Load an administrator for post-login audit logging."""
        return await backoffice_auth_repository.get_admin_by_email(db, email)

    @staticmethod
    async def authenticate_admin(db: AsyncSession, email: str, password: str) -> Optional[Admin]:
        """管理员认证"""
        admin = await backoffice_auth_repository.get_admin_by_email(db, email)

        if not admin or not await asyncio.to_thread(admin.verify_password, password):
            return None
        return admin

    @staticmethod
    async def login(db: AsyncSession, email: str, password: str, client_ip: Optional[str] = None) -> Dict:
        """管理员登录"""
        # 先查失败次数：已锁定就直接拒绝。管理端账号一旦被爆破等于交出整个后台
        await backoffice_login_guard.assert_allowed(email, client_ip)

        async with transaction(db):
            admin = await BackofficeAuthService.authenticate_admin(db, email, password)
            if not admin:
                await backoffice_login_guard.record_failure(email, client_ip)
                raise APIException(status_code=400, message="Incorrect email or password")
            if not admin.is_active:
                raise APIException(status_code=400, message="Admin account is inactive")

            # 凭据正确：清零该账号的失败计数
            await backoffice_login_guard.clear(email)

            # 标记旧token为无效
            await backoffice_auth_repository.deactivate_active_tokens(db, admin.id)

            # 生成新的access token和refresh token
            access_token = AuthBase.create_access_token(
                str(admin.id),
                scope="backoffice",  # 区分客户端和后台
                expires_delta=timedelta(minutes=settings.ACCESS_TOKEN_EXPIRE_MINUTES)
            )
            refresh_token = AuthBase.create_refresh_token(str(admin.id))

            # 存储新的refresh token
            hashed_token = await AuthBase.hash_token_async(refresh_token)
            token = AdminToken(
                admin_id=admin.id,
                token=hashed_token,
                expires_at=datetime.now(UTC) + timedelta(days=7),
                is_active=True
            )
            await backoffice_auth_repository.add_token(db, token)
            stage_audit(db, admin.id, "login", "admin", admin.id)

            return {
                "access_token": access_token,
                "refresh_token": refresh_token,
                "token_type": "bearer"
            }

    @staticmethod
    async def refresh_token(db: AsyncSession, refresh_token: str) -> Dict:
        """刷新管理员token"""
        payload = AuthBase.verify_token(refresh_token, scope="refresh")
        if not payload:
            raise APIException(status_code=401, message="Invalid refresh token")

        admin_id = payload.get("sub")
        token = await backoffice_auth_repository.get_active_token(db, admin_id)

        if not token or not await AuthBase.verify_token_hash_async(refresh_token, token.token):
            raise APIException(status_code=401, message="Invalid or expired refresh token")

        token.last_used_at = datetime.now(UTC)
        await db.commit()

        access_token = AuthBase.create_access_token(
            admin_id,
            scope="backoffice",
            expires_delta=timedelta(minutes=settings.ACCESS_TOKEN_EXPIRE_MINUTES)
        )
        return {"access_token": access_token, "token_type": "bearer"}

    @staticmethod
    async def logout(db: AsyncSession, refresh_token: str) -> None:
        """管理员登出"""
        payload = AuthBase.verify_token(refresh_token, scope="refresh")
        if not payload:
            return  # 忽略无效token

        admin_id = payload.get("sub")
        token = await backoffice_auth_repository.get_active_token(db, admin_id)

        if token and await AuthBase.verify_token_hash_async(refresh_token, token.token):
            token.is_active = False
            await db.commit()


backoffice_auth_service = BackofficeAuthService()
