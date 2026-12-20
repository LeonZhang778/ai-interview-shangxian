import asyncio
from datetime import datetime, timedelta, timezone

import pytest

from app.exceptions.http_exceptions import APIException, NotFoundError, ValidationError
from app.models.interview import Interview
from app.models.interview_message import InterviewMessage
from app.modules.interview.service import InterviewService
from app.modules.interview.tasks.evaluation_retry import _evaluate_message


class _Result:
    def __init__(self, item):
        self.item = item

    def scalar_one_or_none(self):
        return self.item


class _RetryDb:
    def __init__(self, interview, message):
        self.interview = interview
        self.message = message
        self.commits = 0

    async def execute(self, query):
        entity = query.column_descriptions[0]["entity"]
        filters = query.compile().params
        if entity is Interview:
            found = self.interview
            if found is not None and (
                found.id != filters.get("id_1")
                or found.user_id != filters.get("user_id_1")
            ):
                found = None
            return _Result(found)
        if entity is InterviewMessage:
            found = self.message
            if found is not None and (
                found.id != filters.get("id_1")
                or found.interview_id != filters.get("interview_id_1")
                or found.role != filters.get("role_1")
            ):
                found = None
            return _Result(found)
        raise AssertionError(f"unexpected query entity: {entity}")

    async def commit(self):
        self.commits += 1


def _retry_state(*, status="failed", created_at=None, owner_id=10):
    interview = Interview(
        id=7,
        user_id=owner_id,
        status="completed",
        report_status="ready",
        report='{"summary":"old"}',
    )
    message = InterviewMessage(
        id=19,
        interview_id=7,
        role="candidate",
        content="answer",
        question_index=0,
        score=None,
        score_details={"status": status},
        created_at=created_at or datetime.now(timezone.utc) - timedelta(hours=2),
    )
    return interview, message, _RetryDb(interview, message)


def test_manual_retry_requires_interview_ownership():
    interview, message, db = _retry_state(owner_id=22)

    with pytest.raises(NotFoundError):
        asyncio.run(
            InterviewService.retry_evaluation(
                db, user_id=10, interview_id=interview.id, message_id=message.id
            )
        )
    assert db.commits == 0


def test_manual_retry_rejects_recent_pending_message():
    interview, message, db = _retry_state(
        status="pending", created_at=datetime.now(timezone.utc) - timedelta(minutes=10)
    )

    with pytest.raises(ValidationError, match="自动重试"):
        asyncio.run(
            InterviewService.retry_evaluation(
                db, user_id=10, interview_id=interview.id, message_id=message.id
            )
        )
    assert db.commits == 0


def test_manual_retry_allows_stale_initial_answer_after_lock_expires(monkeypatch):
    interview, message, db = _retry_state(
        status="pending", created_at=datetime.now(timezone.utc) - timedelta(minutes=6)
    )
    interview.status = "in_progress"
    interview.current_question_index = 0
    interview.questions_data = [{"question": "第一题"}, {"question": "第二题"}]
    message.score_details = {"status": "pending", "stage": "initial_evaluation"}
    queued = []

    class _Redis:
        async def get(self, key):
            assert key == InterviewService._answer_lock_key(interview.id, 0)
            return None

    class _RedisClient:
        redis = _Redis()

    monkeypatch.setattr("app.infrastructure.redis.client.redis_client", _RedisClient())
    monkeypatch.setattr(
        "app.modules.interview.tasks.evaluation_retry.retry_evaluation_task.apply_async",
        lambda *, args, queue=None: queued.append((args, queue)),
    )

    result = asyncio.run(InterviewService.retry_evaluation(
        db, user_id=10, interview_id=interview.id, message_id=message.id
    ))

    assert result == {"status": "pending", "message_id": message.id}
    assert message.score_details["stage"] == "retry_queued"
    assert message.score_details["recovery_of_initial_evaluation"] is True
    assert queued == [([message.id], "celery")]
    assert interview.current_question_index == 0


def test_manual_retry_does_not_start_while_initial_evaluation_lock_is_active(monkeypatch):
    interview, message, db = _retry_state(
        status="pending", created_at=datetime.now(timezone.utc) - timedelta(minutes=6)
    )
    interview.status = "in_progress"
    message.score_details = {"status": "pending", "stage": "initial_evaluation"}

    class _Redis:
        async def get(self, key):
            return "active-evaluation-lock"

    class _RedisClient:
        redis = _Redis()

    monkeypatch.setattr("app.infrastructure.redis.client.redis_client", _RedisClient())

    with pytest.raises(ValidationError, match="仍在评估"):
        asyncio.run(InterviewService.retry_evaluation(
            db, user_id=10, interview_id=interview.id, message_id=message.id
        ))
    assert db.commits == 0


