"""Voice round persistence and deferred evaluation (no external services)."""
import asyncio
import json
from contextlib import asynccontextmanager
from decimal import Decimal
from unittest.mock import AsyncMock, Mock

import pytest
from fastapi import BackgroundTasks

from app.models.interview import Interview
from app.models.interview_message import InterviewMessage
from app.modules.interview import voice
from app.modules.interview.graph.nodes import interview_nodes
from app.modules.report.repository import report_repository
from app.modules.report.service import InterviewReportService, interview_report_service
from app.schemas.client.interview import VoiceTurn
from app.shared.exceptions.http import NotFoundError, ValidationError


@pytest.fixture
def session(monkeypatch):
    interview = Interview(id=42, user_id=7, target_position='研发', current_question_index=0,
                          total_questions=3, status='in_progress', questions_data=[
                              {'question': '你做了什么？', '_voice': {'revision': 0}},
                              {'question': '遇到什么困难？'}, {'question': '如何改进？'},
                          ])
    row = Mock()
    row.scalar_one_or_none.return_value = interview
    db = Mock(execute=AsyncMock(return_value=row), scalar=AsyncMock(), commit=AsyncMock(),
              rollback=AsyncMock(), refresh=AsyncMock(), get=AsyncMock(return_value=interview))
    monkeypatch.setattr(voice.AIService, '_chat', AsyncMock(return_value='NEXT'))
    return db, interview, BackgroundTasks()


def submit(session, revision, action='answer', answer=''):
    db, interview, tasks = session
    turn = VoiceTurn(revision=revision, action=action, answer=answer)
    return asyncio.run(voice.submit_voice_turn(db, 7, interview.id, turn, tasks))


def test_probe_supplement_and_retry_share_one_unscored_message(session):
    db, interview, tasks = session
    voice.AIService._chat.return_value = '你是怎么确定缓存过期时间的？'
    first = submit(session, 0, answer='我负责缓存')
    assert first == dict(index=0, revision=1, prompt=voice.AIService._chat.return_value,
                         follow_up=True, finished=False)
    assert submit(session, 0, answer='重复的请求') == first
    db.add.assert_called_once()
    saved = db.add.call_args.args[0]
    db.scalar.return_value = saved
    assert submit(session, 1, 'supplement', '还负责压测')['follow_up']
    assert submit(session, 2, answer='按更新频率设置')['index'] == 1
    assert saved.content == '我负责缓存\n补充：还负责压测\n追问回答：按更新频率设置'
    assert saved.score is None and interview.overall_score is None and not tasks.tasks
    assert interview.questions_data[0]['question'].endswith('追问：' + first['prompt'])
    assert db.add.call_count == 2 and db.add.call_args.args[0].role == 'interviewer'
    voice.AIService._chat.assert_awaited_once()


def test_max_two_probes_and_natural_completion(session):
    db, interview, tasks = session
    voice.AIService._chat.side_effect = ['能举个例子吗？', '你怎么排查的？']
    for index in range(2):
        assert submit(session, 2 * index, answer='想不起来')['follow_up']
        db.scalar.return_value = db.add.call_args.args[0]
        assert submit(session, 2 * index + 1, 'skip')['index'] == index + 1
    assert submit(session, 4, answer='改进测试')['finished']
    assert voice.AIService._chat.await_count == 2
    assert interview.report_status == 'pending' and len(tasks.tasks) == 1


@pytest.mark.parametrize('reply', ['你得了8分，能补充吗？', '给你八分，为什么？', '还有吗？\n第二问？',
                                   '之前问过的问题？', '你做了什么？', TimeoutError()])
def test_discard_scores_repetition_and_provider_errors(session, reply):
    voice.AIService._chat.side_effect = [reply]
    assert asyncio.run(voice._probe('你做了什么？', '回答', ['之前问过的问题？'])) is None


def test_early_finish_dispatches_once_and_excludes_unstarted_questions(session, monkeypatch):
    db, interview, tasks = session
    enqueue = Mock(return_value=True)
    monkeypatch.setattr(interview_report_service, 'enqueue', enqueue)
    submit(session, 0, answer='我的工作内容')
    db.scalar.return_value = db.add.call_args_list[0].args[0]
    assert submit(session, 1, 'supplement', '扩容')['index'] == 1
    last = submit(session, 2, 'finish_supplement', '预热')
    assert last['finished'] and last['prompt'] is None
    assert submit(session, 2, 'finish_supplement', '预热') == last
    assert db.scalar.return_value.content == '我的工作内容\n补充：扩容\n补充：预热'
    assert len(interview.questions_data) == interview.total_questions == 1
    assert interview.report_status == 'pending' and interview.status == 'completed'
    assert len(tasks.tasks) == 1 and interview.overall_score is None
    enqueue.assert_not_called()
    asyncio.run(tasks())
    enqueue.assert_called_once_with(42)


