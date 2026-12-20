"""Authenticated realtime interview gateway; one isolated provider context per question."""
import asyncio
import json
import logging
import secrets
from contextlib import asynccontextmanager, suppress
from time import monotonic

from fastapi import APIRouter, BackgroundTasks, Depends, HTTPException, WebSocket, WebSocketDisconnect
from redis.exceptions import RedisError
from sqlalchemy.ext.asyncio import AsyncSession

from app.api.client.deps import get_current_user
from app.api.rate_limit import check_ai_rate_limit
from app.infrastructure.ai.realtime import active_voice_session, voice_available
from app.infrastructure.database.session import async_session, get_db
from app.infrastructure.redis.client import redis_client
from app.models.user import User
from app.modules.interview import live_voice as room
from app.modules.interview.voice_guidance import Cue, Guidance
from app.modules.user.repository import user_repository
from app.schemas.response import ApiResponse
from app.shared.exceptions.http import APIException

router = APIRouter()
logger = logging.getLogger(__name__)
LIMIT = 1800
ASR_START_TIMEOUT = 5
ASR_PROGRESS_TIMEOUT = 10


@router.get('/voice-capabilities')
async def capabilities(db: AsyncSession = Depends(get_db), user: User = Depends(get_current_user)):
    return ApiResponse.success({'realtime': await voice_available(db)}, headers={'Cache-Control': 'no-store'})


@router.post('/{interview_id}/live/ticket')
async def ticket(interview_id: int, db: AsyncSession = Depends(get_db), user: User = Depends(get_current_user)):
    await check_ai_rate_limit(user)
    await room.load_room(db, user.id, interview_id)
    token = secrets.token_urlsafe(32)
    try:
        await redis_client.redis.set(f'voice:live:{interview_id}:{token}', user.id, ex=30)
    except RedisError:
        raise APIException(status_code=503, message='暂时无法接通，请稍后再试') from None
    return ApiResponse.success({'ticket': token}, headers={'Cache-Control': 'no-store'})


@asynccontextmanager
async def _authorized(ws, interview_id):
    token = (await asyncio.wait_for(ws.receive(), 5)).get('text')
    if not token or len(token) > 128:
        raise APIException(message='请重新接通面试')
    uid = await redis_client.redis.getdel(f'voice:live:{interview_id}:{token}')
    if not uid:
        raise APIException(message='语音凭证无效或已过期，请重新接通')
    uid = int(uid)
    lock = redis_client.redis.lock(f'voice:room:{uid}', timeout=LIMIT + 30, blocking=False)
    if not await lock.acquire():
        raise APIException(message='已有面试连接，请先关闭其他窗口或稍后重试')
    try:
        async with async_session() as db:
            user = await user_repository.get_by_id(db, uid)
            if not user or not user.is_active:
                raise APIException(message='账户不可用')
            state = await room.load_room(db, uid, interview_id)
        yield uid, state
    finally:
        with suppress(RedisError):
            await lock.release()


async def _recent_lines(uid):
    # Optional, per-user rotation of canned lines only. Never cache ASR or model text.
    with suppress(RedisError, ValueError, TypeError):
        data = json.loads(await redis_client.redis.get(f'voice:lines:{uid}') or '[]')
        if isinstance(data, list):
            return data[-10:]
    return []


