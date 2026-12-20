from sqlalchemy.ext.asyncio import AsyncSession

from app.infrastructure.database.settings import invalidate_settings_cache
from app.modules.settings.repository import settings_repository
from app.shared.exceptions.http import ValidationError
from app.modules.interview.evaluation import EvaluationService, InvalidRubricError


class SettingsService:
    @staticmethod
    def validate(key: str, value: str | None) -> None:
        if key != "interview_scoring_rubric":
            return
        try:
            EvaluationService.validate_rubric(value or "")
        except InvalidRubricError as exc:
            raise ValidationError(message=f"评分 Rubric 无效：{exc}") from exc

    async def public_site_info(self, db: AsyncSession) -> dict[str, str | bool]:
        """Return only public site settings with the established defaults."""
        rows = await settings_repository.list_all(db)
        values = {row.key: row.value for row in rows}
        public_keys = (
            "site_name", "site_slogan", "site_logo", "seo_title", "seo_description",
            "icp_number", "contact_email", "register_enabled", "guest_enabled",
            "image_generation_enabled",
        )
        site_info: dict[str, str | bool] = {key: values.get(key, "") for key in public_keys}
        for key in ("register_enabled", "guest_enabled", "image_generation_enabled"):
            raw = values.get(key)
            site_info[key] = True if not raw else str(raw).lower() in ("true", "1", "yes")
        return site_info

    async def list_all(self, db: AsyncSession) -> list[dict]:
        rows = await settings_repository.list_all(db)
        return [{"id": row.id, "key": row.key, "value": row.value, "description": row.description} for row in rows]

    async def update_many(self, db: AsyncSession, values: list[tuple[str, str | None]]) -> None:
        for key, value in values:
            self.validate(key, value)
            await settings_repository.set_value(db, key, value)
        await db.commit()
        await invalidate_settings_cache()

    async def update_one(self, db: AsyncSession, key: str, value: str | None) -> None:
        self.validate(key, value)
        await settings_repository.set_value(db, key, value)
        await db.commit()
        await invalidate_settings_cache()


settings_service = SettingsService()
