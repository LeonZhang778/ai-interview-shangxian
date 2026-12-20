"""Short-lived, superadmin-only realtime voice diagnostics."""
import asyncio
import logging
import secrets
from contextlib import asynccontextmanager, suppress
from datetime import datetime, timezone
from time import monotonic

from fastapi import APIRouter, Depends, HTTPException, WebSocket, WebSocketDisconnect
from redis.exceptions import RedisError
from sqlalchemy import update
from sqlalchemy.ext.asyncio import AsyncSession

from app.api.backoffice.deps import require_superadmin
from app.infrastructure.ai.realtime import VOICE, adapter_for, voice_session
from app.infrastructure.database.session import async_session, get_db
from app.infrastructure.redis.client import redis_client
from app.models.admin import Admin
from app.models.ai_provider import AIProvider
from app.modules.backoffice.ai_provider import ai_provider_service
from app.modules.backoffice.repository import admin_repository, ai_provider_repository
from app.schemas.response import ApiResponse
from app.shared.audit import log_audit
from app.shared.exceptions.http import APIException

router = APIRouter(prefix='/{provider_id}/voice')
logger = logging.getLogger(__name__)
INSTRUCTIONS = '你是一位中文 AI 面试官，正在进行设备试音。请自然简短地回应对方，每次只问一个问题，不打分。'
LIMIT = 180


async def _provider(db, provider_id):
    provider = await ai_provider_repository.get_by_id(db, provider_id)
    if not provider or provider.provider_type != VOICE:
        raise APIException(status_code=404, message='语音配置不存在')
    return provider


@asynccontextmanager
async def _slot(admin_id):
    # Same lock across workers for the connection probe and microphone trial.
    lock = redis_client.redis.lock(f'voice:trial:{admin_id}', timeout=LIMIT + 30, blocking=False)
    try:
        if not await lock.acquire():
            raise APIException(status_code=409, message='已有语音测试进行中，请先结束')
    except RedisError:
        raise APIException(status_code=503, message='语音测试暂不可用，请检查 Redis') from None
    try:
        yield
    finally:
        with suppress(RedisError):
            await lock.release()


@router.post('/deactivate')
async def deactivate(provider_id: int, db: AsyncSession = Depends(get_db),
                     admin: Admin = Depends(require_superadmin)):
    provider = await _provider(db, provider_id)
    provider.is_active = False
    await log_audit(db, admin.id, 'deactivate', 'ai_provider', provider_id)
    await ai_provider_service._invalidate_cache(VOICE)
    return ApiResponse.success()


@router.post('/check')
async def check(provider_id: int, db: AsyncSession = Depends(get_db),
                admin: Admin = Depends(require_superadmin)):
    adapter_for(await _provider(db, provider_id))
    await log_audit(db, admin.id, 'voice_check', 'ai_provider', provider_id)
    return ApiResponse.success({'message': '配置格式正确，尚未验证密钥或额度。'})


@router.post('/test')
async def test(provider_id: int, db: AsyncSession = Depends(get_db),
               admin: Admin = Depends(require_superadmin)):
    provider = await _provider(db, provider_id)
    adapter_for(provider)
    async with _slot(admin.id):
        started = monotonic()
        try:
            async with voice_session(provider, INSTRUCTIONS):
                elapsed = round((monotonic() - started) * 1000)
            status, message = 'success', f'会话建立成功 · {elapsed} ms'
        except TimeoutError:
            status, message = 'failed', '建立会话超时，请检查网络后重试'
        except Exception:
            status, message = 'failed', '建立会话失败，请检查密钥、服务权限和网络'
        await db.execute(update(AIProvider).where(
            AIProvider.id == provider_id, AIProvider.updated_at == provider.updated_at,
        ).values(last_test_status=status, last_test_message=message))
        await log_audit(db, admin.id, 'voice_test', 'ai_provider', provider_id, status)
        return ApiResponse.success({'status': status, 'message': message})


@router.post('/ticket')
async def ticket(provider_id: int, db: AsyncSession = Depends(get_db),
                 admin: Admin = Depends(require_superadmin)):
    adapter_for(await _provider(db, provider_id))
    token = secrets.token_urlsafe(32)
    try:
        await redis_client.redis.set(f'voice:ticket:{provider_id}:{token}', admin.id, ex=30)
    except RedisError:
        raise APIException(status_code=503, message='无法申请试音凭证，请检查 Redis') from None
    return ApiResponse.success({'ticket': token}, headers={'Cache-Control': 'no-store'})