@pytest.mark.parametrize('action', ['answer', 'finish', 'supplement'])
def test_reject_invalid_first_turn(session, action):
    db, interview, tasks = session
    with pytest.raises(ValidationError):
        submit(session, 0, action)
    db.rollback.assert_awaited_once()
    assert not tasks.tasks and voice.voice_state(interview)['revision'] == 0


def test_only_owned_voice_interview_can_receive_turns(session):
    db, interview, _ = session
    del interview.questions_data[0]['_voice']
    with pytest.raises(ValidationError):
        submit(session, 0, 'skip')
    db.execute.return_value.scalar_one_or_none.return_value = None
    with pytest.raises(NotFoundError):
        submit(session, 0, 'skip')
    statement = db.execute.call_args.args[0]
    assert 'interviews.user_id =' in str(statement) and 'FOR UPDATE' in str(statement)
    db.add.assert_not_called()


def test_dispatch_fallback_uses_new_session_and_marks_failure(monkeypatch):
    db = Mock()

    @asynccontextmanager
    async def open_session():
        yield db

    monkeypatch.setattr(voice, 'async_session', open_session)
    monkeypatch.setattr(interview_report_service, 'enqueue', Mock(return_value=False))
    generate = AsyncMock(side_effect=RuntimeError('unavailable'))
    failed = AsyncMock()
    monkeypatch.setattr(interview_report_service, 'generate_for_interview', generate)
    monkeypatch.setattr(interview_report_service, 'mark_failed', failed)
    asyncio.run(voice.dispatch_voice_report(42))
    generate.assert_awaited_once_with(db, 42)
    failed.assert_awaited_once_with(42)


@pytest.fixture
def completed(session, monkeypatch):
    db, interview, _ = session
    submit(session, 0, answer='我负责部署')
    submit(session, 1, 'finish', '网络波动')
    saved = [call.args[0] for call in db.add.call_args_list if call.args[0].role == 'candidate']
    assert [m.content for m in saved] == ['我负责部署', '网络波动']
    db.scalar.return_value = True
    db.commit.reset_mock()
    monkeypatch.setattr(report_repository, 'list_candidate_messages', AsyncMock(return_value=saved))
    monkeypatch.setattr(InterviewReportService, '_run_post_report_side_effects', AsyncMock())
    monkeypatch.setattr(voice.AIService, 'generate_report', AsyncMock(return_value={'summary': '复盘'}))
    evaluate = AsyncMock(side_effect=[dict(score=n, feedback='反馈', evaluation={}) for n in [8.5, 7.5]])
    monkeypatch.setattr(interview_nodes, 'evaluate_node', evaluate)
    return db, interview, evaluate


@pytest.mark.parametrize('content', ['我负责缓存\n追问回答：跳过', '不知道\n补充：想起来了，是用租约保证互斥'])
def test_short_multi_turn_answer_needs_full_evaluation(session, monkeypatch, content):
    db, interview, _ = session
    submit(session, 0, 'finish', content)
    message = db.add.call_args.args[0]
    monkeypatch.setattr(report_repository, 'list_candidate_messages', AsyncMock(return_value=[message]))
    received = []

    async def stream(**kwargs):
        received.append(kwargs['answer'])
        yield '反馈__EVALUATION_JSON__{"score": 8.5}'

    monkeypatch.setattr(voice.AIService, 'evaluate_answer_stream', stream)
    asyncio.run(voice.evaluate_voice_answers(db, interview, {}))
    assert received == [content] and message.score is not None


def test_over_limit_follow_up_can_still_be_skipped(session):
    db, interview, _ = session
    voice.AIService._chat.return_value = '你是怎么测试的？'
    submit(session, 0, answer='测试')
    db.scalar.return_value = InterviewMessage(content='答' * 15001)
    with pytest.raises(ValidationError, match='过长'):
        submit(session, 1, answer='性能压测')
    assert submit(session, 1, 'skip')['index'] == 1


