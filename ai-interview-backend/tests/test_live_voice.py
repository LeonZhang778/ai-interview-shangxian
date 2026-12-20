"""Realtime interview API through the real protocol adapter, with local-only I/O."""
import asyncio
import base64
import json
from contextlib import asynccontextmanager, contextmanager
from types import SimpleNamespace
from unittest.mock import AsyncMock, Mock

import pytest
from fastapi import FastAPI
from fastapi.testclient import TestClient

from app.api.client.v1 import interview, live_voice as gateway
from app.infrastructure.ai import realtime
from app.infrastructure.ai.realtime import seeduplex as doubao
from app.models.interview import Interview
from app.modules.interview import service, voice
from app.shared.exceptions.http import ValidationError

pytestmark = pytest.mark.unit
BASE = '/api/v1/interviews'
ROOM = BASE + '/42/live'
PCM = bytes(640)


class Vendor:
    def __init__(self):
        self.events = asyncio.Queue()
        self.sent = []
        self.closed = False

    def emit(self, kind, **data):
        self.events.put_nowait(json.dumps({'type': kind, **data}))

    async def recv(self):
        return await self.events.get()

    async def send(self, raw):
        event = json.loads(raw)
        self.sent.append(event)
        kind = event['type']
        if kind == 'session.create':
            self.emit('session.created')
        elif kind == 'session.close':
            self.emit('session.closed')
        elif kind == 'speech_text_buffer.commit':
            rid = event['speech_id']
            self.emit('response.output_audio.started', response_id=rid, tts_type='chat_tts_text')
            self.emit('response.output_audio.delta', event_id='packet', delta=base64.b64encode(PCM).decode())
            self.emit('response.output_audio.done', response_id=rid)
            self.emit('response.done', response_id=rid)
        elif kind == 'response.cancel':
            self.emit('response.canceled')
        elif kind == 'input_audio_buffer.append':
            code = base64.b64decode(event['audio'])[0]
            if code == 0:
                self.emit(doubao.ASR + 'started')
                self.emit(doubao.ASR + 'delta', item_id='1', delta='负责')
            elif code == 13:
                self.emit(doubao.ASR + 'started', item_id='13')
            elif code in (14, 15, 16):
                self.emit(doubao.ASR + 'delta', item_id='1', delta='负责' + '订单系统'[:code - 13])
            elif code == 17:
                self.emit(doubao.ASR + 'completed', item_id='13', transcript='下一题。')
            elif code >= 20:
                transcript, reply = {
                    20: ('Hello，面试官！', '你好，听得到你的声音。'),
                    21: ('能回答我的问题吗？', '当然，你想问什么？'),
                    22: ('能解释一下职责吗？', '就是你在项目里具体负责的事情。'),
                    23: ('我负责订单和支付，成功率提升了百分之五。', '谢谢，我们聊下一个问题。'),
                    24: ('我们覆盖了重复请求、超时和失败重试。', '谢谢，今天的面试就到这里。'),
                    25: ('让我想想。', '我们聊下一个问题。'),
                    26: ('我负责订单。', '我们聊下一个问题。'),
                    27: ('我负责支付。', '好的，本次面试到此结束，祝你一切顺利！'),
                    28: ('能解释一下职责吗？', '主要负责支付。感谢你的时间，那今天就聊到这里吧。'),
                    29: ('回答完毕。', '谢谢，今天的面试就到这里。'),
                    30: ('我负责架构。', '那我们今天的面试就结束了，再见！'),
                    31: ('我负责开发。', '这道题到此结束。'),
                }[code]
                rid = str(code)
                if code == 26:
                    self.emit(doubao.ASR + 'started', item_id=rid)
                else:
                    self.emit(doubao.ASR + 'completed', item_id=rid, transcript=transcript)
                self.emit('response.output_audio.started', response_id=rid, tts_type='chat')
                if code == 21:
                    self.emit('response.done', response_id='20')  # Previous response, after new audio started.
                self.emit('response.output_audio.delta', delta='YWJj')
                self.emit('response.output_text.delta', response_id=rid, delta=reply[:3])
                if code == 27:
                    self.emit('response.output_audio.done', response_id=rid)
                self.emit('response.output_text.done', response_id=rid, text=reply)
                if code not in (27, 30):
                    self.emit('response.output_audio.done', response_id=rid)
                if code == 26:
                    self.emit(doubao.ASR + 'completed', item_id=rid, transcript=transcript)
                # No response.done: native speech and the handoff must still work.
            elif code == 5:
                self.emit(doubao.ASR + 'failed', item_id='1')
            else:
                text = {1: '负责订单', 2: '实现支付', 3: '下一题。', 4: '再说一遍！',
                        6: '给我一点提示。', 7: '我有点紧张', 8: '能听到。', 9: '让我想想。',
                        10: '我负责处理订单的支付回调', 11: '我负责订单支付的回调处理',
                        12: '先读取缓存然后', 18: 'Hello，听得到吗？', 19: '跳过这题。'}[code]
                self.emit(doubao.ASR + 'completed', item_id=str(code), transcript=text)
                if code in (10, 11):
                    question = '你是如何处理支付回调重复通知的？' if code == 10 else '这题给你八分，支付怎么做的？'
                    self.emit('response.output_audio.started', response_id='auto', tts_type='chat')
                    self.emit('response.output_audio.delta', response_id='auto', delta='YWJj')
                    self.emit('response.output_text.done', response_id='auto', text=question)
                    self.emit('response.output_audio.done', response_id='auto')
                    self.emit('response.done', response_id='auto')

    async def close(self):
        self.closed = True


