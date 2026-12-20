"""Local-only voice checks: no vendor requests, database or Redis required."""
import asyncio
import base64
import json
import logging
from contextlib import asynccontextmanager
from datetime import datetime, timezone
from types import SimpleNamespace
from unittest.mock import AsyncMock, Mock

import pytest
from fastapi import FastAPI
from fastapi.testclient import TestClient

from app.api.backoffice.deps import get_current_admin
from app.api.backoffice.v1 import realtime_voice as gateway
from app.api.router_registry import get_backoffice_routes, register_routes
from app.infrastructure.ai import realtime
from app.infrastructure.ai.realtime import seeduplex as doubao
from app.models.ai_provider import AIProvider
from app.modules.backoffice.ai_provider import AIProviderService
from app.shared.exceptions.http import APIException

pytestmark = pytest.mark.unit
BASE = '/api/v1/backoffice/ai-providers'
VOICE = BASE + '/7/voice'
CONFIG = dict(name='Test voice', provider_type='realtime_voice', base_url=doubao.URL,
              api_key='sample-key', selected_model=doubao.MODEL, extra_options={'protocol': 'seeduplex'})


def provider(**changes):
    now = datetime.now(timezone.utc)
    return AIProvider(**(CONFIG | dict(id=7, is_active=False, priority=1, created_at=now, updated_at=now) | changes))


@pytest.mark.parametrize('changes', [
    {'base_url': 'wss://example.test'}, {'selected_model': 'custom'}, {'provider_type': 'text'},
    {'api_key': '********'}, {'api_key': 'bad\nkey'}, {'extra_headers': {'Authorization': 'other'}},
    {'extra_options': {'protocol': 'other'}}, {'extra_options': {'protocol': 'seeduplex', 'speed': True}},
    {'extra_options': {'protocol': 'seeduplex', 'voice': 'unknown'}},
    {'extra_options': {'protocol': 'seeduplex', 'loudness': 101}},
    {'extra_options': {'protocol': 'seeduplex', 'speed': -51}},
    {'extra_options': {'protocol': 'seeduplex', 'custom': 1}},
])
def test_reject_invalid_voice_config(changes):
    with pytest.raises(APIException):
        realtime.adapter_for(provider(**changes))


class Vendor:
    def __init__(self, fail=False):
        self.sent = []
        self.queue = asyncio.Queue()
        self.closed = False
        self.fail = fail

    def emit(self, kind, **payload):
        self.queue.put_nowait(json.dumps({'type': kind, **payload}))

    async def recv(self):
        return await self.queue.get()

    async def send(self, raw):
        event = json.loads(raw)
        self.sent.append(event)
        kind = event['type']
        if kind == 'session.create':
            if self.fail:
                self.emit('error', message='sample-key private vendor error')
            else:
                self.emit('session.created')
        elif kind == 'session.close':
            self.emit('session.closed')
        elif kind == 'response.cancel':
            self.emit('response.canceled')
        elif kind == 'input_audio_buffer.append':
            self.emit(doubao.ASR + 'started', item_id='u')
            self.emit(doubao.ASR + 'delta', item_id='u', delta='你')
            self.emit(doubao.ASR + 'completed', item_id='u', transcript='你好')
            self.emit('response.output_text.delta', response_id='r', delta='好')
            self.emit('response.output_text.done', response_id='r', text='好的')
            self.emit('response.output_audio.delta', response_id='r', delta=event['audio'])
            self.emit('response.done', response_id='r', usage={'total_tokens': 5, 'input_tokens': -1})

    async def close(self):
        self.closed = True


