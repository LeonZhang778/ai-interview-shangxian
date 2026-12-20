"""
后台媒体任务管理 API。

管理员只能查看任务元数据、重试失败任务和终止未完成任务。
"""

import json
import logging
from typing import Any, Optional

from fastapi import APIRouter, Depends, Query
from sqlalchemy.ext.asyncio import AsyncSession

from app.api.backoffice.deps import require_superadmin
from app.shared.audit import log_audit
from app.workers.celery_app import celery_app
from app.infrastructure.database.session import get_db
from app.shared.exceptions.http import APIException, NotFoundError
from app.models.admin import Admin
from app.models.media_tool import MediaFile, MediaTask
from app.schemas.response import ApiResponse
from app.modules.media import MediaEventRepository, MediaFileRepository, MediaTaskRepository
from app.modules.media.task_service import media_task_service

logger = logging.getLogger(__name__)

router = APIRouter()


def _parse_input_file_ids(value: Any) -> list[int]:
    if isinstance(value, list):
        return [int(item) for item in value]
    if isinstance(value, str):
        try:
            parsed = json.loads(value)
        except json.JSONDecodeError:
            return []
        if isinstance(parsed, list):
            return [int(item) for item in parsed]
    return []


def _serialize_file_meta(file_record: Optional[MediaFile]) -> Optional[dict]:
    if not file_record:
        return None
    return {
        "id": file_record.id,
        "user_id": file_record.user_id,
        "original_name": file_record.original_name,
        "media_type": file_record.media_type,
        "source_format": file_record.source_format,
        "size_bytes": file_record.size_bytes,
        "duration_ms": file_record.duration_ms,
        "created_at": file_record.created_at.isoformat() if file_record.created_at else None,
        "expires_at": file_record.expires_at.isoformat() if file_record.expires_at else None,
    }


async def _serialize_admin_task(db: AsyncSession, task: MediaTask) -> dict:
    input_file_ids = _parse_input_file_ids(task.input_file_ids)
    output_file = None
    if task.output_file_id:
        output_file = await MediaFileRepository.get_by_id_admin(db, task.output_file_id)

    return {
        "id": task.id,
        "user_id": task.user_id,
        "tool_code": task.tool_name,
        "status": task.status,
        "progress": task.progress,
        "input_file_ids": input_file_ids,
        "output_file": _serialize_file_meta(output_file),
        "error_code": task.error_code,
        "error_message": task.error_message,
        "retry_count": task.retry_count,
        "celery_task_id": task.celery_task_id,
        "created_at": task.created_at.isoformat() if task.created_at else None,
        "started_at": task.started_at.isoformat() if task.started_at else None,
        "finished_at": task.finished_at.isoformat() if task.finished_at else None,
    }


@router.get("")
async def list_media_tasks_admin(
    page: int = Query(1, ge=1),
    size: int = Query(20, ge=1, le=100),
    status: Optional[str] = Query(None),
    tool_code: Optional[str] = Query(None),
    user_id: Optional[int] = Query(None, ge=1),
    db: AsyncSession = Depends(get_db),
    current_admin: Admin = Depends(require_superadmin),
):
    """管理员查询媒体任务列表。"""
    result = await MediaTaskRepository.list_admin(
        db,
        page=page,
        size=size,
        status=status,
        tool_name=tool_code,
        user_id=user_id,
    )
    items = [await _serialize_admin_task(db, task) for task in result["items"]]
    await log_audit(db, current_admin.id, "list", "media_task")
    return ApiResponse.success(
        data={
            "items": items,
            "total": result["total"],
            "page": result["page"],
            "size": result["size"],
            "has_more": result["has_more"],
        }
    )


@router.post("/{task_id}/retry")
async def retry_media_task_admin(task_id: int, db: AsyncSession = Depends(get_db), current_admin: Admin = Depends(require_superadmin)):
    from app.modules.media.tasks import process_media_task
    data = await media_task_service.retry_admin(db, task_id, current_admin.id, celery_app, process_media_task)
    return ApiResponse.success(data=data, message="任务已重新提交")


@router.post("/{task_id}/terminate")
async def terminate_media_task_admin(task_id: int, db: AsyncSession = Depends(get_db), current_admin: Admin = Depends(require_superadmin)):
    await media_task_service.terminate_admin(db, task_id, current_admin.id, celery_app)
    return ApiResponse.success(message="任务已终止")