@pytest.fixture
def env(monkeypatch):
    row = Interview(id=42, user_id=7, status='in_progress', current_question_index=0, total_questions=2,
                    questions_data=[{'question': '介绍你的项目？', '_voice': {'revision': 0, 'realtime': True}},
                                    {'question': '测试是怎么做的？'}])
    result = Mock()
    result.scalar_one_or_none.return_value = row
    result.scalars.return_value.all.return_value = []
    db = Mock(execute=AsyncMock(return_value=result), commit=AsyncMock(), rollback=AsyncMock())
    user = SimpleNamespace(id=7, is_active=True)
    store = {}
    lock = Mock(acquire=AsyncMock(return_value=True), release=AsyncMock())

    async def put(key, value, ex):
        assert ex == (604800 if key.startswith('voice:lines:') else 30)
        store[key] = value

    @asynccontextmanager
    async def session():
        yield db

    for module in (gateway, gateway.room, realtime):
        monkeypatch.setattr(module, 'async_session', session)
    for module in (gateway, interview):
        monkeypatch.setattr(module, 'check_ai_rate_limit', AsyncMock())
    monkeypatch.setattr(gateway.redis_client, 'redis', Mock(set=put, get=AsyncMock(side_effect=store.get), lock=Mock(return_value=lock),
                        getdel=AsyncMock(side_effect=lambda key: store.pop(key, None))))
    monkeypatch.setattr(gateway.user_repository, 'get_by_id', AsyncMock(return_value=user))
    config = SimpleNamespace(provider_type='realtime_voice', selected_model=doubao.MODEL, base_url=doubao.URL,
                             extra_headers=None, api_key='test-only', extra_options={'protocol': 'seeduplex'})
    providers = AsyncMock(return_value=[config])
    monkeypatch.setattr(realtime.ai_provider_repository, 'list_active', providers)
    vendors = []

    async def connect(*args, **kwargs):
        vendors.append(Vendor())
        return vendors[-1]

    monkeypatch.setattr(doubao, '_DirectConnection', connect)
    monkeypatch.setattr(voice, 'dispatch_voice_report', AsyncMock())
    monkeypatch.setattr(voice.AIService, '_chat', AsyncMock())
    app = FastAPI()
    app.include_router(interview.router, prefix=BASE)
    app.dependency_overrides[gateway.get_db] = lambda: db
    app.dependency_overrides[gateway.get_current_user] = lambda: user
    with TestClient(app) as client:
        yield SimpleNamespace(client=client, db=db, user=user, row=row, result=result, lock=lock,
                              vendors=vendors, providers=providers, config=config)


def ticket(env):
    response = env.client.post(ROOM + '/ticket')
    assert response.headers['cache-control'] == 'no-store'
    return response.json()['data']['ticket']


