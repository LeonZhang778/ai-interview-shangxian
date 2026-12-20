from sqlalchemy import select
from sqlalchemy.ext.asyncio import AsyncSession

from app.models.setting import SystemSetting


class SettingsRepository:
    async def list_all(self, db: AsyncSession) -> list[SystemSetting]:
        result = await db.execute(select(SystemSetting).order_by(SystemSetting.id))
        return list(result.scalars().all())

    async def get_by_key(self, db: AsyncSession, key: str) -> SystemSetting | None:
        result = await db.execute(select(SystemSetting).where(SystemSetting.key == key))
        return result.scalar_one_or_none()

    async def set_value(self, db: AsyncSession, key: str, value: str | None) -> None:
        setting = await self.get_by_key(db, key)
        if setting:
            setting.value = value
        else:
            db.add(SystemSetting(key=key, value=value))


settings_repository = SettingsRepository()
