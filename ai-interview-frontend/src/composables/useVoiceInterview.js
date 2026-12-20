import { computed, onBeforeUnmount, ref } from 'vue'
import { submitVoiceTurn } from '../api/interview'
import { Recognition, openMic, stopMic, utterance } from '../utils/voiceDevices'

const ECHO_TAIL_MS = 450
const clean = text => text.replace(/[\s，,。.？！?!、：:；;]/g, '').toLowerCase()
const reassurances = [
  '可以慢慢想，我在听。', '不急，从你最熟悉的部分说起就好。',
  '不用组织得很完整，先说说你的思路吧。', '就当我们在聊一次项目经历吧。'
]
const checks = ['你能听到我的声音吗？', '还在吗？需要我重复一下问题吗？', '声音还清楚吗？']

export function useVoiceInterview(id, onFinish) {
  const state = ref(null), phase = ref('waiting'), muted = ref(false)
  const draft = ref(''), interim = ref(''), spoken = ref(''), error = ref('')
  const supplement = ref(false), confirming = ref(false), seconds = ref(0)
  const recording = ref(false), audioUrl = ref(''), audioReady = ref(false), audioExt = ref(''), retry = ref(null)
  const answer = computed(() => draft.value + interim.value)
  const active = computed(() => ['speaking', 'listening'].includes(phase.value))
  const allowInterrupt = ref(false)
  const capturing = computed(() => !muted.value && (phase.value === 'listening' ||
    (phase.value === 'speaking' && allowInterrupt.value)))
  const canFinish = computed(() => !!(state.value?.index || state.value?.follow_up || answer.value.trim()))
  let recognizer, line, timer, restart, tail, captionTimer, elapsed, disposed = false, recordingMic, recorder
  let lastSpeech = '', echoUntil = 0, checked = false, encouraged = false, failures = 0
  const chunks = []
  // Keep track of lines already heard across reloads without persisting any speech.
  const key = `voice-hints:${id}`
  let used = []
  try { used = JSON.parse(sessionStorage.getItem(key) || '[]') } catch { /* storage disabled */ }
  function pick(lines) {
    const unused = lines.filter(text => !used.includes(text))
    let recent = []
    try { recent = JSON.parse(sessionStorage.getItem('voice-recent') || '[]') } catch { /* optional */ }
    const fresh = unused.filter(text => !recent.includes(text))
    const choices = fresh.length ? fresh : unused
    const text = choices[Math.floor(Math.random() * choices.length)]
    if (text) {
      used.push(text)
      try {
        sessionStorage.setItem(key, JSON.stringify(used))
        sessionStorage.setItem('voice-recent', JSON.stringify([...recent, text].slice(-4)))
      } catch { /* optional */ }
    }
    return text
  }

  function syncRecorder() {
    const enabled = capturing.value
    recordingMic?.getAudioTracks().forEach(track => { track.enabled = enabled })
    if (enabled && recorder?.state === 'paused') recorder.resume()
    if (!enabled && recorder?.state === 'recording') recorder.pause()
  }
  async function connect({ record, allowInterrupt: interrupt = false }) {
    allowInterrupt.value = interrupt
    phase.value = 'connecting'
    error.value = ''
    if (record) {
      try {
        const mic = await openMic()
        if (disposed || phase.value !== 'connecting') return stopMic(mic)
        recordingMic = mic
        recorder = new MediaRecorder(mic)
        recorder.ondataavailable = e => { if (e.data.size) chunks.push(e.data) }
        recorder.onstop = () => {
          if (disposed) return
          audioReady.value = true
          if (!chunks.length) return
          const type = chunks[0].type || recorder.mimeType
          audioExt.value = type.includes('mp4') ? 'm4a' : type.includes('ogg') ? 'ogg' : 'webm'
          audioUrl.value = URL.createObjectURL(new Blob(chunks, { type }))
          chunks.length = 0
        }
        function interrupted() {
          if (disposed || phase.value === 'done') return
          if (recorder.state !== 'inactive') recorder.stop()
          stopMic(mic)
          if (active.value) pause('录音设备已断开，继续面试将不再录音。')
        }
        recorder.onerror = interrupted
        mic.getAudioTracks()[0].onended = interrupted
        recordingMic.getAudioTracks().forEach(track => { track.enabled = false })
        recorder.start(1000)
        syncRecorder()
        recording.value = true
      } catch {
        stopMic(recordingMic)
        phase.value = 'waiting'
        error.value = '录音启动失败，请重新检测或关闭本机录音。'
        return
      }
    }
    elapsed = setInterval(() => { if (active.value) seconds.value++ }, 1000)
    if (document.hidden) return pause('页面已切到后台，面试已暂停。')
    speak(state.value.prompt)
  }
  function cancelSpeech() {
    clearTimeout(tail)
    clearTimeout(captionTimer)
    spoken.value = ''
    if (!line) return
    line.onstart = line.onboundary = line.onend = line.onerror = null
    line = null
    speechSynthesis.cancel()
    echoUntil = Date.now() + 850
  }
  function speak(text) {
    clearTimeout(timer)
    cancelSpeech()
    phase.value = 'speaking'
    // Recognition owns its own microphone. Muting our recorder alone cannot stop echo.
    if (!allowInterrupt.value) stopListening()
    syncRecorder()
    lastSpeech = clean(text)
    try { line = utterance(text) } catch { return pause('无法加载中文语音，请检查浏览器设置。') }
    const current = line
    // Some voices send only sentence boundaries, or none. Estimate between sparse events.
    function advance(end, delay = 220) {
      if (line !== current) return
      clearTimeout(captionTimer)
      if (end > spoken.value.length) spoken.value = text.slice(0, end)
      if (spoken.value.length < text.length) {
        captionTimer = setTimeout(() => advance(spoken.value.length + 1), delay)
      }
    }
    line.onstart = () => advance(1)
    line.onboundary = ({ charIndex, charLength, name }) => {
      const length = name === 'word' && charLength > 0 && charLength <= 12 ? charLength : 1
      // Give word events priority over the estimate, especially at short pauses.
      advance(charIndex + length, name === 'word' ? 550 : 220)
    }
    function startListening() {
      spoken.value = ''
      phase.value = 'listening'
      listen()
      syncRecorder()
      schedule()
    }
    line.onend = () => {
      if (line !== current) return
      clearTimeout(captionTimer)
      line = null
      spoken.value = text
      if (allowInterrupt.value) {
        echoUntil = Date.now() + 850
        startListening()
      } else {
        // Stay in speaking mode until the loudspeaker tail has cleared.
        tail = setTimeout(startListening, ECHO_TAIL_MS)
      }
    }
    line.onerror = () => {
      if (line === current) pause('播放失败，请检查中文语音设置，再继续面试。')
    }
    try { speechSynthesis.speak(line) } catch { return current.onerror() }
    if (allowInterrupt.value) listen()
  }
  function stopListening() {
    clearTimeout(timer)
    clearTimeout(restart)
    if (recognizer) {
      recognizer.onresult = recognizer.onerror = recognizer.onend = null
      recognizer.abort()
      recognizer = null
    }
    draft.value += interim.value
    interim.value = ''
  }
  function listen() {
    if (!capturing.value || recognizer || disposed) return
    const current = new Recognition()
    recognizer = current
    current.lang = 'zh-CN'
    current.continuous = current.interimResults = true
    current.onresult = event => {
      if (recognizer === current && capturing.value) receive(event)
    }
    current.onerror = ({ error: code }) => {
      if (recognizer !== current || code === 'no-speech') return
      pause(code === 'network' ? '语音识别网络中断，请检查连接后继续。' : '无法识别语音，请检查麦克风权限和浏览器语音服务。')
    }
    const began = Date.now()
    current.onend = () => {
      if (recognizer !== current) return
      recognizer = null
      draft.value += interim.value
      interim.value = ''
      failures = Date.now() - began < 1000 ? failures + 1 : 0
      if (failures >= 3) return pause('语音服务暂时不可用，请稍后再试。')
      restart = setTimeout(listen, 250)
    }
    try { current.start() } catch { pause('语音识别启动失败，请检查权限后再试。') }
  }
  function receive(event) {
    let partial = '', final = ''
    for (let i = event.resultIndex; i < event.results.length; i++) {
      const result = event.results[i], text = result[0].transcript.trim()
      if (!clean(text)) continue
      if ((line || Date.now() < echoUntil) && lastSpeech.includes(clean(text))) continue
      if (result.isFinal) final += text
      else partial += text
    }
    if (!partial && !final) return
    cancelSpeech()
    phase.value = 'listening'
    const checkedBeforeReply = checked
    if (final) checked = false
    interim.value = partial
    if (final && !partial && control(clean(final), checkedBeforeReply)) return
    draft.value += final
    schedule()
  }
  function control(text, checkedBeforeReply) {
    if (/^(请)?(再说一遍|重复一下问题|重复问题|再问一遍)$/.test(text)) {
      speak(state.value.prompt)
    } else if (/^(暂停|暂停面试)$/.test(text)) {
      pause()
    } else if (/^(结束面试|我要结束面试)$/.test(text)) {
      askFinish()
    } else if (/^(跳过|跳过这题|下一题)$/.test(text)) {
      send('skip', '')
    } else if (/^(我想补充|补充上一题|我想补充上一题)$/.test(text) && !draft.value && (state.value.index || state.value.follow_up)) {
      supplement.value = true
      speak('好，你想补充什么？')
    } else if (/^(让我想想|我想一下|稍等一下|让我想一下|我再想想)$/.test(text)) {
      schedule(true)
    } else if (checkedBeforeReply && /^(能听到|能听得到|听得到|可以听到|听得见|我在)$/.test(text)) {
      speak(state.value.prompt)
    } else return false
    return true
  }
  function schedule(thinking = false) {
    clearTimeout(timer)
    if (phase.value !== 'listening' || muted.value) return
    const text = clean(answer.value)
    const unfinished = thinking || /(?:因为|然后|所以|比如|首先|其次|就是|还有|但是|一个|呃|嗯|想一下|想想)$/.test(text)
    if (text && !unfinished) {
      timer = setTimeout(() => send(supplement.value ? 'supplement' : 'answer', answer.value), interim.value ? 5200 : 3400)
      return
    }
    timer = setTimeout(() => {
      if (checked) return pause('暂时没有听到声音，已帮你暂停。')
      if (unfinished && !encouraged) {
        encouraged = true
        const hint = pick(reassurances)
        if (hint) return speak(hint)
      }
      checked = true
      const check = pick(checks)
      if (check) speak(check)
      else pause('暂时没有听到声音，已帮你暂停。')
    }, checked ? 18000 : unfinished ? 8500 : 15000)
  }
  function pause(message = '') {
    cancelSpeech()
    stopListening()
    phase.value = 'paused'
    error.value = message
    syncRecorder()
  }
  function resume() {
    confirming.value = false
    checked = muted.value = false
    failures = 0
    error.value = ''
    if (answer.value) {
      phase.value = 'listening'
      listen()
      syncRecorder()
      schedule(true)
    } else speak(supplement.value ? '请继续补充。' : state.value.prompt)
  }
  function mute() {
    muted.value = !muted.value
    if (muted.value) stopListening()
    else { listen(); schedule(true) }
    syncRecorder()
  }
  function askFinish() {
    pause()
    confirming.value = true
  }
  function rejectLongTurn(message) {
    retry.value = null
    draft.value = ''
    supplement.value = false
    pause(`${message}，本轮未保存。请继续后简短重答，或说「跳过这题」。`)
  }
  async function send(action, text) {
    cancelSpeech()
    stopListening()
    confirming.value = false
    phase.value = 'saving'
    syncRecorder()
    error.value = ''
    if (action === 'finish' && supplement.value && text.trim()) action = 'finish_supplement'
    const payload = retry.value || { revision: state.value.revision, action, answer: text.trim() }
    if (payload.answer.length > 5000) return rejectLongTurn('单次回答不能超过 5000 字')
    try {
      const next = await submitVoiceTurn(id, payload)
      if (disposed) return
      retry.value = null
      state.value = next
      draft.value = ''
      checked = encouraged = supplement.value = muted.value = false
      if (next.finished) {
        phase.value = 'done'
        release()
        if (!recording.value) onFinish()
      } else if (document.hidden) pause('页面已切到后台，面试已暂停。')
      else speak(next.prompt)
    } catch (e) {
      if (disposed) return
      if (e.data?.reason === 'voice_limit') return rejectLongTurn(e.message)
      retry.value = payload
      pause(`这轮还没确认保存：${e.message}`)
    }
  }
  function release() {
    clearInterval(elapsed)
    cancelSpeech()
    stopListening()
    if (recorder && recorder.state !== 'inactive') recorder.stop()
    stopMic(recordingMic)
  }
  function visibility() {
    if (document.hidden && active.value) pause('页面已切到后台，面试已暂停。')
  }
  document.addEventListener('visibilitychange', visibility)
  onBeforeUnmount(() => {
    disposed = true
    document.removeEventListener('visibilitychange', visibility)
    release()
    if (audioUrl.value) URL.revokeObjectURL(audioUrl.value)
  })
  return { state, phase, active, capturing, allowInterrupt, spoken, muted, error, recording, audioUrl, audioReady, audioExt, answer, seconds, supplement,
    canFinish, confirming, retry, connect, mute, pause, resume, askFinish, send, repeat: () => speak(state.value.prompt) }
}
