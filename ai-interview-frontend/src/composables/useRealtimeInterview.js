import { computed, onBeforeUnmount, ref } from 'vue'
import { getLiveTicket, getMessages } from '../api/interview'
import { RealtimeAudio } from '../utils/realtimeAudio'

// Only finalized ASR from the gateway is durable. Never send displayed text back.
export function useRealtimeInterview(id, initial, report) {
  const phase = ref('waiting'), index = ref(initial.index), seconds = ref(0)
  const caption = ref(''), draft = ref(''), userCaption = ref(''), pending = ref(false)
  const notice = ref(''), muted = ref(false), speaking = ref(false), listening = ref(false)
  const allowInterrupt = ref(false), recording = ref(false), clips = ref([]), savingClip = ref(false)
  const active = computed(() => phase.value === 'active')
  let audio, socket, recorder, options, disposed = false
  let deadline, firstAudio, heartbeat, tick, cancelTimer, lastResponse, line, blockedUntil = 0
  let cancelling = false, capturing = false, listeningSent = false
  const partials = new Map()

  function record(stream) {
    const chunks = []
    const local = recorder = new MediaRecorder(stream)
    local.ondataavailable = e => { if (e.data.size) chunks.push(e.data) }
    local.onstop = () => {
      savingClip.value = false
      if (disposed || !chunks.length) return
      const type = chunks[0].type || local.mimeType
      clips.value.push({ url: URL.createObjectURL(new Blob(chunks, { type })),
        ext: type.includes('mp4') ? 'm4a' : type.includes('ogg') ? 'ogg' : 'webm' })
    }
    local.onerror = () => { if (local === recorder) pause('本机录音异常，请重新接通。') }
    local.start(1000)
    local.pause()
  }

  function gate() {
    const enabled = active.value && !muted.value && (!line?.terminal || speaking.value) && (allowInterrupt.value ||
      (!speaking.value && audio.context.currentTime >= blockedUntil))
    if (capturing === enabled) return
    capturing = listening.value = enabled
    audio.setMuted(!enabled)
    if (enabled && recorder?.state === 'paused') recorder.resume()
    if (!enabled && recorder?.state === 'recording') recorder.pause()
  }

  function disconnect() {
    clearTimeout(deadline)
    clearTimeout(firstAudio)
    clearTimeout(cancelTimer)
    clearInterval(heartbeat)
    cancelAnimationFrame(tick)
    const old = socket
    socket = null
    old?.close()
    line = null
    listeningSent = cancelling = speaking.value = pending.value = false
    partials.clear()
    userCaption.value = ''
    audio?.interrupt()
    gate()
  }

  function release() {
    disconnect()
    if (recorder && recorder.state !== 'inactive') {
      savingClip.value = true
      recorder.stop()
    }
    recorder = null
    audio?.close()
    audio = null
    blockedUntil = 0
  }

  function pause(reason = '') {
    phase.value = 'paused'
    notice.value = reason
    release()
  }

  function finish() {
    phase.value = 'done'
    release()
    if (!recording.value) report()
  }

  function stopPlayback() {
    clearTimeout(firstAudio)
    if (speaking.value) blockedUntil = audio.context.currentTime + .45
    audio.interrupt()
    line = null
    speaking.value = false
    gate()
  }

  function interrupt() {
    if (!active.value || !speaking.value) return
    // The server may have finished long before our local PCM queue has drained.
    if (!line?.done) {
      cancelling = true
      socket.send('interrupt')
      cancelTimer = setTimeout(() => pause('打断未得到响应，请重新接通。'), 5000)
    } else socket.send('playback.stopped')
    caption.value = ''
    stopPlayback()
  }

  function toggleMute() {
    if (!active.value) return
    listeningSent = false
    muted.value = !muted.value
    socket.send(muted.value ? 'mute' : 'unmute')
    gate()
  }

  function command(action) {
    if (!active.value || pending.value) return
    phase.value = 'switching'
    stopPlayback()
    socket.send(action)
    deadline = setTimeout(() => pause('未收到换题结果，请重新接通。'), 15000)
  }

  // No word timestamps: follow the actual output clock, not arrival time. Before
  // audio_done, pace the available text conservatively; then fit the remaining queue.
  function render() {
    const now = audio.context.currentTime
    if (line?.start != null) {
      // A provider may omit audio_done. Wait for the local queue plus a safety gap.
      if (!line.done && now > audio.nextTime + 2) line.done = true
      const elapsed = Math.max(0, now - line.start)
      const progress = line.done ? Math.min(1, elapsed / (audio.nextTime - line.start)) : 0
      const text = line.text || line.prompt
      const count = line.done ? Math.ceil(progress * text.length) : Math.ceil(elapsed * 5)
      line.shown = Math.max(line.shown, count)
      caption.value = text.slice(0, line.shown)
      if (line.done && now >= audio.nextTime && speaking.value) {
        speaking.value = false
        blockedUntil = audio.nextTime + .45
      }
    }
    gate()
    // Headphones can capture during playback. Silence still starts only after the
    // last queued sample and the echo guard, never on the provider's audio_done.
    // Muting the microphone must not block an end-of-call playback receipt.
    const playedFarewell = line?.terminal && line.handoff && line.done && line.start != null
    if (!listeningSent && active.value && (capturing || playedFarewell) && !speaking.value &&
        !pending.value && !cancelling && now >= blockedUntil && socket?.readyState === WebSocket.OPEN) {
      if (line?.handoff) {
        socket.send(`played:${line.handoff}`)
        line.handoff = null
      } else socket.send('listening')
      listeningSent = true
    }
    tick = requestAnimationFrame(render)
  }

  function newLine(prompt = '', id = '') {
    listeningSent = false
    userCaption.value = ''
    line = { prompt, id, text: '', shown: 0, done: false, start: null }
    caption.value = ''
  }

  function expectSpeech(text) {
    newLine(text)
    speaking.value = true
    gate()
    clearTimeout(firstAudio)
    firstAudio = setTimeout(() => pause('没有收到面试官的声音，请重新接通。'), 15000)
  }

  function receive(data) {
    lastResponse = Date.now()
    if (data instanceof ArrayBuffer) {
      if (cancelling || !active.value || !data.byteLength) return
      if (!line || line.done) newLine()
      notice.value = ''
      speaking.value = true
      gate()
      const start = audio.play(data)
      line.start ??= start
      clearTimeout(firstAudio)
      return
    }
    const e = JSON.parse(data)
    if (e.type === 'error' || e.type === 'session.paused') return pause(e.message)
    if (e.type === 'session.advanced') {
      if (e.state.finished) return finish()
      if (e.state.index !== index.value) draft.value = ''
      index.value = e.state.index
      return dial(audio)
    }
    if (e.type === 'session.ready') {
      clearTimeout(deadline)
      phase.value = 'active'
      index.value = e.state.index
      draft.value = e.state.draft || ''
      if (muted.value) socket.send('mute')
      expectSpeech(e.state.opening || e.state.prompt)
      render()
    } else if (e.type === 'assistant.cue' && active.value && !cancelling) {
      notice.value = ''
      expectSpeech(e.text)
    } else if (e.type === 'notice') {
      clearTimeout(deadline)
      notice.value = e.message
      phase.value = 'active'
      gate()
    } else if (e.type.startsWith('user.')) {
      if (e.duplicate) return
      listeningSent = false
      const item = e.id || ''
      if (e.type === 'user.speech_started' || e.type === 'user.transcript.delta') {
        if (line) stopPlayback()
        notice.value = caption.value = ''
        if (item) partials.delete('')
        partials.set(item, (e.snapshot ? '' : partials.get(item) || '') + (e.text || ''))
      } else {
        partials.delete('')
        partials.delete(item)
        if (e.type === 'user.transcript.final') {
          draft.value = e.draft
          // An ASR final can arrive after the first samples of the reply.
          if (!line || (line.done && !speaking.value && !pending.value && !line.handoff)) {
            line = null
            caption.value = ''
            userCaption.value = e.text ?? e.draft?.split('\n').at(-1) ?? ''
          }
        } else {
          userCaption.value = ''
          notice.value = e.message || '这段没听清，请再说一次。'
        }
      }
      pending.value = partials.size > 0
      if (pending.value && !line) userCaption.value = [...partials.values()].join('')
    } else if (e.type === 'assistant.handoff') {
      if (line && !cancelling && (!line.id || !e.id || line.id === e.id)) {
        line.terminal = e.action === 'finish'
        line.handoff = e.token
        listeningSent = false
      }
    } else if (e.type === 'assistant.interrupted') {
      clearTimeout(cancelTimer)
      cancelling = false
      caption.value = ''
      stopPlayback()
    } else if (!cancelling && active.value && e.type.startsWith('assistant.text.')) {
      if (!line || (line.done && !line.id) || (line.id && e.id && line.id !== e.id)) newLine('', e.id)
      line.id ||= e.id
      line.text = e.type.endsWith('.delta') ? line.text + e.text : (e.text || line.text)
      if (line.done && line.start == null) caption.value = line.text
    } else if (e.type === 'assistant.audio_done' || e.type === 'assistant.done') {
      if (line && (!line.id || !e.id || e.id === line.id)) {
        line.id ||= e.id
        line.done = true
        if (line.start == null) {
          clearTimeout(firstAudio)
          speaking.value = false
          const text = line.text || line.prompt
          caption.value = text
          notice.value = '未收到朗读音频。可以直接回答，或请面试官再讲一次。'
          gate()
        }
      }
    }
  }

  async function dial(device) {
    phase.value = 'connecting'
    disconnect()
    notice.value = caption.value = ''
    try {
      const { ticket } = await getLiveTicket(id)
      if (device !== audio) return
      const url = new URL(`/api/v1/interviews/${id}/live`, location.href)
      url.protocol = location.protocol === 'https:' ? 'wss:' : 'ws:'
      const ws = socket = new WebSocket(url)
      ws.binaryType = 'arraybuffer'
      deadline = setTimeout(() => pause('连接超时，请重试。'), 25000)
      ws.onopen = () => {
        if (socket !== ws) return
        ws.send(ticket)
        lastResponse = Date.now()
        heartbeat = setInterval(() => {
          if (Date.now() - lastResponse > 35000) return pause('网络连接超时。')
          if (ws.readyState === WebSocket.OPEN) ws.send('ping')
        }, 15000)
      }
      ws.onmessage = ({ data }) => {
        if (ws !== socket) return
        try { receive(data) } catch { pause('语音数据异常，请重新接通。') }
      }
      ws.onclose = () => { if (ws === socket) pause('连接已断开，请重新接通。') }
    } catch (e) {
      if (audio === device) pause(e.message || '语音服务暂不可用。')
    }
  }

  async function connect(entry) {
    const retry = !entry
    options = entry || options
    allowInterrupt.value = !!options.allowInterrupt
    recording.value = !!options.record
    phase.value = 'connecting'
    notice.value = ''
    let device
    try {
      device = audio = new RealtimeAudio()
      await device.open(frame => {
        if (device !== audio || !capturing || socket?.readyState !== WebSocket.OPEN) return
        if (socket.bufferedAmount > 32000) return pause('网络拥堵，请在连接稳定后重试。')
        socket.send(frame)
      }, () => { if (device === audio) pause('麦克风已断开，请检查设备。') })
      if (audio !== device) return
      device.setMuted(true)
      if (retry) {
        // A lost terminal event must not cause an extra turn or a second report.
        const latest = await getMessages(id)
        if (audio !== device) return
        if (latest.status === 'completed') return finish()
      }
      if (recording.value) record(device.stream)
      if (document.hidden) return pause()
      await dial(device)
    } catch (e) {
      if (!disposed && phase.value === 'connecting' && (!device || device === audio)) {
        pause(e.message || '请检查麦克风权限和音频设备。')
      }
    }
  }

  const clock = setInterval(() => { if (active.value) seconds.value++ }, 1000)
  function hide() {
    if (document.hidden && (audio || socket)) pause('页面已切到后台，面试已暂停。')
  }
  document.addEventListener('visibilitychange', hide)
  window.addEventListener('pagehide', hide)
  onBeforeUnmount(() => {
    disposed = true
    phase.value = 'closed'
    release()
    clearInterval(clock)
    document.removeEventListener('visibilitychange', hide)
    window.removeEventListener('pagehide', hide)
    for (const clip of clips.value) URL.revokeObjectURL(clip.url)
  })
  return { phase, index, active, speaking, listening, allowInterrupt, muted, recording, clips, savingClip,
    seconds, draft, userCaption, caption, pending, notice, connect, interrupt, toggleMute, pause, command }
}