@contextmanager
def call(env):
    token = ticket(env)
    with env.client.websocket_connect(ROOM) as ws:
        ws.send_text(token)
        event = ws.receive_json()
        assert event['type'] == 'session.ready' and '_guidance' not in event['state']
        assert ws.receive_bytes() == PCM
        assert ws.receive_json()['type'] == 'assistant.audio_done'
        yield ws, event['state']


def test_capability_and_ticket_guards(env):
    url = BASE + '/voice-capabilities'
    assert env.client.get(url).json()['data'] == {'realtime': True}
    env.config.api_key = ''
    assert env.client.get(url).json()['data'] == {'realtime': False}
    env.providers.return_value = []
    assert env.client.get(url).json()['data'] == {'realtime': False}
    env.row.questions_data[0]['_voice'].pop('realtime')
    assert env.client.post(ROOM + '/ticket').status_code == 400
    env.result.scalar_one_or_none.return_value = None
    assert env.client.post(ROOM + '/ticket').status_code == 404
    assert not env.vendors


@pytest.mark.parametrize('reason', ['inactive', 'locked', 'missing'])
def test_rechecks_account_room_and_one_time_token(env, reason):
    token = ticket(env)
    if reason == 'inactive':
        env.user.is_active = False
    elif reason == 'locked':
        env.lock.acquire.return_value = False
    else:
        env.result.scalar_one_or_none.return_value = None
    for attempt in range(2):
        with env.client.websocket_connect(ROOM) as ws:
            ws.send_text(token)
            event = ws.receive_json()
            assert event['type'] == 'error'
            if attempt:
                assert '凭证' in event['message']
    assert not env.vendors
    assert env.lock.release.await_count == int(reason != 'locked')


def test_question_audio_control_and_pending_protection(env):
    with call(env) as (ws, state):
        vendor = env.vendors[0]
        start, end = vendor.sent[1:3]
        assert start['type'] == 'speech_text_buffer.append' and end['type'] == 'speech_text_buffer.commit'
        assert start['speech_id'] == end['speech_id']
        assert start['text'] + end['text'] == state['opening'] == '你好，很高兴认识你。' + state['prompt']
        assert not any(key.startswith('_') for key in state)
        for command in ['next', 'finish']:
            ws.send_text(command)
            assert ws.receive_json()['type'] == 'notice'
        for command in ['mute', 'unmute', 'interrupt']:
            ws.send_text(command)
        assert ws.receive_json()['type'] == 'assistant.interrupted'
        assert [e['type'] for e in vendor.sent[-3:]] == [
            'input_audio_mute.commit', 'input_audio_unmute.commit', 'response.cancel']
        ws.send_bytes(PCM)
        assert ws.receive_json()['type'] == 'user.speech_started'
        assert ws.receive_json()['text'] == '负责'
        ws.send_text('skip')
        assert '转写' in ws.receive_json()['message']
        ws.send_bytes(bytes([5]) * 640)
        assert ws.receive_json()['type'] == 'user.transcript.failed'
        ws.send_text('skip')
        assert ws.receive_json()['state']['index'] == 1
    assert vendor.closed
    env.lock.release.assert_awaited_once()


def test_final_only_dedup_resume_voice_commands_and_confirmed_finish(env):
    with call(env) as (ws, _):
        ws.send_bytes(PCM)
        ws.receive_json()
        ws.receive_json()
        for code, draft in [(1, '负责订单'), (1, '负责订单'), (2, '负责订单\n实现支付')]:
            ws.send_bytes(bytes([code]) * 640)
            event = ws.receive_json()
            if event.get('duplicate'):
                assert code == 1 and event.pop('duplicate') is True and 'text' not in event
            else:
                assert event.pop('text') == draft.splitlines()[-1]
            assert event == {'type': 'user.transcript.final', 'id': str(code), 'draft': draft}
        assert env.db.commit.await_count == 2 and env.row.current_question_index == 0
        ws.send_bytes(bytes([4]) * 640)
        assert ws.receive_json()['draft'] == draft
        assert ws.receive_json()['state']['index'] == 0
    with call(env) as (ws, state):
        assert state['draft'] == draft
        ws.send_bytes(bytes([3]) * 640)
        assert ws.receive_json()['draft'] == draft
        assert ws.receive_json()['state']['index'] == 1
    assert env.db.add.call_args_list[0].args[0].content == draft
    with call(env) as (ws, state):
        assert not state['draft'] and state['last']
        ws.send_bytes(bytes([3]) * 640)
        ws.receive_json()
        assert '最后一题' in ws.receive_json()['message']
        voice.dispatch_voice_report.assert_not_awaited()
        ws.send_text('finish')
        assert ws.receive_json()['state']['finished']
        assert ws.receive()['code'] == 1000
    assert env.row.total_questions == 1 and env.row.report_status == 'pending'
    voice.dispatch_voice_report.assert_awaited_once_with(42)
    voice.AIService._chat.assert_not_awaited()
    assert env.client.post(ROOM + '/ticket').status_code == 400


