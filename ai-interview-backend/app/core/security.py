import asyncio
from datetime import datetime, timedelta, UTC
from typing import Optional, Dict
from jose import jwt, JWTError
from app.core.config import settings
import uuid
from passlib.context import CryptContext

pwd_context = CryptContext(schemes=["bcrypt"], deprecated="auto")


class AuthBase:
    @staticmethod
    def create_access_token(
        subject: str,
        scope: str,
        expires_delta: Optional[timedelta] = None
    ) -> str:
        """创建访问令牌"""
        if expires_delta:
            expire = datetime.now(UTC) + expires_delta
        else:
            expire = datetime.now(UTC) + timedelta(minutes=settings.ACCESS_TOKEN_EXPIRE_MINUTES)

        to_encode = {
            "exp": expire,
            "sub": str(subject),
            "scope": scope,  # 添加 scope 以区分权限
            "jti": str(uuid.uuid4())  # 唯一标识符
        }
        return jwt.encode(to_encode, settings.SECRET_KEY, algorithm=settings.ALGORITHM)

    @staticmethod
    def create_refresh_token(subject: str, expires_delta: Optional[timedelta] = None) -> str:
        """创建刷新令牌"""
        if expires_delta:
            expire = datetime.now(UTC) + expires_delta
        else:
            expire = datetime.now(UTC) + timedelta(days=7)  # 默认7天

        to_encode = {
            "exp": expire,
            "sub": str(subject),
            "jti": str(uuid.uuid4()),
            "scope": "refresh"
        }
        return jwt.encode(to_encode, settings.SECRET_KEY, algorithm=settings.ALGORITHM)

    @staticmethod
    def verify_token(token: str, scope: str = None) -> Optional[Dict]:
        """验证令牌"""
        try:
            payload = jwt.decode(
                token,
                settings.SECRET_KEY,
                algorithms=[settings.ALGORITHM]
            )
            if scope and payload.get("scope") != scope:
                return None
            return payload
        except JWTError:
            return None

    @staticmethod
    def hash_token(token: str) -> str:
        """对令牌进行哈希"""
        return pwd_context.hash(token)

    @staticmethod
    def verify_token_hash(plain_token: str, hashed_token: str) -> bool:
        """验证令牌哈希"""
        return pwd_context.verify(plain_token, hashed_token)

    @staticmethod
    async def hash_token_async(token: str) -> str:
        """在线程池中执行 bcrypt，避免阻塞异步请求事件循环。"""
        return await asyncio.to_thread(AuthBase.hash_token, token)

    @staticmethod
    async def verify_token_hash_async(plain_token: str, hashed_token: str) -> bool:
        """在线程池中校验 bcrypt 哈希，保留同步接口供脚本和同步调用方使用。"""
        return await asyncio.to_thread(AuthBase.verify_token_hash, plain_token, hashed_token)
