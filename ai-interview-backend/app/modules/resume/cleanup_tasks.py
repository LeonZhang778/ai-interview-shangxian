from app.core.async_runner import run_async
from app.infrastructure.database.session import async_session
from app.modules.resume.cleanup import sweep
from app.workers.celery_app import celery_app


async def _sweep():
    async with async_session() as db:
        return await sweep(db)


@celery_app.task(name="resume.sweep_files", ignore_result=True)
def sweep_files():
    return run_async(_sweep())
