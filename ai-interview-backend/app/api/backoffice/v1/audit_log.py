from typing import Optional

from fastapi import APIRouter, Depends, Query
from fastapi.responses import StreamingResponse
from sqlalchemy.ext.asyncio import AsyncSession

from app.api.backoffice.deps import require_superadmin
from app.shared.audit import log_audit
from app.infrastructure.database.session import get_db
from app.models.admin import Admin
from app.modules.backoffice.audit_log import (
    export_audit_logs as export_audit_logs_data,
    get_audit_logs,
)
from app.schemas.response import ApiResponse

router = APIRouter()


@router.get("")
async def list_audit_logs(
    page: int = Query(1, ge=1),
    per_page: int = Query(20, ge=1, le=100),
    admin_id: Optional[int] = Query(None),
    action: Optional[str] = Query(None),
    target_type: Optional[str] = Query(None),
    date_from: Optional[str] = Query(None),
    date_to: Optional[str] = Query(None),
    db: AsyncSession = Depends(get_db),
    current_admin: Admin = Depends(require_superadmin),
):
    data = await get_audit_logs(
        db, page=page, per_page=per_page, admin_id=admin_id, action=action,
        target_type=target_type, date_from=date_from, date_to=date_to,
    )
    return ApiResponse.success(data=data)


@router.get("/export")
async def export_audit_logs(
    admin_id: Optional[int] = Query(None),
    action: Optional[str] = Query(None),
    target_type: Optional[str] = Query(None),
    date_from: Optional[str] = Query(None),
    date_to: Optional[str] = Query(None),
    db: AsyncSession = Depends(get_db),
    current_admin: Admin = Depends(require_superadmin),
):
    csv_data = await export_audit_logs_data(
        db, admin_id=admin_id, action=action, target_type=target_type,
        date_from=date_from, date_to=date_to,
    )
    await log_audit(db, current_admin.id, "export", "audit_log")
    return StreamingResponse(
        iter([csv_data]),
        media_type="text/csv",
        headers={"Content-Disposition": "attachment; filename=audit_logs.csv"},
    )
