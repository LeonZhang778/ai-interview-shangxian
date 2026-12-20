from __future__ import annotations

"""Backoffice audit log queries and export formatting."""

import csv
import io
from datetime import datetime
from typing import Any

from sqlalchemy import func, select
from sqlalchemy.ext.asyncio import AsyncSession

from app.models.audit_log import AuditLog


class AuditLogRepository:
    def _filtered_query(
        self,
        admin_id: int | None,
        action: str | None,
        target_type: str | None,
        date_from: datetime | None,
        date_to: datetime | None,
    ):
        query = select(AuditLog)
        if admin_id is not None:
            query = query.where(AuditLog.admin_id == admin_id)
        if action:
            query = query.where(AuditLog.action == action)
        if target_type:
            query = query.where(AuditLog.target_type == target_type)
        if date_from is not None:
            query = query.where(AuditLog.created_at >= date_from)
        if date_to is not None:
            query = query.where(AuditLog.created_at <= date_to)
        return query

    async def list(
        self, db: AsyncSession, *, page: int, per_page: int, admin_id: int | None,
        action: str | None, target_type: str | None,
        date_from: datetime | None, date_to: datetime | None,
    ) -> tuple[list[AuditLog], int]:
        query = self._filtered_query(admin_id, action, target_type, date_from, date_to)
        count_query = select(func.count()).select_from(query.subquery())
        total = int(await db.scalar(count_query) or 0)
        result = await db.execute(
            query.order_by(AuditLog.created_at.desc())
            .offset((page - 1) * per_page)
            .limit(per_page)
        )
        return list(result.scalars().all()), total

    async def list_for_export(
        self, db: AsyncSession, *, admin_id: int | None, action: str | None,
        target_type: str | None, date_from: datetime | None, date_to: datetime | None,
    ) -> list[AuditLog]:
        query = self._filtered_query(admin_id, action, target_type, date_from, date_to)
        result = await db.execute(query.order_by(AuditLog.created_at.desc()))
        return list(result.scalars().all())


audit_log_repository = AuditLogRepository()


def _parse_dates(date_from: str | None, date_to: str | None) -> tuple[datetime | None, datetime | None]:
    return (
        datetime.fromisoformat(date_from) if date_from else None,
        datetime.fromisoformat(date_to) if date_to else None,
    )


def _serialize(log: AuditLog) -> dict[str, Any]:
    return {
        "id": log.id,
        "admin_id": log.admin_id,
        "action": log.action,
        "target_type": log.target_type,
        "target_id": log.target_id,
        "detail": log.detail,
        "ip_address": log.ip_address,
        "created_at": log.created_at.isoformat(),
    }


async def get_audit_logs(
    db: AsyncSession, *, page: int, per_page: int, admin_id: int | None,
    action: str | None, target_type: str | None, date_from: str | None, date_to: str | None,
) -> dict[str, Any]:
    start, end = _parse_dates(date_from, date_to)
    logs, total = await audit_log_repository.list(
        db, page=page, per_page=per_page, admin_id=admin_id, action=action,
        target_type=target_type, date_from=start, date_to=end,
    )
    return {"items": [_serialize(log) for log in logs], "total": total, "page": page, "per_page": per_page}


async def export_audit_logs(
    db: AsyncSession, *, admin_id: int | None, action: str | None,
    target_type: str | None, date_from: str | None, date_to: str | None,
) -> str:
    start, end = _parse_dates(date_from, date_to)
    logs = await audit_log_repository.list_for_export(
        db, admin_id=admin_id, action=action, target_type=target_type,
        date_from=start, date_to=end,
    )
    output = io.StringIO()
    writer = csv.writer(output)
    writer.writerow(["ID", "管理员ID", "操作类型", "操作对象", "对象ID", "详情", "IP地址", "时间"])
    for log in logs:
        writer.writerow([
            log.id, log.admin_id, log.action, log.target_type, log.target_id,
            log.detail, log.ip_address, log.created_at.isoformat(),
        ])
    return output.getvalue()