@pytest.mark.parametrize("recovering", [True, False])
def test_manual_retry_queues_failed_evaluation_and_invalidates_report(monkeypatch, recovering):
    interview, message, db = _retry_state()
    if recovering:
        message.score_details.update(stage="retry_queued", recovery_of_initial_evaluation=True)
    queued = []
    monkeypatch.setattr(
        "app.modules.interview.tasks.evaluation_retry.retry_evaluation_task.apply_async",
        lambda **kwargs: queued.append(kwargs),
    )

    result = asyncio.run(
        InterviewService.retry_evaluation(
            db, user_id=10, interview_id=interview.id, message_id=message.id
        )
    )

    assert result == {"status": "pending", "message_id": message.id}
    assert db.commits == 1
    assert queued == [{"args": [message.id], "queue": "celery"}]
    assert message.score_details["recovery_of_initial_evaluation"] is recovering
    assert message.score_details["status"] == "pending"
    assert message.score_details["manual_retry_at"]
    assert interview.report_status == "pending"
    assert interview.report is None


def test_manual_retry_restores_failed_state_if_queue_unavailable(monkeypatch):
    interview, message, db = _retry_state()

    def fail_enqueue(**kwargs):
        raise RuntimeError("broker unavailable")

    monkeypatch.setattr(
        "app.modules.interview.tasks.evaluation_retry.retry_evaluation_task.apply_async",
        fail_enqueue,
    )

    with pytest.raises(APIException) as exc_info:
        asyncio.run(
            InterviewService.retry_evaluation(
                db, user_id=10, interview_id=interview.id, message_id=message.id
            )
        )

    assert exc_info.value.status_code == 503
    assert db.commits == 2
    assert message.score_details["status"] == "failed"
    assert "broker unavailable" in message.score_details["manual_retry_enqueue_error"]
    assert interview.report_status == "ready"
    assert interview.report == '{"summary":"old"}'


class _EvaluateResult:
    def __init__(self, items):
        self.items = list(items)

    def scalars(self):
        return self

    def all(self):
        return list(self.items)

    def scalar_one_or_none(self):
        assert len(self.items) <= 1
        return self.items[0] if self.items else None


class _InitialRecoveryDb:
    def __init__(self, interview, message):
        self.interview = interview
        self.message = message
        self.messages = [message]
        self.commits = 0

    async def get(self, model, item_id):
        if model is Interview and item_id == self.interview.id:
            return self.interview
        return None

    async def execute(self, query):
        filters = query.compile().params
        rows = [item for item in self.messages if item.interview_id == filters.get('interview_id_1', self.interview.id)]
        if filters.get('role_1') is not None:
            rows = [item for item in rows if item.role == filters['role_1']]
        if filters.get('question_index_1') is not None:
            rows = [item for item in rows if item.question_index == filters['question_index_1']]
        return _EvaluateResult(rows)

    def add(self, item):
        self.messages.append(item)

    async def commit(self):
        self.commits += 1


@pytest.mark.parametrize("structured", [False, True])
def test_retrying_stranded_initial_answer_updates_same_row_and_advances_once(monkeypatch, structured):
    interview = Interview(
        id=70, user_id=10, status='in_progress', current_question_index=0,
        total_questions=2, questions_data=[{'question': '第一题'}, {'question': '第二题'}],
    )
    message = InterviewMessage(
        id=91, interview_id=70, role='candidate', content='已保存的原答案',
        question_index=0, score=None,
        score_details={
            'status': 'pending', 'stage': 'retry_queued',
            'recovery_of_initial_evaluation': True,
        },
    )
    db = _InitialRecoveryDb(interview, message)

    async def fake_evaluate_answer(**kwargs):
        assert kwargs['answer'] == '已保存的原答案'
        if structured:
            return {
                'feedback': '重评完成',
                'dimension_scores': [
                    {'key': dimension['key'], 'score': 3.0, 'rationale': '回答简短'}
                    for dimension in kwargs['rubric']['dimensions']
                ],
            }
        return {'score': 8.5, 'feedback': '重评完成'}

    monkeypatch.setattr('app.modules.interview.tasks.evaluation_retry.AIService.evaluate_answer', fake_evaluate_answer)

    result = asyncio.run(_evaluate_message(db, message))

    candidate_rows = [item for item in db.messages if item.role == 'candidate']
    next_question_rows = [
        item for item in db.messages
        if item.role == 'interviewer' and item.question_index == 1
    ]
    assert candidate_rows == [message]
    assert float(message.score) == (3.0 if structured else 8.5)
    if structured:
        assert message.score_details["dimension_scores"]
        assert message.score_details["fallback"] is False
    assert message.feedback == '重评完成'
    assert interview.current_question_index == 1
    assert interview.status == 'in_progress'
    assert len(next_question_rows) == 1
    assert next_question_rows[0].content == '第二题'
    assert db.commits == 1
    assert result['message_id'] == 91