@pytest.mark.parametrize('payload', ['fake answer', b'bad', PCM])
def test_never_accepts_typed_answers_invalid_audio_or_muted_audio(env, payload):
    assert env.client.post(BASE + '/42/voice-turn', json={'revision': 0, 'answer': 'typed'}).status_code == 400
    with call(env) as (ws, _):
        if payload == PCM:
            ws.send_text('mute')
        (ws.send_text if isinstance(payload, str) else ws.send_bytes)(payload)
        assert ws.receive_json()['type'] == 'error'
    assert env.row.current_question_index == 0 and env.vendors[0].closed
    env.db.add.assert_not_called()


def test_stale_revision_and_length_limit(env):
    for revision, text in [(1, '过期'), (0, '长' * 15001)]:
        with pytest.raises(ValidationError):
            asyncio.run(gateway.room.append_transcript(7, 42, revision, text))
    with pytest.raises(ValidationError):
        asyncio.run(gateway.room.save_guidance(7, 42, 1, {'used': ['过期']}))
    assert 'guidance' not in env.row.questions_data[0]['_voice']
    assert 'draft' not in env.row.questions_data[0]['_voice']
    assert gateway.room.spoken_control('我不会直接跳到下一题') is None
    assert gateway.room.spoken_control('结束面试') is None


@pytest.mark.parametrize('mode, live', [('voice', True), ('voice', False), ('text', False)])
def test_start_and_reopen_preserve_selected_mode(env, monkeypatch, mode, live):
    resume = SimpleNamespace(status='completed', parsed_content='{}')
    monkeypatch.setattr(service.resume_repository, 'get_by_id_for_user', AsyncMock(return_value=resume))
    monkeypatch.setattr(service.interview_repository, 'count_in_progress', AsyncMock(return_value=0))
    monkeypatch.setattr(service.evaluation_service, 'get_current_rubric', AsyncMock(return_value={'version': '1'}))
    monkeypatch.setattr(service.interview_gap_service, 'analyze', AsyncMock(return_value=('not_requested', None)))
    generate = AsyncMock(return_value=['First?', 'Second?', 'Third?'])
    monkeypatch.setattr(service.AIService, 'generate_questions', generate)
    monkeypatch.setattr(service.AIService, '_chat', AsyncMock(return_value={
        'items': [{'index': 0, 'questions': ['First?']}, {'index': 1, 'questions': ['Second?']},
                  {'index': 2, 'questions': ['Third?']}],
    }))
    env.db.flush = AsyncMock()
    payload = {'mode': mode, 'resume_id': 8, 'total_questions': 3}
    env.providers.return_value = []
    if live:
        payload['realtime'] = True
        assert env.client.post(BASE + '/start', json=payload).status_code == 400
        generate.assert_not_awaited()
        env.providers.return_value = [env.config]
    assert env.client.post(BASE + '/start', json=payload).status_code == 200
    created = env.db.add.call_args_list[0].args[0]
    env.result.scalar_one_or_none.return_value = created
    env.result.scalars.return_value.all.return_value = [env.db.add.call_args_list[1].args[0]]
    env.providers.return_value = [] if live else [env.config]
    data = env.client.get(BASE + '/42/messages').json()['data']
    assert data['mode'] == mode and data['realtime'] is live
    assert data['total_questions'] == 3 and data['items'][0]['content'] == 'First?'
    assert (data['voice'] is not None) == (mode == 'voice')

@pytest.fixture
def clock(monkeypatch):
    now = 100
    monkeypatch.setattr(gateway, 'monotonic', lambda: now)

    def advance(seconds):
        nonlocal now
        now += seconds
    return advance


