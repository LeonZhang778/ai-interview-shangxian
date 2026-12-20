"""Use cases for persisting user media files."""

from datetime import datetime
from typing import Any

from sqlalchemy.ext.asyncio import AsyncSession

from app.modules.media.repository import MediaFileRepository


class MediaFileService:
    async def sum_user_usage(self, db: AsyncSession, *, user_id: int) -> int:
        return await MediaFileRepository.sum_user_usage(db, user_id)

    async def get_for_user(self, db: AsyncSession, *, file_id: int, user_id: int):
        return await MediaFileRepository.get_by_id(db, file_id, user_id)

    async def list_for_user(
        self, db: AsyncSession, *, user_id: int, page: int, size: int, media_type: str | None
    ) -> dict[str, Any]:
        return await MediaFileRepository.list_by_user(
            db, user_id, page=page, size=size, media_type=media_type
        )

    async def create_upload(
        self,
        db: AsyncSession,
        *,
        user_id: int,
        storage_key: str,
        original_name: str,
        media_type: str,
        source_format: str,
        size_bytes: int,
        duration_ms: int | None,
        metadata_json: dict[str, Any],
        expires_at: datetime,
    ):
        record = await MediaFileRepository.create(
            db=db,
            user_id=user_id,
            storage_key=storage_key,
            original_name=original_name,
            media_type=media_type,
            source_format=source_format,
            size_bytes=size_bytes,
            duration_ms=duration_ms,
            metadata_json=metadata_json,
            expires_at=expires_at,
        )
        await db.commit()
        return record

    async def delete_for_user(self, db: AsyncSession, *, file_id: int, user_id: int) -> None:
        await MediaFileRepository.soft_delete(db, file_id, user_id)
        await db.commit()


media_file_service = MediaFileService()
