"""Provider-independent realtime voice sessions. Only the adapter sees credentials."""
from collections.abc import AsyncIterator
from contextlib import AsyncExitStack, asynccontextmanager
from typing import Protocol

from app.infrastructure.database.session import async_session
from app.modules.backoffice.repository import ai_provider_repository
from app.shared.exceptions.http import APIException
from .seeduplex import Seeduplex

VOICE = 'realtime_voice'
ADAPTERS = {'seeduplex': Seeduplex}


class VoiceSession(Protocol):
    async def connect(self, instructions: str) -> None: ...
    async def speak(self, text: str) -> None: ...
    async def send_audio(self, pcm: bytes) -> None: ...
    async def mute(self, muted: bool) -> None: ...
    async def interrupt(self) -> None: ...
    def events(self, *, guided: bool = False) -> AsyncIterator[dict | bytes]: ...
    async def close(self) -> None: ...


def adapter_for(provider):
    options = provider.extra_options or {}
    protocol = options.get('protocol') if isinstance(options, dict) else None
    adapter = ADAPTERS.get(protocol) if isinstance(protocol, str) else None
    if provider.provider_type != VOICE or not adapter:
        raise APIException(message='请选择已支持的实时语音协议')
    if provider.extra_headers:
        raise APIException(message='实时语音协议不允许附加请求头')
    key = provider.api_key
    if not key or key == '********' or not key.isascii() or not key.isprintable() or ' ' in key:
        raise APIException(message='请填写有效的语音 API Key')
    return adapter(provider)


async def voice_available(db) -> bool:
    for provider in await ai_provider_repository.list_active(db, VOICE):
        try:
            adapter_for(provider)
        except APIException:
            continue
        return True
    return False


@asynccontextmanager
async def voice_session(provider, instructions: str) -> AsyncIterator[VoiceSession]:
    session = adapter_for(provider)
    try:
        await session.connect(instructions)
        yield session
    finally:
        await session.close()


@asynccontextmanager
async def active_voice_session(instructions: str) -> AsyncIterator[VoiceSession]:
    """Fail over only when connecting. Never replay an in-progress conversation."""
    async with async_session() as db:
        providers = await ai_provider_repository.list_active(db, VOICE)
    async with AsyncExitStack() as stack:
        for provider in providers:
            try:
                session = await stack.enter_async_context(voice_session(provider, instructions))
            except Exception:
                continue
            yield session
            return
    raise APIException(status_code=503, message='当前没有可用的实时语音服务')