def sync_socket(ws):
    ws.send_text('ping')
    assert ws.receive_json()['type'] == 'pong'


def listen(ws):
    ws.send_text('listening')
    sync_socket(ws)


def cue_after(ws, clock, delay, kind):
    clock(delay)
    # The relay polls at most every 250 ms. A ping bounds receive even on a missed cue.
    import time
    time.sleep(.32)
    ws.send_text('ping')
    event = ws.receive_json()
    assert event['type'] == 'assistant.cue' and event['kind'] == kind
    assert ws.receive_bytes() == PCM
    assert ws.receive_json()['type'] == 'assistant.audio_done'
    assert ws.receive_json()['type'] == 'pong'
    return event['text']


def say(ws, code):
    ws.send_bytes(bytes([code]) * 640)
    event = ws.receive_json()
    assert event['type'] == 'user.transcript.final'
    return event['draft']


def test_empty_question_audio_does_not_block_listening_or_next_cue(env, clock, monkeypatch):
    emit = Vendor.emit

    def skip_first_packet(self, kind, **data):
        if kind == 'response.output_audio.delta':
            monkeypatch.setattr(Vendor, 'emit', emit)
            return
        emit(self, kind, **data)

    monkeypatch.setattr(Vendor, 'emit', skip_first_packet)
    token = ticket(env)
    with env.client.websocket_connect(ROOM) as ws:
        ws.send_text(token)
        assert ws.receive_json()['type'] == 'session.ready'
        assert ws.receive_json()['type'] == 'assistant.audio_done'
        listen(ws)
        cue_after(ws, clock, 16, 'check')
        ws.send_text('skip')
        assert ws.receive_json()['type'] == 'session.advanced'
        assert ws.receive()['code'] == 1000


def test_wait_for_local_playback_mute_and_pause_without_advance(env, clock):
    with call(env) as (ws, _):
        clock(30)
        listen(ws)
        ws.send_text('mute')
        sync_socket(ws)
        clock(35)
        ws.send_text('unmute')
        listen(ws)
        cue_after(ws, clock, 16, 'check')
        clock(28)
        listen(ws)
        assert say(ws, 8) == ''
        listen(ws)
        clock(31)
        sync_socket(ws)
        cue_after(ws, clock, 5, 'check')
        listen(ws)
        clock(26)
        assert ws.receive_json()['type'] == 'session.paused'
        assert ws.receive()['code'] == 1000
    assert env.row.status == 'in_progress' and env.row.current_question_index == 0
    env.db.add.assert_not_called()
    voice.dispatch_voice_report.assert_not_awaited()


def repeat_and_close(ws):
    ws.send_text('repeat')
    event = ws.receive_json()
    assert event['type'] == 'session.advanced'
    assert event['state']['index'] == 0 and '_guidance' not in event['state']
    assert ws.receive()['code'] == 1000


def test_help_and_nervousness_preserved_as_private_interactions(env):
    with call(env) as (ws, state):
        assert not state['draft'] and say(ws, 6) == ''
        assert env.row.questions_data[0]['_voice']['reviews']['0']['events'][-1]['kind'] == 'interaction'
        assert say(ws, 7) == ''
        repeat_and_close(ws)
    assert 'guidance' not in env.row.questions_data[0]['_voice']
    env.db.add.assert_not_called()


def receive_probe(ws):
    assert ws.receive_bytes() == b'abc'
    assert ws.receive_json() == {'type': 'assistant.text.final', 'id': 'auto', 'text': '你是如何处理支付回调重复通知的？'}
    assert ws.receive_json()['type'] == 'assistant.audio_done'


def test_natural_model_followup_is_spoken_without_fixed_probe_filter(env):
    with call(env) as (ws, state):
        draft = say(ws, 10)
        receive_probe(ws)
        sent = env.vendors[-1].sent
        commits = [event for event in sent if event['type'] == 'speech_text_buffer.commit']
        assert len(commits) == 1  # Only the opening uses scripted speech.
        assert env.row.questions_data[0]['_voice']['draft'] == draft
        assert env.row.current_question_index == state['index']
        assert say(ws, 2) == draft + '\n实现支付'
        ws.send_text('next')
        assert ws.receive_json()['state']['index'] == 1
        assert ws.receive()['code'] == 1000
    voice.AIService._chat.assert_not_awaited()
    assert env.db.add.call_args_list[0].args[0].content == draft + '\n实现支付'