async def _relay(ws, session, uid, iid, state, tasks):
    guide = Guidance(state, await _recent_lines(uid))
    await session.speak(state['opening'])
    await ws.send_json({'type': 'session.ready', 'state': room.public_state(state)})
    events = session.events()
    vendor = asyncio.create_task(anext(events))
    client = asyncio.create_task(ws.receive())
    muted = False
    pending = {}  # item -> (last hypothesis, deadline); PCM and pings are not ASR progress
    saved, expired, finished_responses = set(), set(), set()
    next_frame = next_control = last_client = next_check = monotonic()
    waiting_audio = True
    # A handoff is valid for exactly one response, after ASR, model speech
    # and local playback. Plain listening pings can arrive before the reply.
    handoff = None
    reply = ''
    reply_id = None
    mode = None
    audio_done = text_done = recorded = False
    last_pcm = None
    try:
        while True:
            # Serialize both directions so a completed transcript is committed before advancing.
            # Poll independently of PCM traffic. A ready ASR/control event wins a race with a cue.
            now = monotonic()
            if now - last_client >= 45:
                raise TimeoutError
            # Text and audio can finish in either order. For missing end events,
            # use the same PCM idle gap as the player, never user silence alone.
            idle = last_pcm is not None and now - last_pcm >= 2 and not vendor.done()
            if mode and reply and not (pending or recorded) and ((audio_done and text_done) or idle):
                recorded = True
                action = room.handoff_action(reply, mode, state) if last_pcm is not None else None
                role = 'ack'
                if mode in ('stuck', 'answer_stuck'):
                    role = 'hint'
                elif mode == 'answer' and not action and ('？' in reply or '?' in reply):
                    role = 'probe'
                await room.save_guidance(uid, iid, state['revision'], guide.history, Cue(role, reply))
                if action:
                    token = secrets.token_hex(8)
                    terminal = action == 'finish' or state['last']
                    handoff = (token, action, terminal)
                    await ws.send_json({'type': 'assistant.handoff', 'token': token, 'id': reply_id,
                                        'action': 'finish' if terminal else action})
            if now >= next_check and not vendor.done() and not client.done():
                next_check = now + .2
                for item, (_, deadline) in list(pending.items()):
                    if now >= deadline:
                        del pending[item]
                        if item:
                            expired.add(item)
                        await ws.send_json({'type': 'user.transcript.failed', 'id': item,
                                            'message': '这段转写超时，未保存。之前的回答已保留，请重说最后一句。'})
                cue = None
                if not (muted or pending or waiting_audio or handoff):
                    if guide.mode in ('new', 'check', 'present', 'thinking'):
                        cue = guide.due(now)
                    elif guide.listening_since is not None and now - guide.listening_since >= 25:
                        # A single liveness check is still needed because the model cannot hear silence.
                        cue = guide.choose('check') or Cue('pause')
                if cue:
                    if cue.kind == 'pause':
                        return None
                    mode = handoff = None
                    reply = ''
                    audio_done = text_done = recorded = False
                    reply_id = last_pcm = None
                    await ws.send_json({'type': 'assistant.cue', 'kind': cue.kind, 'text': cue.text})
                    waiting_audio = True
                    await session.speak(cue.text)
                    guide.remember(cue, now)
                    await room.save_guidance(uid, iid, state['revision'], guide.history, cue)
                    if cue.kind != 'probe':
                        with suppress(RedisError):
                            await redis_client.redis.set(f'voice:lines:{uid}', json.dumps(guide.recent), ex=604800)
            done, _ = await asyncio.wait((vendor, client), timeout=.25, return_when=asyncio.FIRST_COMPLETED)
            command = None
            if vendor in done:
                event = vendor.result()
                if isinstance(event, bytes):
                    last_pcm = monotonic()
                    waiting_audio = True
                    await ws.send_bytes(event)
                else:
                    kind, item = event['type'], event.get('id') or ''
                    if kind.startswith('user.') and item in expired:
                        # A timed-out utterance must not trigger a delayed voice command.
                        vendor = asyncio.create_task(anext(events))
                        continue
                    duplicate = kind == 'user.transcript.final' and item and item in saved
                    if item in finished_responses and (kind in ('assistant.audio_done', 'assistant.done')
                                                       or (kind.startswith('assistant.text.') and item != reply_id)):
                        # A late response.done must not finish the next turn.
                        vendor = asyncio.create_task(anext(events))
                        continue
                    if not duplicate and (kind.startswith('user.') or kind == 'assistant.interrupted'):
                        # Final ASR sometimes trails the first packets of the reply.
                        if not (kind == 'user.transcript.final' and pending):
                            if reply_id:
                                finished_responses.add(reply_id)
                            waiting_audio = False
                            mode = handoff = reply_id = last_pcm = None
                            reply = ''
                            audio_done = text_done = recorded = False
                        guide.cancel_pending()
                    # Some providers assign the item id only after speech starts.
                    if item and kind.startswith('user.'):
                        pending.pop('', None)
                    if kind in ('user.speech_started', 'user.transcript.delta'):
                        partial = event.get('text') or ''
                        if item not in pending or (partial and partial != pending[item][0]):
                            timeout = ASR_PROGRESS_TIMEOUT if partial else ASR_START_TIMEOUT
                            pending[item] = (partial, monotonic() + timeout)
                    elif kind in ('user.transcript.failed', 'user.transcript.final'):
                        pending.pop(item, None)
                    if kind == 'user.transcript.final':
                        text = event['text'].strip()
                        if duplicate:
                            event = {'type': kind, 'id': item, 'draft': state['draft'], 'duplicate': True}
                        elif not text:
                            event = {'type': 'user.transcript.failed', 'id': item}
                        else:
                            saved.add(item)
                            command = room.spoken_control(text)
                            if not command:
                                if guide.heard(text):
                                    state['draft'] = await room.append_transcript(uid, iid, state['revision'], text)
                                else:
                                    await room.save_interaction(uid, iid, state['revision'], text)
                                mode = guide.mode
                            elif state['last'] and command in ('next', 'skip'):
                                # The command alone is never a terminal handoff.
                                mode = 'decline'
                            event = {'type': kind, 'id': item, 'draft': state['draft'], 'text': text}
                    if kind.startswith('assistant.text.'):
                        reply_id = item or reply_id
                        if kind.endswith('.delta'):
                            reply += event['text']
                        else:
                            reply = event['text'] or reply
                            text_done = True
                    if kind in ('assistant.audio_done', 'assistant.done'):
                        if (reply_id and item and reply_id != item) or audio_done:
                            vendor = asyncio.create_task(anext(events))
                            continue
                        reply_id = item or reply_id
                        if reply_id:
                            finished_responses.add(reply_id)
                        audio_done = True
                        waiting_audio = False
                    await ws.send_json(event)
                vendor = asyncio.create_task(anext(events))
            if client in done and not command:
                frame = client.result()
                if frame['type'] == 'websocket.disconnect':
                    raise WebSocketDisconnect()
                client = asyncio.create_task(ws.receive())
                pcm = frame.get('bytes')
                last_client = now = monotonic()
                if pcm is not None:
                    next_frame = max(next_frame, now) + .02
                    if muted or len(pcm) != 640 or next_frame > now + 1:
                        raise APIException(message='音频格式或发送速度异常')
                    await session.send_audio(pcm)
                    continue
                command = frame.get('text')
                next_control = max(next_control, now) + .2
                if next_control > now + 2:
                    raise APIException(message='操作过快，请重新接通')
                if command and command.startswith('played:'):
                    if handoff and command == 'played:' + handoff[0] and not pending:
                        _, action, terminal = handoff
                        if terminal or not muted:
                            return await room.advance(uid, iid, state, action, tasks)
                    continue
                if command == 'playback.stopped':
                    handoff = mode = None
                    guide.cancel_pending()
                    continue
                if command == 'listening':
                    # Acknowledge actual local playback + speaker tail, not provider audio_done.
                    if not (pending or muted or waiting_audio) and guide.listening_since is None:
                        guide.listening_since = now
                    continue
                if command == 'ping':
                    await ws.send_json({'type': 'pong'})
                    continue
                if command in ('mute', 'unmute'):
                    if muted != (command == 'mute'):
                        guide.cancel_pending()
                        muted = not muted
                        await session.mute(muted)
                    continue
                if command == 'interrupt':
                    handoff = mode = None
                    guide.cancel_pending()
                    await session.interrupt()
                    continue
                if command not in ('next', 'skip', 'repeat', 'finish'):
                    raise APIException(message='不支持的面试指令')
            if command:
                if pending:
                    await ws.send_json({'type': 'notice', 'message': '最后一段还在转写，请稍后再试'})
                elif command in ('next', 'skip') and state['last']:
                    await ws.send_json({'type': 'notice', 'message': '已是最后一题，面试官说完结束语后会自动挂断。'})
                elif command == 'finish' and not state['index'] and not state['draft']:
                    await ws.send_json({'type': 'notice', 'message': '请至少回答一道题，或返回工作台稍后继续'})
                elif command == 'skip' and state['draft']:
                    await ws.send_json({'type': 'notice', 'message': '已有回答。如要提交并继续，请说「下一题」。'})
                elif command == 'next' and not state['draft']:
                    await ws.send_json({'type': 'notice', 'message': '还没有收到回答，可以说「跳过这题」'})
                elif command == 'repeat':
                    return room.public_state(state)
                else:
                    return await room.advance(uid, iid, state, command, tasks)
    finally:
        for task in (vendor, client):
            task.cancel()
        await asyncio.gather(vendor, client, return_exceptions=True)


