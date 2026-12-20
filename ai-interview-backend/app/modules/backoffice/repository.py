from sqlalchemy import delete, func, select, update
from sqlalchemy.ext.asyncio import AsyncSession

from app.models.audit_log import AuditLog
from app.models.admin import Admin, UserRole
from app.models.token import AdminToken
from app.models.ai_provider import AIProvider


class AdminRepository:
    async def get_by_id(self, db: AsyncSession, admin_id: int) -> Admin | None:
        result = await db.execute(select(Admin).where(Admin.id == admin_id))
        return result.scalar_one_or_none()

    async def get_by_email(self, db: AsyncSession, email: str, *, exclude_id: int | None = None) -> Admin | None:
        query = select(Admin).where(Admin.email == email)
        if exclude_id is not None:
            query = query.where(Admin.id != exclude_id)
        result = await db.execute(query)
        return result.scalar_one_or_none()

    async def create(self, db: AsyncSession, admin: Admin) -> Admin:
        db.add(admin)
        await db.flush()
        await db.refresh(admin)
        return admin

    def build_list_query(self, email: str | None = None, sort_by: str | None = None, sort_order: str = "desc"):
        query = select(Admin)
        if email:
            query = query.where(Admin.email.ilike(f"%{email}%"))
        column = Admin.email if sort_by == "email" else Admin.created_at
        query = query.order_by(column.asc() if sort_order.lower() == "asc" else column.desc())
        return query

    async def list(self, db: AsyncSession, offset: int, limit: int, email: str | None, sort_by: str | None, sort_order: str):
        result = await db.execute(self.build_list_query(email, sort_by, sort_order).offset(offset).limit(limit))
        return list(result.scalars().all())

    async def update_fields(self, db: AsyncSession, admin_id: int, values: dict) -> Admin | None:
        await db.execute(update(Admin).where(Admin.id == admin_id).values(**values))
        return await self.get_by_id(db, admin_id)

    async def delete_admin(self, db: AsyncSession, admin_id: int) -> None:
        await db.execute(delete(AdminToken).where(AdminToken.admin_id == admin_id))
        await db.execute(delete(Admin).where(Admin.id == admin_id))

    async def update_password(self, db: AsyncSession, admin_id: int, password_hash: str) -> None:
        await db.execute(update(Admin).where(Admin.id == admin_id).values(password=password_hash))

    async def count_superadmins(self, db: AsyncSession) -> int:
        active = (Admin.role == UserRole.SUPERADMIN, Admin.is_active.is_(True))
        # Serialize concurrent demotions before counting in a fresh statement.
        await db.execute(select(Admin.id).where(*active).order_by(Admin.id).with_for_update())
        result = await db.execute(select(func.count()).select_from(Admin).where(*active))
        return int(result.scalar() or 0)

    async def has_audit_history(self, db: AsyncSession, admin_id: int) -> bool:
        return await db.scalar(select(AuditLog.id).where(AuditLog.admin_id == admin_id).limit(1)) is not None


class BackofficeAuthRepository:
    async def get_admin_by_email(self, db: AsyncSession, email: str) -> Admin | None:
        result = await db.execute(select(Admin).where(Admin.email == email))
        return result.scalar_one_or_none()

    async def deactivate_active_tokens(self, db: AsyncSession, admin_id: int) -> None:
        await db.execute(update(AdminToken).where(
            AdminToken.admin_id == admin_id, AdminToken.is_active.is_(True)
        ).values(is_active=False))

    async def add_token(self, db: AsyncSession, token: AdminToken) -> None:
        db.add(token)
        await db.flush()

    async def get_active_token(self, db: AsyncSession, admin_id: int) -> AdminToken | None:
        result = await db.execute(select(AdminToken).where(
            AdminToken.admin_id == admin_id, AdminToken.is_active.is_(True)
        ))
        return result.scalar_one_or_none()


class AIProviderRepository:
    async def list_providers(self, db: AsyncSession, provider_type: str | None = None) -> list[AIProvider]:
        query = select(AIProvider).order_by(AIProvider.provider_type.asc(), AIProvider.priority.asc(), AIProvider.id.asc())
        if provider_type:
            query = query.where(AIProvider.provider_type == provider_type)
        result = await db.execute(query)
        return list(result.scalars().all())

    async def get_by_id(self, db: AsyncSession, provider_id: int) -> AIProvider | None:
        result = await db.execute(select(AIProvider).where(AIProvider.id == provider_id))
        return result.scalar_one_or_none()

    async def get_by_name(self, db: AsyncSession, name: str, *, exclude_id: int | None = None) -> AIProvider | None:
        query = select(AIProvider).where(AIProvider.name == name)
        if exclude_id is not None:
            query = query.where(AIProvider.id != exclude_id)
        result = await db.execute(query)
        return result.scalar_one_or_none()

    async def create(self, db: AsyncSession, provider: AIProvider) -> AIProvider:
        db.add(provider)
        await db.flush()
        await db.refresh(provider)
        return provider

    async def save(self, db: AsyncSession, provider: AIProvider) -> AIProvider:
        await db.flush()
        await db.refresh(provider)
        return provider

    async def delete(self, db: AsyncSession, provider_id: int) -> None:
        await db.execute(delete(AIProvider).where(AIProvider.id == provider_id))

    async def list_active(self, db: AsyncSession, provider_type: str) -> list[AIProvider]:
        result = await db.execute(
            select(AIProvider)
            .where(AIProvider.provider_type == provider_type, AIProvider.is_active.is_(True))
            .order_by(AIProvider.priority.asc(), AIProvider.updated_at.desc())
        )
        return list(result.scalars().all())


admin_repository = AdminRepository()
backoffice_auth_repository = BackofficeAuthRepository()
ai_provider_repository = AIProviderRepository()