def test_natural_handoff_only_after_an_answer_and_not_a_followup():
    closes = gateway.room.closes_topic
    assert closes('谢谢，我们聊下一个问题。', 'answer', False)
    assert closes('好，咱们换个话题。', 'decline', False)
    assert closes('今天的面试就到这里。', 'answer', True)
    assert not closes('我们先不聊下一个问题。', 'answer', False)
    assert not closes('我们聊下一个问题？', 'answer', False)
    assert not closes('我们聊下一个问题。', 'question', False)
    assert not closes('我们聊下一个问题。', 'unfinished', False)
    assert not closes('今天的面试就到这里。', 'answer', False)
    assert not closes('你用什么来判断是否重复？', 'answer', True)


def test_pending_asr_cancels_reply_and_candidate_can_resume(env, clock):
    with call(env) as (ws, _):
        draft = say(ws, 10)
        receive_probe(ws)
        listen(ws)
        clock(3)
        ws.send_bytes(PCM)
        assert ws.receive_json()['type'] == 'user.speech_started'
        assert ws.receive_json()['type'] == 'user.transcript.delta'
        listen(ws)
        for code in (14, 15, 16):
            clock(8)
            ws.send_bytes(bytes([code]) * 640)
            assert ws.receive_json()['snapshot'] is True
        clock(2)
        sync_socket(ws)
        ws.send_bytes(bytes([5]) * 640)
        assert ws.receive_json()['type'] == 'user.transcript.failed'
        assert say(ws, 9) == draft
        listen(ws)
        clock(2)
        import time
        time.sleep(.32)
        sync_socket(ws)
        assert say(ws, 7) == draft
        repeat_and_close(ws)

def test_missing_asr_completion_recovers_without_appending_or_running_stale_commands(env, clock):
    import time
    with call(env) as (ws, _):
        draft = say(ws, 2)
        for code, delay, item in [(13, 6, '13'), (0, 11, '1')]:
            ws.send_bytes(bytes([code]) * 640)
            assert ws.receive_json()['type'] == 'user.speech_started'
            if not code:
                assert ws.receive_json()['type'] == 'user.transcript.delta'
            ws.send_text('next')
            assert '转写' in ws.receive_json()['message']
            clock(delay)
            time.sleep(.32)
            ws.send_text('ping')
            result = ws.receive_json()
            assert result['type'] == 'user.transcript.failed' and result['id'] == item
            assert '未保存' in result['message']
            assert ws.receive_json()['type'] == 'pong'
            listen(ws)
        ws.send_bytes(bytes([17]) * 640)  # delayed next command
        ws.send_bytes(bytes([1]) * 640)  # delayed answer
        assert say(ws, 19) == draft
        assert '已有回答' in ws.receive_json()['message']
        ws.send_text('next')
        assert ws.receive_json()['state']['index'] == 1
        assert ws.receive()['code'] == 1000
    assert env.db.add.call_args_list[0].args[0].content == draft


def test_sound_check_is_an_interaction_and_answer_transcript_is_preserved(env):
    with call(env) as (ws, _):
        assert say(ws, 18) == ''
        assert say(ws, 1) == '负责订单'
        ws.send_bytes(bytes([14]) * 640)
        assert say(ws, 2) == '负责订单\n实现支付'
        repeat_and_close(ws)
    assert [e['kind'] for e in env.row.questions_data[0]['_voice']['reviews']['0']['events']] == [
        'interaction', 'answer', 'answer']




def test_private_transcript_survives_reconnect_without_canned_cues(env):
    with call(env) as (ws, _):
        assert say(ws, 6) == ''
        assert say(ws, 6) == ''  # duplicate final
        first = say(ws, 10)
        receive_probe(ws)
        repeat_and_close(ws)
    with call(env) as (ws, state):
        assert 'reviews' not in state and state['draft'] == first
        assert say(ws, 2) == first + '\n实现支付'
        ws.send_text('next')
        assert ws.receive_json()['state']['index'] == 1
    events = env.row.questions_data[0]['_voice']['reviews']['0']['events']
    assert [event['kind'] for event in events] == ['interaction', 'answer', 'probe', 'answer']
    assert env.db.add.call_args_list[0].args[0].content == first + '\n实现支付'


