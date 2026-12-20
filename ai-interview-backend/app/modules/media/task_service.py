import logging
from datetime import datetime, timezone

from sqlalchemy.ext.asyncio import AsyncSession

from app.modules.media.repository import MediaEventRepository, MediaFileRepository, MediaTaskRepository
from app.shared.exceptions.http import APIException, NotFoundError
from app.modules.media.observability import log_media_event, log_media_metric
from app.shared.audit import log_audit

logger = logging.getLogger(__name__)


class MediaTaskService:
    async def create_task(self, db: AsyncSession, user_id: int, tool_code: str, file_ids: list[int], options: dict, process_task, *, target_format: str | None = None, record_submit_failure: bool = False) -> dict:
        task = await MediaTaskRepository.create(db, user_id, tool_code, file_ids, options)
        event_payload = {"tool_name": tool_code, "input_count": len(file_ids)}
        if target_format is not None:
            event_payload["target_format"] = target_format
        await MediaEventRepository.create(db=db, task_id=task.id, user_id=user_id, event_name="media.task.created", payload_json=event_payload)
        await db.commit()
        log_media_event(event="media.task.created", task_id=task.id, user_id=user_id, tool_name=tool_code, extra={k: v for k, v in event_payload.items() if k != "tool_name"})
        try:
            result = process_task.delay(task.id)
            await MediaTaskRepository.update_status(db, task.id, "pending", celery_task_id=result.id)
            await db.commit()
        except Exception as exc:
            logger.exception("Celery 媒体任务提交失败: task_id=%s", task.id)
            await MediaTaskRepository.update_status(db, task.id, "failed", error_code="CELERY_SUBMIT_FAILED", error_message="后台任务提交失败，请稍后重试")
            await db.commit()
            if record_submit_failure:
                await MediaEventRepository.create(db=db, task_id=task.id, user_id=user_id, event_name="task_submit_failed", payload_json={"error": str(exc)[:200]})
                await db.commit()
            raise APIException(code=10503, message="后台任务提交失败，请稍后重试", status_code=503) from exc
        return {"task_id": task.id, "tool_code": task.tool_name, "status": task.status, "progress": task.progress, "created_at": task.created_at.isoformat() if task.created_at else None}

    async def get_task(self, db: AsyncSession, task_id: int, user_id: int) -> dict:
        task = await MediaTaskRepository.get_by_id(db, task_id, user_id)
        if not task:
            raise NotFoundError(message="任务不存在")
        output = await MediaFileRepository.get_by_id(db, task.output_file_id, user_id) if task.output_file_id else None
        output_info = None if not output else {
            "id": output.id, "original_name": output.original_name, "size_bytes": output.size_bytes,
            "media_type": output.media_type, "source_format": output.source_format,
        }
        return {
            "id": task.id, "tool_code": task.tool_name, "status": task.status,
            "progress": task.progress, "error_code": task.error_code, "output_file": output_info,
            "created_at": task.created_at.isoformat() if task.created_at else None,
            "started_at": task.started_at.isoformat() if task.started_at else None,
            "finished_at": task.finished_at.isoformat() if task.finished_at else None,
        }

    async def cancel(self, db: AsyncSession, task_id: int, user_id: int, celery_app) -> None:
        task = await MediaTaskRepository.cancel_task(db, task_id, user_id)
        await db.commit()
        if task.celery_task_id:
            try:
                celery_app.control.revoke(task.celery_task_id, terminate=True, signal="SIGTERM")
            except Exception:
                logger.warning("Celery revoke 失败，将仅标记任务为 cancelled: task_id=%s", task.id, exc_info=True)
        await MediaEventRepository.create(db=db, task_id=task_id, user_id=user_id, event_name="media.task.cancelled")
        await db.commit()

    async def delete(self, db: AsyncSession, task_id: int, user_id: int) -> None:
        await MediaTaskRepository.delete_task(db, task_id, user_id)
        await db.commit()

    async def delete_batch(self, db: AsyncSession, task_ids: list[int], user_id: int) -> int:
        ids = list(dict.fromkeys(task_ids))
        if not ids:
            raise APIException(code=10401, message="请选择要删除的任务", status_code=400)
        count = await MediaTaskRepository.delete_tasks(db, ids, user_id)
        await db.commit()
        return count

    async def retry(self, db: AsyncSession, task_id: int, user_id: int, process_task) -> None:
        task = await MediaTaskRepository.retry_task(db, task_id, user_id)
        await db.commit()
        try:
            result = process_task.delay(task.id)
            await MediaTaskRepository.update_status(db=db, task_id=task.id, status="pending", celery_task_id=result.id)
            await db.commit()
        except Exception as exc:
            logger.exception("Celery 媒体任务重试提交失败: task_id=%s", task.id)
            await MediaTaskRepository.update_status(db=db, task_id=task.id, status="failed", error_code="CELERY_SUBMIT_FAILED", error_message="后台任务重新提交失败，请稍后重试")
            await db.commit()
            raise APIException(code=10503, message="后台任务重新提交失败，请稍后重试", status_code=503) from exc
        await MediaEventRepository.create(db=db, task_id=task_id, user_id=user_id, event_name="media.task.retry", payload_json={"retry_count": task.retry_count})
        await db.commit()

    async def retry_batch(self, db: AsyncSession, task_ids: list[int], user_id: int, process_task) -> dict[str, list[int]]:
        ids = list(dict.fromkeys(task_ids))
        if not ids:
            raise APIException(code=10401, message="请选择要重试的任务", status_code=400)
        succeeded, failed = [], []
        for task_id in ids:
            try:
                task = await MediaTaskRepository.retry_task(db, task_id, user_id)
                await db.commit()
                result = process_task.delay(task.id)
                await MediaTaskRepository.update_status(db=db, task_id=task.id, status="pending", celery_task_id=result.id)
                await db.commit()
                await MediaEventRepository.create(db=db, task_id=task_id, user_id=user_id, event_name="media.task.retry", payload_json={"retry_count": task.retry_count})
                await db.commit()
                succeeded.append(task_id)
            except Exception as exc:
                logger.warning("批量重试失败: task_id=%s error=%s", task_id, exc)
                failed.append(task_id)
        return {"succeeded": succeeded, "failed": failed}

    async def download_info(self, db: AsyncSession, task_id: int, user_id: int) -> dict:
        task = await MediaTaskRepository.get_by_id(db, task_id, user_id)
        if not task:
            log_media_metric("media_download_403_total", 1, {"resource": "task_result"})
            raise NotFoundError(message="任务不存在")
        if task.status != "completed":
            raise APIException(code=10400, message="任务尚未完成", status_code=400)
        if not task.output_file_id:
            raise APIException(code=10400, message="任务无输出文件", status_code=400)
        output = await MediaFileRepository.get_by_id(db, task.output_file_id, user_id)
        if not output:
            log_media_metric("media_download_403_total", 1, {"resource": "task_output"})
            raise NotFoundError(message="输出文件不存在")
        if output.expires_at and output.expires_at < datetime.now(timezone.utc):
            raise APIException(code=10414, message="文件已过期", status_code=410)
        await MediaEventRepository.create(db=db, task_id=task.id, user_id=user_id, event_name="media.result.downloaded", payload_json={"file_id": output.id, "bytes": output.size_bytes})
        await db.commit()
        log_media_event(event="media.result.downloaded", task_id=task.id, file_id=output.id, user_id=user_id, tool_name=task.tool_name, extra={"bytes": output.size_bytes})
        return {"download_url": f"/api/v1/media-tools/files/{output.id}/raw", "file_name": output.original_name, "size_bytes": output.size_bytes, "expires_at": output.expires_at.isoformat() if output.expires_at else None}

    async def retry_admin(self, db: AsyncSession, task_id: int, admin_id: int, celery_app, process_task) -> dict:
        task = await MediaTaskRepository.retry_task_admin(db, task_id)
        await log_audit(db, admin_id, "retry", "media_task", task.id)
        try:
            result = process_task.delay(task.id)
            await MediaTaskRepository.update_status(db=db, task_id=task.id, status="pending", celery_task_id=result.id)
            await db.commit()
            task.celery_task_id = result.id
        except Exception as exc:
            logger.exception("后台媒体任务重试提交失败: task_id=%s", task.id)
            await MediaTaskRepository.update_status(db=db, task_id=task.id, status="failed", error_code="CELERY_SUBMIT_FAILED", error_message="后台任务重新提交失败，请稍后重试")
            await db.commit()
            raise APIException(code=10503, message="后台任务重新提交失败，请稍后重试", status_code=503) from exc
        await MediaEventRepository.create(db=db, task_id=task.id, user_id=task.user_id, event_name="task_admin_retry", payload_json={"admin_id": admin_id, "retry_count": task.retry_count})
        await db.commit()
        return {"task_id": task.id, "status": task.status, "retry_count": task.retry_count}

    async def terminate_admin(self, db: AsyncSession, task_id: int, admin_id: int, celery_app) -> None:
        task = await MediaTaskRepository.get_by_id_admin(db, task_id)
        if not task:
            raise NotFoundError(message="任务不存在")
        celery_task_id = task.celery_task_id
        task = await MediaTaskRepository.terminate_task_admin(db, task_id)
        await MediaEventRepository.create(db=db, task_id=task.id, user_id=task.user_id, event_name="task_admin_terminated", payload_json={"admin_id": admin_id, "celery_task_id": celery_task_id})
        await log_audit(db, admin_id, "terminate", "media_task", task.id)
        if celery_task_id:
            try:
                celery_app.control.revoke(celery_task_id, terminate=True, signal="SIGTERM")
            except Exception:
                logger.warning("Celery revoke 失败，将仅标记任务为 cancelled: task_id=%s", task.id, exc_info=True)

    async def list_tasks(self, db: AsyncSession, user_id: int, *, page: int, size: int, status: str | None, tool_code: str | None):
        return await MediaTaskRepository.list_by_user(db, user_id, page=page, size=size, status=status, tool_name=tool_code)


media_task_service = MediaTaskService()