async def _authorize(ws, provider_id):
    denied = APIException(status_code=403, message='试音凭证无效或已过期，请重新开始')
    raw = (await asyncio.wait_for(ws.receive(), 5)).get('text', '')
    if not raw or len(raw) > 128:
        raise denied
    admin_id = await redis_client.redis.getdel(f'voice:ticket:{provider_id}:{raw}')
    if not admin_id:
        raise denied
    async with async_session() as db:
        admin = await admin_repository.get_by_id(db, int(admin_id))
        if not admin or not admin.is_active:
            raise denied
        await require_superadmin(admin)
        provider = await _provider(db, provider_id)
        adapter_for(provider)
        await log_audit(db, admin.id, 'voice_trial', 'ai_provider', provider_id)
        return admin.id, provider


async def _upstream(ws, session):
    muted = False
    next_frame = monotonic()
    while True:
        frame = await asyncio.wait_for(ws.receive(), timeout=LIMIT if muted else 10)
        if frame['type'] == 'websocket.disconnect':
            raise WebSocketDisconnect()
        pcm = frame.get('bytes')
        if pcm is not None:
            if len(pcm) != 640 or muted:
                raise APIException(message='音频帧格式错误')
            # Permit normal network jitter but reject high-speed file uploads.
            now = monotonic()
            next_frame = max(next_frame, now) + 0.02
            if next_frame > now + 1:
                raise APIException(message='音频发送过快')
            await session.send_audio(pcm)
            continue
        command = frame.get('text')
        if command == 'stop':
            return
        if command == 'interrupt':
            await session.interrupt()
        elif command in ('mute', 'unmute'):
            if muted != (command == 'mute'):
                muted = not muted
                await session.mute(muted)
        else:
            raise APIException(message='不支持的试音指令')


async def _downstream(ws, session):
    async for event in session.events():
        if isinstance(event, bytes):
            await ws.send_bytes(event)
        else:
            await ws.send_json(event)
    raise ConnectionError('Voice stream ended')


async def _relay(ws, session):
    await ws.send_json({'type': 'session.ready', 'limit': LIMIT})
    tasks = [asyncio.create_task(pump(ws, session)) for pump in (_upstream, _downstream)]
    try:
        done, _ = await asyncio.wait(tasks, timeout=LIMIT, return_when=asyncio.FIRST_COMPLETED)
        if not done:
            return '已到试音时限'
        for task in done:
            task.result()
        return '试音已结束'
    finally:
        for task in tasks:
            task.cancel()
        await asyncio.gather(*tasks, return_exceptions=True)


async def _record(provider, status):
    async with async_session() as db:
        await db.execute(update(AIProvider).where(
            AIProvider.id == provider.id, AIProvider.updated_at == provider.updated_at,
        ).values(
            last_called_at=datetime.now(timezone.utc), last_call_status=status,
            last_call_model=provider.selected_model,
        ))
        await db.commit()


@router.websocket('/trial')
async def trial(ws: WebSocket, provider_id: int):
    await ws.accept()
    result = {'type': 'error', 'message': '语音服务连接失败，请检查配置、服务权限和网络'}
    try:
        admin_id, provider = await _authorize(ws, provider_id)
        async with _slot(admin_id):
            status = 'failed'
            try:
                async with voice_session(provider, INSTRUCTIONS) as session:
                    message = await _relay(ws, session)
                status = 'success'
                result = {'type': 'session.closed', 'message': message}
            finally:
                await _record(provider, status)
    except WebSocketDisconnect:
        return
    except HTTPException as exc:
        result['message'] = exc.detail
    except TimeoutError:
        result['message'] = '语音连接或采集超时，请重新开始'
    except Exception as exc:
        logger.warning('Voice trial failed provider=%s error=%s', provider_id, type(exc).__name__)
    with suppress(WebSocketDisconnect, RuntimeError, OSError):
        await ws.send_json(result)
        await ws.close(code=1000 if result['type'] == 'session.closed' else 1008)
