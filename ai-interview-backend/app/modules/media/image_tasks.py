import logging

from sqlalchemy import update

from app.core.async_runner import run_async
from app.infrastructure.database.session import async_session
from app.models.image_task import ImageTask
from app.modules.media.service import IMAGE_GENERATION_ERROR, image_service
from app.workers.celery_app import celery_app

logger = logging.getLogger(__name__)


@celery_app.task(bind=True, name="generate_image", max_retries=3)
def generate_image_task(self, task_id: int):
    # Provider clients, Redis and DB connections are bound to the worker loop.
    return run_async(_process_task(task_id))


async def _process_task(task_id: int):
    async with async_session() as db:
        try:
            task = await db.get(ImageTask, task_id, with_for_update=True)
            if not task or task.status != "pending":
                return

            task.status = "processing"
            task.error_message = None
            await db.commit()

            image_data = await image_service.generate_image(
                prompt=task.prompt,
                negative_prompt=task.negative_prompt,
                width=task.width,
                height=task.height,
            )
            task.image_url = image_service.save_image(image_data, task_id)
            task.status = "success"
            await db.commit()
            logger.info("Image task %s completed", task_id)
        except Exception as exc:
            # Do not log prompts or upstream response bodies, even via exception chaining.
            logger.error("Image task %s failed: %s", task_id, type(exc).__name__)
            await db.rollback()
            await db.execute(
                update(ImageTask)
                .where(ImageTask.id == task_id, ImageTask.status.in_(("pending", "processing")))
                .values(status="failed", error_message=IMAGE_GENERATION_ERROR)
            )
            await db.commit()
