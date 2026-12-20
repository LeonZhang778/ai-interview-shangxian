"""Private, append-only reanswers for current automatic mistakes."""
import asyncio
from datetime import datetime, timedelta, timezone
from math import ceil
from hashlib import sha256
import json

from pydantic import BaseModel, ConfigDict, Field, field_validator
from sqlalchemy import select
from sqlalchemy.dialects.postgresql import insert
from sqlalchemy.exc import SQLAlchemyError
from sqlalchemy.ext.asyncio import AsyncSession

from app.infrastructure.database.session import transaction
from app.models.interview import Interview
from app.models.interview_message import InterviewMessage
from app.models.practice_attempt import PracticeAttempt
from app.modules.learning.mistakes import mistake_detail
from app.shared.exceptions.http import APIException, NotFoundError, ServerError


class AttemptBody(BaseModel):
    model_config = ConfigDict(extra='forbid', strict=True)
    interview_id: int = Field(gt=0, le=2147483647)
    report_version: str = Field(pattern=r'^[0-9a-f]{64}$')
    idempotency_key: str = Field(pattern=r'^[a-zA-Z0-9_-]{1,64}$')
    answer: str = Field(min_length=1, max_length=5000)

    @field_validator('answer', mode='before')
    @classmethod
    def normalize_answer(cls, value):
        if not isinstance(value, str) or '\x00' in value:
            raise ValueError('回答格式无效')
        return value.replace('\r\n', '\n').replace('\r', '\n').strip()


def _digest(detail):
    # A reused message id must not expose answers belonging to a different question.
    source = [detail[k] for k in ('interview_id', 'id', 'question_index', 'title', 'answer')]
    return sha256(json.dumps(source).encode()).hexdigest()


async def _source(db, user_id, message_id):
    # Hold both source rows until the read/insert finishes, including concurrent revocation.
    if not 0 < message_id <= 2147483647:
        raise NotFoundError()
    locked = await db.scalar(select(Interview.id).join(InterviewMessage).where(
        Interview.user_id == user_id, InterviewMessage.id == message_id,
        InterviewMessage.role == 'candidate',
    ).with_for_update(read=True))
    if locked is None:
        raise NotFoundError()
    return await mistake_detail(db, user_id, message_id)


def _query(user_id, detail):
    return select(PracticeAttempt).where(
        PracticeAttempt.user_id == user_id,
        PracticeAttempt.interview_id == detail['interview_id'],
        PracticeAttempt.source_message_id == detail['id'],
        PracticeAttempt.source_digest == _digest(detail),
    )


MAX_GENERATIONS = 3
DEADLINE_SECONDS = 120
COOLDOWN_SECONDS = 10


def _now():
    return datetime.now(timezone.utc)


def _expired(row, now):
    return row.status in ('pending', 'running') and row.deadline_at <= now


def _public(row):
    data = _answer(row)
    if row.status == 'accepted':
        return data
    now = _now()
    # A crashed publisher/worker needs no sweeper. A late result must also pass this deadline.
    expired = _expired(row, now)
    data['generation'] = row.generation
    if row.status == 'completed':
        data['evaluation'] = {k: v for k, v in row.evaluation.items() if k != 'receipt'}
    elif expired or row.status == 'failed':
        data.update(status='failed', error_code='timeout' if expired else row.error_code,
                    retries_left=MAX_GENERATIONS - row.generation,
                    retry_after=max(0, ceil((row.retry_at - now).total_seconds())) if row.retry_at else 0)
    return data


def _answer(row):
    return dict(attempt_id=row.id, source_message_id=row.source_message_id,
                answer=row.answer, status=row.status, created_at=row.created_at)


