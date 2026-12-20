"""Doubao Seeduplex: JSON events and base64 audio, not the legacy binary API."""
import asyncio
import base64
import json
import logging
from contextlib import suppress
from uuid import uuid4

from websockets.asyncio.client import connect

from app.shared.exceptions.http import APIException

URL = 'wss://openspeech.bytedance.com/api/v3/duplex/realtime/dialogue'
MODEL = '1.2.6.1'
VOICES = ('zh_female_xiaohe_jupiter_bigtts', 'zh_male_xiaotian_jupiter_bigtts')
ASR = 'conversation.item.input_audio_transcription.'


# WebSocket debug traces include handshake headers and audio/transcript frames.
_transport_log = logging.getLogger(__name__ + '.transport')
_transport_log.setLevel(logging.WARNING)


class _DirectConnection(connect):
    def process_redirect(self, exc):
        # Never forward the API key on a redirect.
        return exc


def _usage(event):
    usage = event.get('usage') or (event.get('response') or {}).get('usage') or {}
    if not isinstance(usage, dict):
        return {}
    return {k: usage[k] for k in ('input_tokens', 'output_tokens', 'total_tokens')
            if type(usage.get(k)) is int and usage[k] >= 0}


class Seeduplex:
    def __init__(self, provider):
        opts = provider.extra_options
        if provider.base_url != URL or provider.selected_model != MODEL:
            raise APIException(message='请使用豆包 Seeduplex 官方地址和模型 1.2.6.1')
        if opts.keys() - {'protocol', 'voice', 'speed', 'loudness'}:
            raise APIException(message='不支持的语音配置项')
        if opts.get('voice', VOICES[0]) not in VOICES:
            raise APIException(message='不支持的豆包音色')
        for key in ('speed', 'loudness'):
            value = opts.get(key, 0)
            if type(value) is not int or not -50 <= value <= 100:
                raise APIException(message='语速和音量必须是 -50 至 100 的整数')
        self.options = dict(voice=VOICES[0], speed=0, loudness=0) | opts
        self._key = provider.api_key
        self.ws = None
        self._current = None
        self._discard = set()
        self._cancel_pending = False
        self._expect_script = False
        self._script_id = None
        self._audio_id = None

    async def _send(self, kind, **fields):
        await self.ws.send(json.dumps({'type': kind, **fields}))

    async def connect(self, instructions):
        output = {k: self.options[k] for k in ('voice', 'speed', 'loudness')}
        output['format'] = {'type': 'pcm_s16le', 'rate': 24000}
        async with asyncio.timeout(12):
            self.ws = await _DirectConnection(
                URL, additional_headers={'X-Api-Key': self._key}, proxy=None,
                open_timeout=8, close_timeout=2, compression=None, logger=_transport_log,
            )
            await self._send('session.create', event_id=uuid4().hex, session={
                'id': str(uuid4()), 'model': MODEL, 'instructions': instructions,
                'audio': {'input': {'format': {'type': 'pcm', 'rate': 16000}}, 'output': output},
            }, extension={name: {'extra': {}} for name in ('asr', 'tts', 'dialog')})
            while True:
                event = await self._receive()
                if event['type'] == 'session.created':
                    return

    async def _receive(self):
        event = json.loads(await self.ws.recv())
        if event['type'] in ('error', 'session.closed'):
            raise ConnectionError('Voice service unavailable')
        return event

    async def speak(self, text):
        self._expect_script = True
        self._script_id = None
        speech_id = uuid4().hex
        split = len(text) // 2
        if split:
            await self._send('speech_text_buffer.append', event_id=uuid4().hex,
                             speech_id=speech_id, text=text[:split])
        await self._send('speech_text_buffer.commit', event_id=uuid4().hex,
                         speech_id=speech_id, text=text[split:])

    async def send_audio(self, pcm):
        await self._send('input_audio_buffer.append', audio=base64.b64encode(pcm).decode('ascii'))

    async def mute(self, muted):
        await self._send('input_audio_mute.commit' if muted else 'input_audio_unmute.commit',
                         event_id=uuid4().hex)

    def _drop_current(self):
        if self._current:
            self._discard.add(self._current)
        self._current = None

    def _stop_script(self):
        self._audio_id = None
        self._expect_script = False
        if self._script_id:
            self._discard.add(self._script_id)
        self._script_id = None

    async def interrupt(self):
        if self._cancel_pending:
            return
        self._drop_current()
        self._stop_script()
        self._cancel_pending = True
        await self._send('response.cancel', event_id=uuid4().hex)

    async def events(self, *, guided=False):
        # Only the opening question can use a stream without a TTS start marker:
        # after the first ASR event spontaneous replies and scripts may interleave.
        opening = True
        completed = set()
        while True:
            event = await self._receive()
            kind = event['type']
            rid = event.get('response_id') or ''
            # PCM deltas may carry only event_id. Bind them to the active
            # segment in both modes, including discarded/interrupted replies.
            if kind == 'response.output_audio.started':
                opening = False
                self._audio_id = rid
            elif kind == 'response.output_audio.delta' and not rid:
                rid = self._audio_id or ''
            elif kind in ('response.output_audio.done', 'response.done', 'response.canceled'):
                if not rid or rid == self._audio_id:
                    self._audio_id = None
            if kind.startswith(ASR):
                opening = False
                item = event.get('item_id') or ''
                if item in completed and kind != ASR + 'completed':
                    continue  # A late partial must not reopen a finalized turn or interrupt TTS.
                if guided and item not in completed:
                    self._stop_script()
                    self._drop_current()
                if item and kind == ASR + 'completed':
                    completed.add(item)
                if kind == ASR + 'started':
                    self._drop_current()
                    yield {'type': 'user.speech_started', 'id': item}
                elif kind == ASR + 'delta':
                    # Seeduplex revises the entire hypothesis, not just the last token.
                    yield {'type': 'user.transcript.delta', 'id': item, 'text': event.get('delta', ''),
                           'snapshot': True}
                elif kind == ASR + 'completed':
                    yield {'type': 'user.transcript.final', 'id': item,
                           'text': event.get('transcript') or event.get('text', '')}
                elif kind == ASR + 'failed':
                    yield {'type': 'user.transcript.failed', 'id': item}
            elif kind == 'response.canceled':
                self._cancel_pending = False
                if rid:
                    self._discard.add(rid)
                yield {'type': 'assistant.interrupted'}
            elif kind == 'response.done':
                was_current = bool(rid and self._current == rid)
                if rid:
                    self._discard.add(rid)
                if not rid or was_current:
                    self._drop_current()
                if guided and was_current and rid != self._script_id:
                    yield {'type': 'assistant.proposal.done', 'id': rid}
                if not guided or rid == self._script_id:
                    if guided or not self._audio_id:
                        self._stop_script()
                    yield {'type': 'assistant.done', 'id': rid, 'usage': _usage(event)}
            elif kind.startswith('response.output_') and rid not in self._discard:
                if self._cancel_pending:
                    if rid:
                        self._discard.add(rid)
                    continue
                if guided:
                    if kind == 'response.output_audio.started':
                        if rid and self._expect_script and event.get('tts_type') in ('chat_tts_text', 'external_rag'):
                            self._script_id = rid
                            self._expect_script = False
                    elif opening and self._expect_script and kind == 'response.output_audio.delta':
                        opening = False
                        self._audio_id = rid
                        self._script_id = rid
                        self._expect_script = False
                    if rid != self._script_id:
                        # Never forward unreviewed audio, not even its first packet.
                        if kind == 'response.output_text.done' and rid and not self._expect_script and self._script_id is None:
                            yield {'type': 'assistant.proposal', 'id': rid, 'text': event.get('text') or ''}
                        elif kind in ('response.output_text.delta', 'response.output_audio.started') and rid:
                            self._current = rid
                        continue
                    if kind.startswith('response.output_text.'):
                        continue  # the interview client already has the approved script
                    if kind == 'response.output_audio.done':
                        self._stop_script()
                else:
                    self._current = rid or self._current
                if kind == 'response.output_text.delta':
                    yield {'type': 'assistant.text.delta', 'id': rid, 'text': event.get('delta', '')}
                elif kind == 'response.output_text.done':
                    yield {'type': 'assistant.text.final', 'id': rid, 'text': event.get('text', '')}
                elif kind == 'response.output_audio.done':
                    yield {'type': 'assistant.audio_done', 'id': rid}
                elif kind == 'response.output_audio.delta' and event.get('delta'):
                    yield base64.b64decode(event['delta'], validate=True)

    async def close(self):
        if self.ws is None:
            return
        try:
            with suppress(Exception):
                async with asyncio.timeout(1.5):
                    await self._send('session.close', event_id=uuid4().hex)
                    while json.loads(await self.ws.recv()).get('type') != 'session.closed':
                        pass
        finally:
            await self.ws.close()
