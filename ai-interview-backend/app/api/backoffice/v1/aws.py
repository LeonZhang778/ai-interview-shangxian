from fastapi import APIRouter, Depends
from sqlalchemy.ext.asyncio import AsyncSession
from app.infrastructure.database.session import get_db
from app.api.backoffice.deps import require_superadmin
from app.shared.audit import log_audit
from app.models.admin import Admin
from app.shared.exceptions.http import APIException

router = APIRouter()


@router.get("/temporary-credentials")
async def get_temporary_credentials(
    db: AsyncSession = Depends(get_db),
    current_admin: Admin = Depends(require_superadmin)
):
    """获取S3临时访问凭证"""
    await log_audit(db, current_admin.id, "request", "storage_credentials")
    # This endpoint has no configured, scoped issuance flow. Never return raw storage secrets.
    raise APIException(status_code=503, message="Storage credential issuance is unavailable")