@pytest.fixture
def env(monkeypatch):
    db = Mock(commit=AsyncMock(), execute=AsyncMock(), flush=AsyncMock(), refresh=AsyncMock(), rollback=AsyncMock())
    admin = SimpleNamespace(id=12, role='superadmin', is_active=True)
    row = provider()
    store = {}
    lock = Mock(acquire=AsyncMock(return_value=True), release=AsyncMock())

    async def put(key, value, ex):
        assert ex == 30
        store[key] = value
        return True

    redis = Mock(set=put, getdel=AsyncMock(side_effect=lambda key: store.pop(key, None)), lock=Mock(return_value=lock))
    monkeypatch.setattr(gateway.redis_client, 'redis', redis)
    monkeypatch.setattr(gateway.admin_repository, 'get_by_id', AsyncMock(return_value=admin))
    repo = gateway.ai_provider_repository
    monkeypatch.setattr(repo, 'get_by_id', AsyncMock(return_value=row))
    monkeypatch.setattr(repo, 'get_by_name', AsyncMock(return_value=None))
    monkeypatch.setattr(repo, 'list_active', AsyncMock(return_value=[row]))
    monkeypatch.setattr(AIProviderService, '_priority_rows', AsyncMock(return_value=[row]))
    monkeypatch.setattr(AIProviderService, '_invalidate_cache', AsyncMock())

    @asynccontextmanager
    async def session():
        yield db

    monkeypatch.setattr(gateway, 'async_session', session)
    monkeypatch.setattr(realtime, 'async_session', session)
    vendor = Vendor()
    connect = AsyncMock(return_value=vendor)
    monkeypatch.setattr(doubao, '_DirectConnection', connect)
    app = FastAPI()
    register_routes(app, [r for r in get_backoffice_routes() if r.module_path.endswith('.ai_provider')])
    app.dependency_overrides[gateway.get_db] = lambda: db
    app.dependency_overrides[get_current_admin] = lambda: admin
    with TestClient(app) as client:
        yield SimpleNamespace(client=client, db=db, vendor=vendor, connect=connect, row=row, admin=admin,
                              lock=lock, store=store, repo=repo)


def token(env):
    response = env.client.post(VOICE + '/ticket')
    assert response.headers['cache-control'] == 'no-store'
    return response.json()['data']['ticket']


def test_database_engines_hide_bound_parameters(monkeypatch):
    from app.infrastructure.database import engine

    monkeypatch.setattr(engine, 'engine', None)
    monkeypatch.setattr(engine, 'create_async_engine', Mock())
    engine.get_engine()
    engine.create_scheduler_engine()
    calls = engine.create_async_engine.call_args_list
    assert len(calls) == 2 and all(call.kwargs['hide_parameters'] for call in calls)


def test_invalid_provider_payload_does_not_echo_input(env, caplog):
    from app.core.application import create_app

    app = create_app()
    app.dependency_overrides[gateway.get_db] = lambda: env.db
    app.dependency_overrides[get_current_admin] = lambda: env.admin
    # Run without the application lifespan: no external Redis or DB connections.
    client = TestClient(app)
    try:
        response = client.post(BASE, json={**CONFIG, 'api_key': ['sample-key']})
        assert response.status_code == 400
        assert 'sample-key' not in response.text and 'sample-key' not in caplog.text
    finally:
        client.close()


def test_create_update_activate_deactivate_delete(env):
    def populate(row):
        row.created_at = row.updated_at = datetime.now(timezone.utc)
        row.id = 7

    env.db.refresh.side_effect = populate
    rows = AIProviderService._priority_rows
    rows.return_value = []
    response = env.client.post(BASE, json=CONFIG)
    assert response.status_code == 200 and 'sample-key' not in response.text
    data = response.json()['data']
    assert not data['is_active'] and data['api_key'] == '********'
    assert data['extra_options']['voice'] == doubao.VOICES[0]
    assert data['models'] == [{'id': doubao.MODEL}]
    rows.return_value = [env.row]
    env.row.last_test_status = env.row.last_call_status = 'success'
    env.row.last_called_at = env.row.updated_at
    env.row.last_call_model = doubao.MODEL
    assert env.client.put(BASE + '/7', json={'name': 'Renamed'}).is_success
    assert env.row.last_test_status == env.row.last_call_status == 'success'
    response = env.client.put(BASE + '/7', json={'extra_options': {'protocol': 'seeduplex', 'speed': 12}})
    assert response.json()['data']['extra_options']['speed'] == 12
    assert env.row.api_key == CONFIG['api_key'] and env.row.last_test_status is None
    assert env.row.last_called_at is env.row.last_call_status is env.row.last_call_model is None
    assert env.client.post(BASE + '/7/activate').is_success and env.row.is_active
    assert env.client.post(VOICE + '/deactivate').is_success and not env.row.is_active
    assert env.client.post(BASE + '/fetch-models', json={'provider_id': 7, 'base_url': doubao.URL}).status_code == 400
    assert env.client.post(BASE + '/7/add-model', json={'model_id': 'other'}).status_code == 400
    backup = provider(id=8, priority=2)
    env.row.is_active = True
    rows.return_value = [env.row, backup]
    assert env.client.delete(BASE + '/7').is_success
    assert not backup.is_active and backup.priority == 1
    env.connect.assert_not_called()