def test_score_only_inside_report_and_ignore_duplicate_jobs(completed):
    db, interview, evaluate = completed
    assert asyncio.run(interview_report_service.generate_for_interview(db, 42))['status'] == 'generated'
    assert interview.overall_score == Decimal('8.0') and interview.report_status == 'ready'
    assert [item['score'] for item in json.loads(interview.report)['question_scores']] == [8.5, 7.5]
    assert '_voice' not in evaluate.await_args_list[0].args[0]['question_metadata']
    assert asyncio.run(interview_report_service.generate_for_interview(db, 42))['reason'] == 'already_ready'
    assert evaluate.await_count == 2
    db.commit.assert_awaited_once()


def test_busy_report_or_unavailable_evaluation_never_publishes_a_score(completed):
    db, interview, evaluate = completed
    db.scalar.return_value = False
    assert asyncio.run(interview_report_service.generate_for_interview(db, 42))['reason'] == 'in_progress'
    evaluate.assert_not_awaited()
    db.scalar.return_value = True
    evaluate.side_effect = [{'score': None}]
    with pytest.raises(RuntimeError, match='评估暂不可用'):
        asyncio.run(interview_report_service.generate_for_interview(db, 42))
    assert interview.report_status == 'pending' and interview.overall_score is None
    voice.AIService.generate_report.assert_not_awaited()
    db.commit.assert_not_awaited()


def test_realtime_scoring_and_owner_review_do_not_publish_private_dialogue(completed, monkeypatch):
    from app.modules.interview.service import InterviewService, interview_repository
    from app.modules.interview.voice_review import record_turn

    db, interview, evaluate = completed
    messages = asyncio.run(report_repository.list_candidate_messages(db, 42))
    state = interview.questions_data[0]['_voice']
    state.update(realtime=True, draft='我负责部署')
    record_turn(state, 0, 'answer')
    record_turn(state, 0, 'probe', '你怎么降低部署风险？')
    record_turn(state, 0, 'interaction', '让我想想')
    record_turn(state, 0, 'comfort', '慢慢来')
    record_turn(state, 0, 'hint', '想想出问题怎么办？')
    extra = '我做了灰度发布'
    state['draft'] += '\n' + extra
    record_turn(state, 0, 'answer')
    messages[0].content = state.pop('draft')
    offset = messages[0].content.index(extra)
    details = {'dimension_scores': [{'key': 'evidence', 'score': 8, 'evidence': [
        {'start': 0, 'end': 5, 'quote': '我负责部署', 'verified': True},
        {'start': offset, 'end': offset+len(extra), 'quote': extra, 'verified': True},
        {'start': offset, 'end': offset+len(extra), 'quote': '伪造的引用', 'verified': True},
    ], 'improvement_actions': ['说明回滚阈值']}]}
    evaluate.side_effect = [dict(score=8, feedback='补充了发布方式', evaluation=details),
                            dict(score=6, feedback='反馈', evaluation={})]
    monkeypatch.setattr(interview_repository, 'list_messages', AsyncMock(return_value=messages))
    assert asyncio.run(interview_report_service.generate_for_interview(db, 42))['status'] == 'generated'
    assert interview.overall_score == Decimal('7.0') and evaluate.await_count == 2
    received = evaluate.await_args_list[0].args[0]
    assert received['answer'] == '我负责部署\n我做了灰度发布' and received['multi_turn_answer']
    assert received['question_metadata']['_voice_cues'] == [
        {'类型': '追问', '内容': '你怎么降低部署风险？', '此前已答行数': 1},
        {'类型': '提示', '内容': '想想出问题怎么办？', '此前已答行数': 1},
    ]
    assert '让我想想' not in str(received) and '慢慢来' not in str(received)
    assert '_voice_cues' not in evaluate.await_args_list[1].args[0]['question_metadata']
    result = asyncio.run(InterviewService.get_report(db, 7, 42))['report']
    assert 'interviews.user_id =' in str(db.execute.call_args.args[0])
    assert result['voice_summary'] == {'questions': 1, 'probes': 1, 'answered': 1, 'hints': 1}
    review = result['question_scores'][0]['voice_review']
    assert [t['text'] for t in review['turns']] == [
        '我负责部署', '你怎么降低部署风险？', '让我想想', '慢慢来', '想想出问题怎么办？', extra]
    assert review['probe'] == {'question': '你怎么降低部署风险？', 'answered': True,
                               'quotes': [extra], 'actions': ['说明回滚阈值']}
    assert 'voice_review' not in result['question_scores'][1]
    shared = asyncio.run(InterviewService.get_shared_report(db, 'shared'))['report']
    assert shared == json.loads(interview.report)
    for private in ('voice_review', 'voice_summary', '让我想想', '慢慢来', '你怎么降低部署风险？'):
        assert private not in str(shared)
    messages[0].interview_id = 99
    unavailable = asyncio.run(InterviewService.get_report(db, 7, 42))['report']
    assert 'voice_summary' not in unavailable and 'voice_review' not in unavailable['question_scores'][0]