async def create_attempt(db: AsyncSession, user_id: int, message_id: int, body: AttemptBody):
    try:
        async with transaction(db):
            detail = await _source(db, user_id, message_id)
            if body.interview_id != detail['interview_id']:
                raise NotFoundError()
            if detail['report_version'] == body.report_version:
                # ON CONFLICT waits for the competing transaction. Read the winner in a
                # separate statement for a fresh READ COMMITTED snapshot.
                await db.execute(insert(PracticeAttempt).values(
                    user_id=user_id, source_message_id=message_id, source_digest=_digest(detail),
                    **body.model_dump(),
                ).on_conflict_do_nothing(constraint='uq_practice_submission'))
            row = await db.scalar(_query(user_id, detail).where(
                PracticeAttempt.idempotency_key == body.idempotency_key))
            if not row:
                raise APIException(code=4091, status_code=409, message='原题已更新，请重新打开练习。')
            if row.answer != body.answer or row.report_version != body.report_version:
                raise APIException(code=4092, status_code=409, message='本次提交已保存其他内容，请核对练习记录。')
            return _public(row)
    except SQLAlchemyError:
        # Bound SQL parameters can contain the full answer.
        raise ServerError(message='暂时无法确认保存结果，请重试。') from None


async def read_attempts(db: AsyncSession, user_id: int, message_id: int, *, before=None, attempt_id=None):
    detail = await _source(db, user_id, message_id)
    stmt = _query(user_id, detail)
    if attempt_id is not None:
        row = await db.scalar(stmt.where(PracticeAttempt.id == attempt_id)) if 0 < attempt_id <= 2147483647 else None
        if not row:
            raise NotFoundError()
        return _public(row)
    if before is not None:
        stmt = stmt.where(PracticeAttempt.id < before)
    rows = (await db.scalars(stmt.order_by(PracticeAttempt.id.desc()).limit(11))).all()
    # Return the question and first page under the same source lock.
    return dict(items=[_public(row) for row in rows[:10]], has_more=len(rows) > 10,
                source=detail if before is None else None, report_version=detail['report_version'])

async def _locked(db, user_id, message_id, attempt_id):
    if not 0 < attempt_id <= 2147483647:
        raise NotFoundError()
    detail = await _source(db, user_id, message_id)
    row = await db.scalar(_query(user_id, detail).where(PracticeAttempt.id == attempt_id)
                          .with_for_update().execution_options(populate_existing=True))
    if row is None:
        raise NotFoundError()
    return row, detail


def _fail(row, code):
    row.status = 'failed'
    row.error_code = code
    row.retry_at = _now() + timedelta(seconds=COOLDOWN_SECONDS)
    row.deadline_at = None


async def _publish(attempt_id, generation):
    from app.modules.interview.tasks.practice import practice_task
    await asyncio.wait_for(asyncio.to_thread(
        practice_task.apply_async, args=(attempt_id, generation), retry=False,
    ), timeout=8)


async def request_evaluation(db, user_id, message_id, attempt_id, generation):
    async with transaction(db):
        row, _ = await _locked(db, user_id, message_id, attempt_id)
        state = _public(row)
        if row.generation != generation or state['status'] not in ('accepted', 'failed'):
            return state  # Replay, another tab, or already completed.
        if generation >= MAX_GENERATIONS or state.get('retry_after'):
            return state
        row.status = 'pending'
        row.generation = generation + 1
        row.deadline_at = _now() + timedelta(seconds=DEADLINE_SECONDS)
        row.error_code = row.retry_at = None
        state = _public(row)
    try:
        await _publish(attempt_id, generation + 1)
    except Exception:
        # Publication may have succeeded despite a lost acknowledgement.
        async with transaction(db):
            row, _ = await _locked(db, user_id, message_id, attempt_id)
            if row.generation == generation + 1 and row.status == 'pending':
                _fail(row, 'dispatch')
            return _public(row)
    return state


async def transition(db, attempt_id, generation, *, claim=False, result=None, error=None):
    """Serialise claims and terminal writes. Never hold the source lock over a model call."""
    async with transaction(db):
        owner = (await db.execute(select(PracticeAttempt.user_id, PracticeAttempt.source_message_id)
                                 .where(PracticeAttempt.id == attempt_id))).one_or_none()
        if owner is None:
            return
        row, detail = await _locked(db, *owner, attempt_id)
        expected = 'pending' if claim else 'running'
        if row.generation != generation or row.status != expected or _expired(row, _now()):
            return
        if claim:
            row.status = 'running'
            return detail['title'], row.answer, row.deadline_at
        if error:
            _fail(row, error)
        elif result is not None:
            row.status = 'completed'
            row.evaluation = result
            row.deadline_at = None
