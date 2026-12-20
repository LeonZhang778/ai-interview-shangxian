from datetime import datetime, timezone
from types import SimpleNamespace as NS
from unittest.mock import AsyncMock
import asyncio
import json

import pytest

from app.modules.learning.mistakes import automatic_items, mistake_detail
from app.modules.learning.note_service import LearningNoteService
from app.shared.exceptions.http import NotFoundError


def session(score=5.9, **extra):
    return NS(id=7, created_at=datetime.now(timezone.utc), target_position='工程师',
              scoring_rubric=None, questions_data=[{'question': '同题'}], report_status='ready',
              report=json.dumps({'question_scores': [dict(question='同题', score=score, **extra)]}),
              messages=[NS(question_index=0, interview_id=7, role='candidate', content='原答', id=50)])


@pytest.mark.parametrize('score', [6, 7, None, False, True, '4', -1, float('nan'), float('inf')])
def test_exclusions(score):
    assert not list(automatic_items(session(score)))


@pytest.mark.parametrize('score', [0, 5.9])
def test_summary_detail_and_replacement(score):
    row = session(score, feedback='建议')
    summary, = automatic_items(row)
    assert summary['id'] == 50 and 'answer' not in summary and 'feedback' not in summary
    detail, = automatic_items(row, 50)
    assert detail['answer'] == '原答' and detail['feedback'] == '建议'
    assert not list(automatic_items(row, 51))
    row.report = session(4).report
    assert next(automatic_items(row, 50))['report_version'] != detail['report_version']
    row.report = session(6).report
    assert not list(automatic_items(row, 50))


@pytest.mark.parametrize('extra', [dict(evaluation={'status':'failed'}), dict(status='pending'),
                                   dict(answer='旧答'), dict(question_index=None), dict(max_score=100),
                                   dict(source_message_id=51)])
def test_unreliable_score(extra):
    assert not list(automatic_items(session(**extra)))


@pytest.mark.parametrize('attr,value', [('role','interviewer'), ('interview_id',8), ('question_index',None),
                                        ('content',' '), ('content','未作答'), ('content','未回答')])
def test_bad_source(attr, value):
    row = session()
    setattr(row.messages[0], attr, value)
    assert not list(automatic_items(row))


def test_ambiguous_or_missing_source():
    row = session()
    row.messages *= 2
    assert not list(automatic_items(row))
    row = session(question_index=0)
    report = json.loads(row.report)
    report['question_scores'] *= 2
    row.report = json.dumps(report)
    assert not list(automatic_items(row))
    row.report = 'invalid'
    assert not list(automatic_items(row))
    row = session()
    row.report_status = 'pending'
    assert not list(automatic_items(row))
    row = session()
    row.scoring_rubric = {'scale': {'max_score': 100}}
    assert not list(automatic_items(row))


def test_unauthorized_association_and_detail():
    asyncio.run(_check_access())


async def _check_access():
    db = AsyncMock()
    db.get.return_value = NS(user_id=5)
    with pytest.raises(NotFoundError):
        await LearningNoteService.create_note(db, 4, '标题', interview_id=9)
    db.commit.assert_not_called()
    db.scalar.return_value = None
    with pytest.raises(NotFoundError):
        await mistake_detail(db, 4, 50)


def test_detail_ignores_invalid_evidence_and_unrelated_fields():
    row = session(evaluation={'dimension_scores': [None, {}, {
        'name': '技术准确性', 'score': 0, 'private': 'ignore',
        'evidence': [None, {'quote': '示例', 'extra': 1}],
        'missing_evidence': [None, {'description': False}], 'improvement_actions': 'invalid',
    }]})
    detail, = automatic_items(row, 50)
    assert detail['dimensions'] == [dict(name='技术准确性', score=0, evidence=[{'quote': '示例'}],
                                        missing_evidence=[], improvement_actions=[])]