def test_unanswered_probe_incomplete_log_and_skip_never_invent_supplements():
    from app.modules.interview.voice_review import attach_voice_reviews, record_turn, scoring_context

    state = {'draft': '负责支付'}
    record_turn(state, 0, 'answer')
    record_turn(state, 0, 'probe', '怎么验证结果？')
    state.pop('draft')
    record_turn(state, 1, 'hint', '回想一下')
    report = {'question_scores': [{'question_index': i, 'source_status': 'validated', 'answer': a}
                                  for i, a in enumerate(['负责支付', '跳过'])]}
    report['question_scores'][0]['evaluation'] = {
        'dimension_scores': [{'evidence': 7, 'improvement_actions': '格式错误'}],
    }
    attach_voice_reviews(report, state)
    assert not report['question_scores'][0]['voice_review']['probe']['actions']
    assert report['voice_summary'] == {'questions': 2, 'probes': 1, 'answered': 0, 'hints': 1}
    assert report['question_scores'][0]['voice_review']['probe']['answered'] is False
    assert len(report['question_scores'][1]['voice_review']['turns']) == 1
    assert not scoring_context(state, 0, '不匹配')
    for _ in range(201):
        record_turn(state, 0, 'interaction', '嗯')
    assert len(state['reviews']['0']['events']) == 200
    assert not scoring_context(state, 0, '负责支付')


def test_voice_cues_are_scoped_to_the_current_scoring_prompt(monkeypatch):
    from app.infrastructure.redis.client import redis_client

    prompts = []

    async def chat(messages, **kwargs):
        prompts.append(messages)
        yield '__EVALUATION_JSON__{"score": 7}'

    async def score(metadata):
        return [chunk async for chunk in voice.AIService.evaluate_answer_stream(
            '项目经历？', '负责部署\n做了灰度', {}, [], rubric={'version': 1}, question_metadata=metadata,
        )]

    monkeypatch.setattr(voice.AIService, '_chat_stream', chat)
    monkeypatch.setattr(redis_client, 'get_llm_cache', AsyncMock(return_value=None))
    monkeypatch.setattr(redis_client, 'set_llm_cache', AsyncMock())
    cues = [{'类型': '追问', '内容': '如何降低风险？', '此前已答行数': 1}]
    asyncio.run(score({'_voice_cues': cues}))
    asyncio.run(score({}))
    assert '主答和补答合并评分一次' in prompts[0][0]['content']
    assert '提示内容不是候选人的贡献' in prompts[0][0]['content']
    assert '如何降低风险？' in prompts[0][1]['content']
    assert '_voice_cues' not in str(prompts[1]) and '如何降低风险？' not in str(prompts[1])
    keys = [call.args[1] for call in redis_client.get_llm_cache.await_args_list]
    assert len(keys) == 2 and keys[0] != keys[1]


def test_multi_probe_evidence_stays_with_its_own_supplement():
    from app.modules.interview.voice_review import attach_voice_reviews, record_turn

    state = {'draft': '负责支付'}
    record_turn(state, 0, 'answer')
    record_turn(state, 0, 'interaction', '请解释一下' * 60)
    quotes = []
    for question, reply in [('如何去重？', '唯一索引'), ('怎么验证？', '并发测试')]:
        record_turn(state, 0, 'probe', question)
        state['draft'] += '\n' + reply
        end = len(state['draft'])
        quotes.append({'verified': True, 'start': end - len(reply), 'end': end, 'quote': reply})
        record_turn(state, 0, 'answer')
    record_turn(state, 0, 'probe', '结果如何？')
    item = {'source_status': 'validated', 'question_index': 0, 'answer': state['draft'],
            'evaluation': {'dimension_scores': [{'evidence': quotes}]}}
    report = {'question_scores': [item]}
    attach_voice_reviews(report, state)
    review = item['voice_review']
    assert review['probe'] == review['probes'][0]
    assert [p['quotes'] for p in review['probes']] == [['唯一索引'], ['并发测试'], []]
    assert len(review['turns'][1]['text']) == 256
    assert report['voice_summary'] == {'probes': 3, 'answered': 2, 'hints': 0, 'questions': 1}