@router.websocket('/{interview_id}/live')
async def live(ws: WebSocket, interview_id: int):
    await ws.accept()
    tasks = BackgroundTasks()
    result = {'type': 'error', 'message': '语音连接已中断，请重新接通'}
    try:
        async with _authorized(ws, interview_id) as (uid, state), asyncio.timeout(LIMIT):
            async with active_voice_session(room.instructions(state)) as session:
                new = await _relay(ws, session, uid, interview_id, state, tasks)
                if new is None:
                    result = {'type': 'session.paused', 'message': '一段时间没有听到回应，已为你保留进度。'}
                else:
                    result = {'type': 'session.advanced', 'state': new}
    except WebSocketDisconnect:
        return
    except HTTPException as exc:
        result['message'] = exc.detail
    except TimeoutError:
        result['message'] = '连接超时，请重新接通以继续当前面试'
    except Exception as exc:
        logger.warning('Live interview failed id=%s error=%s', interview_id, type(exc).__name__)
    finally:
        # Starlette does not execute BackgroundTasks for websocket routes.
        if tasks.tasks:
            report = asyncio.create_task(tasks())
    try:
        with suppress(WebSocketDisconnect, RuntimeError, OSError):
            await ws.send_json(result)
            await ws.close(code=1008 if result['type'] == 'error' else 1000)
    finally:
        if tasks.tasks:
            await asyncio.shield(report)
