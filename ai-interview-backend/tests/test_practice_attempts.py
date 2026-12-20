import asyncio
from types import SimpleNamespace
from unittest.mock import AsyncMock

import pytest
from pydantic import ValidationError
from sqlalchemy.exc import SQLAlchemyError

from app.modules.learning import practice
from app.shared.exceptions.http import APIException, NotFoundError, ServerError


SOURCE = dict(id=8, interview_id=2, question_index=0, title='题目', answer='原答', report_version='a' * 64)
BODY = dict(interview_id=2, idempotency_key='client-1', report_version='a' * 64, answer='新答')


@pytest.mark.parametrize('patch', [
    {'user_id': 4}, {'answer': ' \t\n'}, {'answer': 123}, {'answer': 'a\x00b'}, {'answer': '字' * 5001},
    {'idempotency_key': ''}, {'idempotency_key': 'a' * 65}, {'idempotency_key': '/x'},
    {'report_version': 'x' * 64}, {'report_version': ''}, {'interview_id': True}, {'interview_id': -1},
])
def test_invalid_input(patch):
    with pytest.raises(ValidationError):
        practice.AttemptBody(**{**BODY, **patch})


def test_normalization_and_required_key():
    with pytest.raises(ValidationError):
        practice.AttemptBody(**{k: v for k, v in BODY.items() if k != 'idempotency_key'})
    raw = '  A\r\nB\rC  '
    assert practice.AttemptBody(**dict(BODY, answer=raw)).answer == 'A\nB\nC'
    assert len(practice.AttemptBody(**dict(BODY, answer='字' * 5000)).answer) == 5000


def test_source_identity():
    original = practice._digest(SOURCE)
    assert practice._digest(dict(SOURCE, report_version='b' * 64)) == original
    for field in ['id', 'interview_id', 'question_index', 'title', 'answer']:
        assert practice._digest({**SOURCE, field: 'changed'}) != original


@pytest.mark.parametrize('mid', [0, -1, 2**31])
def test_id_outside_db_range(mid):
    db = AsyncMock()
    with pytest.raises(NotFoundError):
        asyncio.run(practice.read_attempts(db, 1, mid))
    db.scalar.assert_not_called()


def setup_db(monkeypatch):
    monkeypatch.setattr(practice, '_source', AsyncMock(return_value=SOURCE))
    db = AsyncMock()
    db.scalar.return_value = SimpleNamespace(id=55, source_message_id=8, created_at=None, status='accepted', **BODY)
    return db


def submit(db, **changes):
    payload = practice.AttemptBody(**{**BODY, **changes})
    return asyncio.run(practice.create_attempt(db, 1, 8, payload))


def test_old_version_only_allows_exact_replay(monkeypatch):
    db = setup_db(monkeypatch)
    practice._source.return_value = dict(SOURCE, report_version='b' * 64)
    result = submit(db, answer='  新答\n')
    assert result['attempt_id'] == 55 and result['status'] == 'accepted'
    assert set(result) == {'attempt_id', 'source_message_id', 'created_at', 'status', 'answer'}
    with pytest.raises(APIException) as error:
        submit(db, answer='改过')
    assert error.value.code == 4092
    db.scalar.return_value = None
    with pytest.raises(APIException) as error:
        submit(db, idempotency_key='new')
    assert error.value.code == 4091
    db.execute.assert_not_called()


def test_unrelated_interview(monkeypatch):
    db = setup_db(monkeypatch)
    with pytest.raises(NotFoundError):
        submit(db, interview_id=3)
    db.execute.assert_not_called()
    db.rollback.assert_awaited_once()


@pytest.mark.parametrize('stage', ['execute', 'commit'])
def test_storage_failure_rolls_back_without_disclosing_text(monkeypatch, stage):
    db = setup_db(monkeypatch)
    getattr(db, stage).side_effect = SQLAlchemyError('private test answer')
    with pytest.raises(ServerError) as error:
        submit(db)
    db.rollback.assert_awaited_once()
    assert 'private test answer' not in str(error.value.detail)
