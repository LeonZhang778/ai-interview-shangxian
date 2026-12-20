import json
from datetime import datetime, timedelta, timezone
from types import SimpleNamespace
from unittest.mock import AsyncMock
import asyncio

import pytest

from app.modules.interview.practice_evaluation import validate_evaluation
from app.modules.learning import practice
from app.modules.interview.tasks import practice as worker


def payload():
    return dict(accuracy=dict(score=7.1, quote='等待', reason='合理'),
                coverage=dict(score=6, quote='回源', reason='需补充异常'),
                clarity=dict(score=8, quote='再回源', reason='顺序清楚'), improvement='解释等待超时。')


def test_score_and_exact_locations():
    answer = '🔑先等待，再回源。'
    result = validate_evaluation('```json\n'+json.dumps(payload())+'\n```', answer)
    assert result['version']=='practice-v1' and result['score']==7 and result['max_score']==10
    for d in result['dimensions']:
        assert d['quote']==answer[d['start']:d['end']]


@pytest.mark.parametrize('bad', [True, None, '7', -1, 10.1, 1.23, float('nan'), float('inf')])
def test_strict_score(bad):
    data = payload()
    data['accuracy']['score'] = bad
    with pytest.raises(ValueError):
        validate_evaluation(json.dumps(data), '先等待，再回源。')


@pytest.mark.parametrize('change', [{'quote':'原答内容'}, {'quote':'  '}, {'reason':' '}, {'unknown':'x'}])
def test_missing_or_invalid_evidence(change):
    data = payload()
    data['coverage'].update(change)
    with pytest.raises(ValueError):
        validate_evaluation(json.dumps(data), '先等待，再回源。')


def test_deadline_and_private_receipt():
    now = datetime.now(timezone.utc)
    row = SimpleNamespace(id=1, source_message_id=3, status='running', generation=3, answer='answer',
                          created_at=now, deadline_at=now-timedelta(seconds=1), retry_at=None)
    state = practice._public(row)
    assert state['status']=='failed' and state['error_code']=='timeout' and state['retries_left']==0
    assert 'evaluation' not in state
    row.status = 'completed'
    row.evaluation = {'receipt': {'tokens':12}, 'score':0}
    assert practice._public(row)['evaluation']=={'score':0}


@pytest.mark.parametrize('exc,code', [(ValueError(), 'invalid_output'), (asyncio.TimeoutError(), 'timeout'),
                                     (ConnectionError(), 'provider')])
def test_task_errors(monkeypatch, exc, code):
    deadline = datetime.now(timezone.utc)+timedelta(seconds=20)
    claim = AsyncMock(return_value=('题目', '新答', deadline))
    monkeypatch.setattr(worker, 'transition', claim)
    monkeypatch.setattr(worker, 'evaluate', AsyncMock(side_effect=exc))
    assert asyncio.run(worker.process(5,1))==code
    assert claim.await_count==2 and claim.await_args.kwargs=={'result':None,'error':code}


def test_duplicate_delivery(monkeypatch):
    monkeypatch.setattr(worker, 'transition', AsyncMock(return_value=None))
    monkeypatch.setattr(worker, 'evaluate', AsyncMock())
    assert asyncio.run(worker.process(5,1))=='skipped'
    worker.evaluate.assert_not_called()

@pytest.mark.parametrize('generation', [1, 2, 3])
def test_model_choice_and_payload(monkeypatch, generation):
    from unittest.mock import Mock
    from app.modules.interview import practice_evaluation as grading
    providers = [{'selected_model': 'deepseek-v4.1-flash'}, {'selected_model': 'second'}]
    config = providers[(generation - 1) % 2]
    answer = '先等待，再回源。'
    response = SimpleNamespace(choices=[SimpleNamespace(finish_reason='stop', message=SimpleNamespace(
        content=json.dumps(payload())))], usage=SimpleNamespace(total_tokens=42), id='test-receipt')
    create = AsyncMock(return_value=response)
    context = AsyncMock()
    context.__aenter__.return_value.chat.completions.create = create
    client = Mock()
    client.return_value.with_options.return_value = context
    record = AsyncMock()
    monkeypatch.setattr(grading, '_get_active_providers', AsyncMock(return_value=providers))
    monkeypatch.setattr(grading, '_get_client', client)
    monkeypatch.setattr(grading, '_record_provider_call', record)
    result = asyncio.run(grading.evaluate('题目', answer, generation))
    client.assert_called_once_with(config)
    client.return_value.with_options.assert_called_once_with(max_retries=0, timeout=45)
    record.assert_awaited_once_with(config, 'success')
    assert create.await_count == 1
    params = create.await_args.kwargs
    assert params['model'] == config['selected_model']
    assert params['extra_body'] == ({} if generation == 2 else {'thinking': {'type': 'disabled'}})
    assert json.loads(params['messages'][1]['content']) == {'question':'题目', 'answer':answer}
    assert result['receipt']['tokens'] == 42 and 'test-receipt' not in str(result)
