"""Single-flight evaluation. A worker crash leaves a bounded lease, never a fake score."""
import asyncio
from datetime import datetime, timezone

from openai import APITimeoutError
from sqlalchemy.exc import SQLAlchemyError

from app.core.async_runner import run_async
from app.infrastructure.database.session import async_session
from app.modules.interview.practice_evaluation import evaluate
from app.modules.learning.practice import transition
from app.shared.exceptions.http import NotFoundError
from app.workers.celery_app import celery_app


@celery_app.task(name='interview.practice_evaluation', ignore_result=True)
def practice_task(attempt_id: int, generation: int):
    return run_async(process(attempt_id, generation))


async def process(attempt_id, generation):
    try:
        async with async_session() as db:
            claimed = await transition(db, attempt_id, generation, claim=True)
        if not claimed:
            return 'skipped'
        question, answer, deadline = claimed
        result = error = None
        try:
            remaining = (deadline - datetime.now(timezone.utc)).total_seconds()
            result = await asyncio.wait_for(evaluate(question, answer, generation), timeout=min(remaining, 50))
        except (asyncio.TimeoutError, APITimeoutError):
            error = 'timeout'
        except ValueError:
            error = 'invalid_output'
        except Exception:
            error = 'provider'
        async with async_session() as db:
            await transition(db, attempt_id, generation, result=result, error=error)
        return error or 'processed'
    except NotFoundError:
        return 'unavailable'
    except SQLAlchemyError:
        # Never put bound answer/evaluation parameters in Celery failure logs.
        raise RuntimeError('practice evaluation storage unavailable') from None