def test_check_is_offline_and_probe_opens_and_closes_session(env):
    assert env.client.post(VOICE + '/check').is_success
    env.connect.assert_not_called()
    assert env.client.post(VOICE + '/test').json()['data']['status'] == 'success'
    assert env.connect.call_args.args == (doubao.URL,)
    assert not env.connect.call_args.kwargs['logger'].isEnabledFor(logging.DEBUG)
    assert env.connect.call_args.kwargs['additional_headers'] == {'X-Api-Key': 'sample-key'}
    start, end = env.vendor.sent
    assert start['type'] == 'session.create' and start['session']['model'] == doubao.MODEL
    assert start['session']['audio']['input']['format'] == {'type': 'pcm', 'rate': 16000}
    assert start['session']['audio']['output']['format'] == {'type': 'pcm_s16le', 'rate': 24000}
    assert end['type'] == 'session.close' and env.vendor.closed
    env.lock.release.assert_awaited_once()


def test_error_requires_ready_and_never_echoes_vendor_message(env):
    env.vendor.fail = True
    response = env.client.post(VOICE + '/test')
    assert response.json()['data']['status'] == 'failed'
    assert 'sample-key' not in response.text and env.vendor.closed
    env.connect.return_value = Vendor(fail=True)
    with env.client.websocket_connect(VOICE + '/trial') as ws:
        ws.send_text(token(env))
        event = ws.receive_json()
        assert event['type'] == 'error' and 'sample-key' not in event['message']
    assert env.connect.return_value.closed


@pytest.mark.parametrize('failure', ['expired', 'disabled', 'demoted', 'busy'])
def test_recheck_admin_and_ticket_before_connecting(env, failure):
    ticket = token(env)
    if failure == 'expired':
        env.store.clear()
    elif failure == 'disabled':
        env.admin.is_active = False
    elif failure == 'demoted':
        env.admin.role = 'admin'
        for action in ('ticket', 'check', 'test', 'deactivate'):
            assert env.client.post(VOICE + '/' + action).status_code == 403
    else:
        env.lock.acquire.return_value = False
        assert env.client.post(VOICE + '/test').status_code == 409
    with env.client.websocket_connect(VOICE + '/trial') as ws:
        ws.send_text(ticket)
        assert ws.receive_json()['type'] == 'error'
    env.connect.assert_not_called()
    env.lock.release.assert_not_awaited()


def test_trial_relay_audio_transcripts_controls_and_one_time_ticket(env):
    ticket = token(env)
    with env.client.websocket_connect(VOICE + '/trial') as ws:
        ws.send_text(ticket)
        assert ws.receive_json() == {'type': 'session.ready', 'limit': 180}
        ws.send_bytes(bytes(640))
        assert ws.receive_json()['type'] == 'user.speech_started'
        assert ws.receive_json()['text'] == '你'
        assert ws.receive_json()['text'] == '你好'
        assert ws.receive_json()['text'] == '好'
        assert ws.receive_json()['text'] == '好的'
        assert ws.receive_bytes() == bytes(640)
        assert ws.receive_json()['usage'] == {'total_tokens': 5}
        ws.send_text('mute')
        ws.send_text('unmute')
        ws.send_text('interrupt')
        assert ws.receive_json()['type'] == 'assistant.interrupted'
        ws.send_text('stop')
        assert ws.receive_json()['type'] == 'session.closed'
    assert env.vendor.closed
    assert [e['type'] for e in env.vendor.sent] == [
        'session.create', 'input_audio_buffer.append', 'input_audio_mute.commit', 'input_audio_unmute.commit',
        'response.cancel', 'session.close']
    env.lock.release.assert_awaited_once()
    with env.client.websocket_connect(VOICE + '/trial') as ws:
        ws.send_text(ticket)
        assert ws.receive_json()['type'] == 'error'
    env.connect.assert_awaited_once()


@pytest.mark.parametrize('invalid', ['muted', 'short', 'unknown'])
def test_invalid_upload_releases_resources(env, invalid):
    with env.client.websocket_connect(VOICE + '/trial') as ws:
        ws.send_text(token(env))
        assert ws.receive_json()['type'] == 'session.ready'
        if invalid == 'muted':
            ws.send_text('mute')
            ws.send_bytes(bytes(640))
        elif invalid == 'short':
            ws.send_bytes(bytes(2))
        else:
            ws.send_text('unknown')
        assert ws.receive_json()['type'] == 'error'
    assert env.vendor.closed
    env.lock.release.assert_awaited_once()


