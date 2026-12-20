from sqlalchemy import select
from sqlalchemy.ext.asyncio import AsyncSession

from app.models.waiting_list import WaitingList


class WaitingListRepository:
    """Database queries and persistence for waiting-list records."""

    async def get_by_email(self, db: AsyncSession, email: str) -> WaitingList | None:
        result = await db.execute(select(WaitingList).where(WaitingList.email == email))
        return result.scalar_one_or_none()

    async def get_by_id(self, db: AsyncSession, record_id: int) -> WaitingList | None:
        result = await db.execute(select(WaitingList).where(WaitingList.id == record_id))
        return result.scalar_one_or_none()

    async def add(self, db: AsyncSession, record: WaitingList) -> WaitingList:
        db.add(record)
        await db.flush()
        return record


waiting_list_repository = WaitingListRepository()