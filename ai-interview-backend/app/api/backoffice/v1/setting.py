from typing import List, Optional
from fastapi import APIRouter, Depends
from pydantic import BaseModel
from sqlalchemy.ext.asyncio import AsyncSession
from app.api.backoffice.deps import require_superadmin
from app.shared.audit import log_audit, stage_audit
from app.infrastructure.database.session import get_db
from app.models.admin import Admin
from app.modules.settings.service import settings_service
from app.schemas.response import ApiResponse

router = APIRouter()

class SettingItem(BaseModel):
    key: str
    value: Optional[str] = None

class SettingsBatchUpdate(BaseModel):
    settings: List[SettingItem]

@router.get("")
async def get_all_settings(db: AsyncSession = Depends(get_db), current_admin: Admin = Depends(require_superadmin)):
    items = await settings_service.list_all(db)
    await log_audit(db, current_admin.id, "list", "setting")
    return ApiResponse.success(data={"items": items})

@router.put("")
async def batch_update_settings(body: SettingsBatchUpdate, db: AsyncSession = Depends(get_db), current_admin: Admin = Depends(require_superadmin)):
    stage_audit(db, current_admin.id, "batch_update", "setting")
    await settings_service.update_many(db, [(item.key, item.value) for item in body.settings])
    return ApiResponse.success(message="设置已更新")

@router.put("/{key}")
async def update_single_setting(key: str, body: SettingItem, db: AsyncSession = Depends(get_db), current_admin: Admin = Depends(require_superadmin)):
    stage_audit(db, current_admin.id, "update", "setting")
    await settings_service.update_one(db, key, body.value)
    return ApiResponse.success(message="设置已更新")
