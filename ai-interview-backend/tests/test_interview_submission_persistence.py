import asyncio

import pytest

from app.models.interview import Interview
from app.models.interview_message import InterviewMessage
from app.modules.interview.service import InterviewService
from app.shared.exceptions.http import ValidationError


class _Result:
    def __init__(self, items):
        self.items = list(items)

    def scalar_one_or_none(self):
        assert len(self.items) <= 1
        return self.items[0] if self.items else None

    def scalars(self):
        return self

    def first(self):
        return self.items[0] if self.items else None


class _Db:
    def __init__(self, interview):
        self.interview = interview
        self.messages = []
        self.commits = 0

    async def execute(self, query):
        entity = query.column_descriptions[0]["entity"]
        if entity is Interview:
            return _Result([self.interview])
        if entity is InterviewMessage:
            rows = list(self.messages)
            for leaf in getattr(query.whereclause, "clauses", (query.whereclause,)):
                left = getattr(getattr(leaf, "left", None), "key", None)
                right = getattr(leaf, "right", None)
                value = getattr(right, "value", None)
                if left == "interview_id":
                    rows = [row for row in rows if row.interview_id == value]
                elif left == "role":
                    rows = [row for row in rows if row.role == value]
                elif left == "question_index":
                    rows = [row for row in rows if row.question_index == value]
            return _Result(rows)
        raise AssertionError(f"unexpected query entity: {entity}")

    def add(self, message):
        self.messages.append(message)

    async def commit(self):
        self.commits += 1
        for index, message in enumerate(self.messages, start=1):
            if message.id is None:
                message.id = 700 + index


@pytest.fixture
def db():
    interview = Interview(
        id=42,
        user_id=5,
        status="in_progress",
        current_question_index=1,
        questions_data=[{"question": "Q1"}, {"question": "Q2"}],
    )
    return _Db(interview)


def test_answer_is_committed_as_pending_before_evaluation_and_reuses_same_id(db):
    async def run():
        first_id = await InterviewService._persist_pending_answer(
            db, user_id=5, interview_id=42, question_index=1, answer="合成测试答案"
        )
        assert first_id == 701
        assert db.commits == 1
        assert len(db.messages) == 1
        message = db.messages[0]
        assert message.content == "合成测试答案"
        assert message.score is None
        assert message.score_details == {"status": "pending", "stage": "initial_evaluation"}

        second_id = await InterviewService._persist_pending_answer(
            db, user_id=5, interview_id=42, question_index=1, answer="合成测试答案"
        )
        assert second_id == first_id
        assert len(db.messages) == 1
        assert db.commits == 1

    asyncio.run(run())


def test_duplicate_submission_returns_accepted_state_for_unscored_saved_answer(db):
    message = InterviewMessage(
        id=811,
        interview_id=42,
        role="candidate",
        content="已确认保存的原答案",
        question_index=1,
        score=None,
        score_details={"status": "pending", "stage": "initial_evaluation"},
    )
    db.messages.append(message)

    duplicate = asyncio.run(
        InterviewService._get_duplicate_submission_result(
            db, db.interview, "已确认保存的原答案"
        )
    )

    assert duplicate == {
        "accepted": True,
        "message_id": 811,
        "question_index": 1,
        "evaluation": {"status": "pending", "stage": "initial_evaluation"},
        "idempotent": True,
    }


def test_duplicate_submission_rejects_different_answer_when_one_is_saved(db):
    db.messages.append(InterviewMessage(
        id=812,
        interview_id=42,
        role="candidate",
        content="服务端已确认的答案",
        question_index=1,
        score=None,
        score_details={"status": "pending", "stage": "initial_evaluation"},
    ))

    with pytest.raises(ValidationError):
        asyncio.run(
            InterviewService._get_duplicate_submission_result(
                db, db.interview, "客户端试图替换的答案"
            )
        )


def test_saved_answer_cannot_be_replaced_by_another_answer(db):
    async def run():
        await InterviewService._persist_pending_answer(
            db, user_id=5, interview_id=42, question_index=1, answer="原答案"
        )
        with pytest.raises(ValidationError):
            await InterviewService._persist_pending_answer(
                db, user_id=5, interview_id=42, question_index=1, answer="替换答案"
            )
        assert len(db.messages) == 1

    asyncio.run(run())