def native_reply(ws, code):
    assert ws.receive_bytes() == b'abc'
    delta = ws.receive_json()
    assert delta['type'] == 'assistant.text.delta'
    final = ws.receive_json()
    assert final['type'] == 'assistant.text.final' and final['text'].startswith(delta['text'])
    assert ws.receive_json() == {'type': 'assistant.audio_done', 'id': str(code)}
    return final['text']


def test_direct_dialogue_then_automatic_advance_and_final_report(env):
    with call(env) as (ws, _):
        for code, expected in [(20, '听得到'), (21, '当然'), (22, '具体负责'), (25, '下一个问题')]:
            assert say(ws, code) == ''
            assert expected in native_reply(ws, code)
            sync_socket(ws)
        draft = say(ws, 23)
        assert draft.startswith('我负责订单') and '解释' not in draft
        native_reply(ws, 23)
        handoff = ws.receive_json()
        assert handoff['type'] == 'assistant.handoff'
        listen(ws)
        ws.send_text('played:stale')
        sync_socket(ws)
        assert env.row.current_question_index == 0
        ws.send_text('played:' + handoff['token'])
        assert ws.receive_json()['state']['index'] == 1
        assert ws.receive()['code'] == 1000
    assert env.db.add.call_args_list[0].args[0].content == draft
    with call(env) as (ws, state):
        assert state['last'] and not state['draft']
        assert say(ws, 24).startswith('我们覆盖')
        native_reply(ws, 24)
        token = ws.receive_json()['token']
        voice.dispatch_voice_report.assert_not_awaited()
        ws.send_text('played:' + token)
        assert ws.receive_json()['state']['finished']
        assert ws.receive()['code'] == 1000
    voice.dispatch_voice_report.assert_awaited_once_with(42)


def test_late_asr_and_interrupted_handoff_never_submit(env):
    with call(env) as (ws, _):
        ws.send_bytes(bytes([26]) * 640)
        assert ws.receive_json()['type'] == 'user.speech_started'
        native_reply(ws, 26)
        assert ws.receive_json()['draft'] == '我负责订单。'
        token = ws.receive_json()['token']
        ws.send_text('playback.stopped')
        ws.send_text('played:' + token)
        sync_socket(ws)
        assert say(ws, 2) == '我负责订单。\n实现支付'
        repeat_and_close(ws)
    env.db.add.assert_not_called()


@pytest.mark.parametrize('reply,mode,last,expected', [
    ('接下来我们看下一道题。', 'answer', False, True),
    ('好的，进入下一题吧。', 'decline', False, True),
    ('我们先不聊下一个问题。', 'answer', False, False),
    ('我们聊下一个问题好吗', 'answer', False, False),
    ('我们聊下一个问题。', 'question', False, False),
    ('我们聊下一个问题。', 'unfinished', False, False),
    ('感谢你的时间，本次面试到此结束。', 'answer', True, True),
    ('今天的面试就到这里。', 'answer', False, False),
])
def test_spoken_handoff_is_not_a_question_or_a_negation(reply, mode, last, expected):
    assert gateway.room.closes_topic(reply, mode, last) is expected


def test_opening_keeps_the_question_on_topic():
    prompt = '在多实例并行处理请求时，' * 8 + '你如何保证幂等性？'
    assert gateway.room.opening({'prompt': prompt + '还要如何监控？', 'index': 1}) == prompt


def finish_handoff(ws):
    ws.send_text('ping')
    event = ws.receive_json()
    assert event['type'] == 'assistant.handoff' and event['action'] == 'finish'
    assert ws.receive_json()['type'] == 'pong'
    return 'played:' + event['token']


def test_explicit_early_goodbye_late_final_and_muted_playback(env):
    with call(env) as (ws, state):
        assert not state['last']
        draft = say(ws, 27)
        assert ws.receive_bytes() == b'abc'
        assert ws.receive_json()['type'] == 'assistant.text.delta'
        assert ws.receive_json()['type'] == 'assistant.audio_done'
        assert ws.receive_json()['type'] == 'assistant.text.final'
        receipt = finish_handoff(ws)
        ws.send_text('mute')
        ws.send_text('played:wrong')
        sync_socket(ws)
        assert env.row.status == 'in_progress'
        ws.send_text(receipt)
        assert ws.receive_json()['state']['finished']
        assert ws.receive()['code'] == 1000
    assert env.row.total_questions == 1 and env.row.report_status == 'pending'
    assert env.db.add.call_args_list[0].args[0].content == draft
    voice.dispatch_voice_report.assert_awaited_once_with(42)


