"""Persistence operations for authentication and token lifecycle."""

from sqlalchemy import select, update
from sqlalchemy.ext.asyncio import AsyncSession

from app.models.token import Token
from app.models.user import User


class AuthRepository:
    """Keep authentication queries out of the service orchestration layer.

    Methods intentionally do not commit. Transaction ownership stays with the
    caller so login, registration, and password-reset flows preserve their
    existing atomicity.
    """

    async def get_user_by_email(self, db: AsyncSession, email: str) -> User | None:
        result = await db.execute(select(User).where(User.email == email))
        return result.scalar_one_or_none()

    async def get_user_by_id(self, db: AsyncSession, user_id: int) -> User | None:
        result = await db.execute(select(User).where(User.id == user_id))
        return result.scalar_one_or_none()

    async def get_active_token(self, db: AsyncSession, user_id: int) -> Token | None:
        result = await db.execute(
            select(Token).where(
                (Token.user_id == user_id) & (Token.is_active == True)
            )
        )
        return result.scalar_one_or_none()

    async def add_user(self, db: AsyncSession, user: User) -> User:
        db.add(user)
        await db.flush()
        return user

    async def add_token(self, db: AsyncSession, token: Token) -> None:
        db.add(token)

    async def deactivate_active_tokens(self, db: AsyncSession, user_id: int) -> None:
        await db.execute(
            update(Token)
            .where((Token.user_id == user_id) & (Token.is_active == True))
            .values(is_active=False)
        )


auth_repository = AuthRepository()