def test_cancel_drops_queued_audio_without_losing_next_turn(env):
    async def run():
        async with realtime.voice_session(env.row, 'test') as session:
            stream = session.events()
            def audio(rid):
                env.vendor.emit('response.output_audio.delta', response_id=rid,
                                delta=base64.b64encode(rid.encode()).decode())
            audio('r1')
            assert await anext(stream) == b'r1'
            audio('r1')
            await session.interrupt()
            assert (await anext(stream))['type'] == 'assistant.interrupted'
            audio('r1')
            audio('r2')
            assert await anext(stream) == b'r2'
            env.vendor.emit(doubao.ASR + 'started', item_id='u2')
            audio('r2')
            audio('r3')
            assert (await anext(stream))['type'] == 'user.speech_started'
            assert await anext(stream) == b'r3'
    asyncio.run(run())


def test_active_route_only_fails_over_during_connect(env):
    first = Vendor(fail=True)
    env.repo.list_active.return_value = [provider(id=i, is_active=True) for i in (7, 8, 9)]
    env.connect.side_effect = [first, env.vendor, Vendor()]

    async def run():
        with pytest.raises(ConnectionError, match='mid-session'):
            async with realtime.active_voice_session('test'):
                raise ConnectionError('mid-session')
    asyncio.run(run())
    env.repo.list_active.assert_awaited_once_with(env.db, 'realtime_voice')
    assert first.closed and env.vendor.closed and env.connect.await_count == 2


def test_guided_audio_is_bound_to_the_approved_script(env):
    async def run():
        async with realtime.voice_session(env.row, 'test') as session:
            stream = session.events(guided=True)
            emit = env.vendor.emit

            def audio(rid):
                emit('response.output_audio.delta', response_id=rid, delta=base64.b64encode(rid.encode()).decode())

            await session.speak('读题')
            audio('first')  # initial audio without a start marker
            emit('response.output_audio.done', response_id='first')
            assert await anext(stream) == b'first'
            assert (await anext(stream))['type'] == 'assistant.audio_done'
            await session.speak('确认声音')
            audio('unmarked')
            emit('response.output_audio.started', response_id='auto', tts_type='chat')
            audio('auto')
            emit('response.output_audio.started', response_id='check', tts_type='chat_tts_text')
            audio('auto')
            audio('check')
            assert await anext(stream) == b'check'
            emit(doubao.ASR + 'completed', item_id='u', transcript='能听到')
            audio('check')
            emit('response.output_audio.started', response_id='old', tts_type='chat')
            emit(doubao.ASR + 'started', item_id='u2')
            emit(doubao.ASR + 'completed', item_id='u2', transcript='缓存读取')
            emit('response.output_text.done', response_id='old', text='过期追问？')
            emit('response.output_text.done', response_id='new', text='如何更新缓存？')
            assert (await anext(stream))['type'] == 'user.transcript.final'
            assert (await anext(stream))['type'] == 'user.speech_started'
            assert (await anext(stream))['type'] == 'user.transcript.final'
            assert await anext(stream) == {'type': 'assistant.proposal', 'id': 'new', 'text': '如何更新缓存？'}
            await session.speak('如何更新缓存？')
            emit('response.output_audio.started', response_id='probe', tts_type='chat_tts_text')
            emit(doubao.ASR + 'completed', item_id='u2', transcript='缓存读取')
            audio('probe')
            assert (await anext(stream))['type'] == 'user.transcript.final'
            assert await anext(stream) == b'probe'
    asyncio.run(asyncio.wait_for(run(), 3))


def test_guided_anonymous_pcm_follows_only_the_current_approved_segment(env):
    async def run():
        async with realtime.voice_session(env.row, 'test') as session:
            stream = session.events(guided=True)
            emit = env.vendor.emit

            def pcm(data):
                emit('response.output_audio.delta', event_id='packet', delta=base64.b64encode(data).decode())

            await session.speak('读题')
            emit('response.output_audio.started', response_id='q', tts_type='chat_tts_text')
            pcm(b'one')
            pcm(b'two')
            emit('response.output_audio.started', response_id='auto', tts_type='chat')
            pcm(b'unreviewed')
            emit('response.output_audio.done', response_id='auto')
            pcm(b'unknown')
            emit('response.output_audio.done', response_id='q')
            assert await anext(stream) == b'one'
            assert await anext(stream) == b'two'
            assert await anext(stream) == {'type': 'assistant.audio_done', 'id': 'q'}
            pcm(b'late')
            await session.speak('提示')
            emit('response.output_audio.started', response_id='cue', tts_type='chat_tts_text')
            pcm(b'cue')
            assert await anext(stream) == b'cue'
            await session.interrupt()
            pcm(b'canceled')
            emit(doubao.ASR + 'started', item_id='user')
            assert (await anext(stream))['type'] == 'assistant.interrupted'
            assert (await anext(stream))['type'] == 'user.speech_started'
    asyncio.run(asyncio.wait_for(run(), 3))