@pytest.mark.parametrize('code', [28, 29])
def test_final_goodbye_after_question_or_spoken_control(env, code):
    env.row.current_question_index = 1
    with call(env) as (ws, _):
        draft = say(ws, 1)
        assert say(ws, code) == draft
        if code == 29:
            assert '自动挂断' in ws.receive_json()['message']
        native_reply(ws, code)
        ws.send_text(finish_handoff(ws))
        assert ws.receive_json()['state']['finished']
        assert ws.receive()['code'] == 1000
    assert env.db.add.call_args_list[0].args[0].content == draft
    voice.dispatch_voice_report.assert_awaited_once_with(42)


def test_goodbye_without_provider_done_still_requires_playback(env, clock):
    import time
    with call(env) as (ws, _):
        say(ws, 30)
        assert ws.receive_bytes() == b'abc'
        assert ws.receive_json()['type'] == 'assistant.text.delta'
        assert ws.receive_json()['type'] == 'assistant.text.final'
        sync_socket(ws)
        clock(3)
        time.sleep(.32)
        receipt = finish_handoff(ws)
        assert env.row.status == 'in_progress'
        ws.send_text(receipt)
        assert ws.receive_json()['state']['finished']
        assert ws.receive()['code'] == 1000
    voice.dispatch_voice_report.assert_awaited_once_with(42)


@pytest.mark.parametrize('interrupt', ['playback.stopped', 'speech'])
def test_interrupted_goodbye_does_not_finish(env, interrupt):
    with call(env) as (ws, _):
        say(ws, 24)
        native_reply(ws, 24)
        receipt = finish_handoff(ws)
        if interrupt == 'speech':
            ws.send_bytes(bytes([0]) * 640)
            assert ws.receive_json()['type'] == 'user.speech_started'
            assert ws.receive_json()['type'] == 'user.transcript.delta'
            say(ws, 1)
        else:
            ws.send_text(interrupt)
        ws.send_text(receipt)
        sync_socket(ws)
        say(ws, 31)
        native_reply(ws, 31)
        sync_socket(ws)
        repeat_and_close(ws)
    assert env.row.status == 'in_progress'
    voice.dispatch_voice_report.assert_not_awaited()


@pytest.mark.parametrize('reply', [
    '这道题，我们就聊到这里。', '今天的面试就到这里，你还有什么想问的',
    '谢谢！', '本次面试还没有结束。', '今天的面试就到这里，可以吗？', '面试结束后会通知你。',
    '如果面试到此结束，你觉得怎么样？', '这个问题就到这里。', '面试结束了吗', '我们先不结束面试。',
    '面试到此结束。还有什么问题吗？', '上次的面试结束了。', '今天的面试结束前还有一个问题。',
])
def test_not_a_goodbye(reply):
    assert not gateway.room.ends_interview(reply, True)


def test_only_explicit_goodbye_can_end_before_last_question():
    state = {'index': 0, 'draft': '', 'last': False}
    assert not gateway.room.handoff_action('今天的面试就到这里。', 'question', state)
    state['draft'] = '我的回答'
    for text in ['今天就聊到这里。', '感谢你参加今天的面试，祝你好运，再见！']:
        assert not gateway.room.handoff_action(text, 'question', state)
        assert gateway.room.handoff_action(text, 'question', {**state, 'last': True}) == 'finish'


@pytest.mark.parametrize('reply', [
    '那今天我们的面试就先聊到这里了，非常感谢你的参与。', '这次模拟面试到此就结束了。',
    '好的，面试已经结束了，祝你接下来的求职顺利！', '那我们就结束今天的面试吧。',
    '今天的技术面试就进行到这里，感谢你的时间！', '咱们这场面试就到这儿啦！',
])
def test_explicit_signoff_variants(reply):
    assert gateway.room.ends_interview(reply, False)
