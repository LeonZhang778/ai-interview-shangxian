<template>
  <Teleport to="body">
    <dialog ref="dialog" aria-labelledby="trial-heading" @cancel.prevent="dismiss">
      <header>
        <h2 id="trial-heading">实时试音 · {{ provider.name }}</h2>
        <button type="button" aria-label="关闭试音" @click="dismiss"><BaseIcon name="x" :size="18" /></button>
      </header>
      <p>开始后，麦克风音频将经服务器发送给豆包，可能消耗额度。每次最多 3 分钟，建议佩戴耳机，避免外放回声。</p>
      <div class="status" role="status" :class="{ failed }">
        <strong>{{ message }}</strong>
        <span v-if="phase === 'live'">剩余 {{ remaining }} 秒</span>
      </div>
      <div ref="log" class="log" role="log" aria-label="实时转写">
        <div v-if="!lines.length" class="placeholder">
          <BaseIcon name="volume" :size="24" />
          <strong>{{ phase === 'live' ? '可以说话了' : '实时转写' }}</strong>
          <span>试着说：“你好，请问我一个面试问题。”</span>
        </div>
        <div v-for="(line, index) in lines" :key="index" class="line" :class="line.role">
          <b>{{ line.role === 'user' ? '我' : '面试官' }}</b><span>{{ line.text }}</span>
        </div>
      </div>
      <p>本次已报告用量 · {{ usageLabel }}<br />转写随模型返回更新，可能与播放略有时差。关闭窗口后清空。</p>
      <footer>
        <button v-if="phase === 'idle'" type="button" class="btn-primary" @click="start">开始试音</button>
        <template v-else>
          <template v-if="phase === 'live'">
            <button type="button" @click="toggleMute">{{ muted ? '恢复麦克风' : '静音' }}</button>
            <button type="button" @click="interrupt">打断面试官</button>
          </template>
          <button type="button" :disabled="phase === 'ending'" @click="stop">{{ phase === 'starting' ? '取消连接' : '结束试音' }}</button>
        </template>
      </footer>
    </dialog>
  </Teleport>
</template>

<script setup>
import { computed, nextTick, onMounted, onUnmounted, ref } from 'vue'
import BaseIcon from './BaseIcon.vue'
import { aiProviderApi } from '../api'
import { TrialAudio } from '../utils/realtimeAudio.js'

const props = defineProps({ provider: { type: Object, required: true } })
const emit = defineEmits(['close', 'finished'])
const dialog = ref(null)
const log = ref(null)
const phase = ref('idle')
const message = ref('等待开始')
const failed = ref(false)
const remaining = ref(0)
const muted = ref(false)
const lines = ref([])
const usage = ref({})
const usageLabel = computed(() => {
  const labels = { input_tokens: '输入', output_tokens: '输出', total_tokens: '总计' }
  return Object.entries(labels).filter(([key]) => key in usage.value)
    .map(([key, label]) => `${label} ${usage.value[key]} tokens`).join(' / ') || '厂商未返回'
})
let current = null
let closing = false

function transcript(event) {
  const role = event.type.split('.')[0]
  let line = lines.value.findLast(row => row.role === role && (event.id ? row.id === event.id : !row.done))
  if (!line) {
    lines.value.push({ role, id: event.id, text: '' })
    line = lines.value.at(-1)
  }
  if (event.type.endsWith('.delta')) line.text += event.text
  else {
    line.text = event.text || line.text || '未能识别这段语音'
    line.done = true
  }
  nextTick(() => { if (log.value) log.value.scrollTop = log.value.scrollHeight })
}

function receive(run, data) {
  if (data instanceof ArrayBuffer) {
    if (phase.value === 'live' && !run.cancelTimer) run.audio.play(data)
    return
  }
  const event = JSON.parse(data)
  if (event.type === 'error') return finish(run, event.message, true)
  if (event.type === 'session.closed') return finish(run, event.message)
  if (phase.value === 'ending') return
  if (event.type === 'session.ready') {
    clearTimeout(run.timeout)
    phase.value = 'live'
    message.value = '麦克风已开启'
    run.audio.setMuted(false)
    remaining.value = event.limit
    const end = Date.now() + event.limit * 1000
    run.timer = setInterval(() => {
      remaining.value = Math.max(0, Math.ceil((end - Date.now()) / 1000))
      if (!remaining.value) stop()
    }, 1000)
  } else if (event.type === 'user.speech_started' || event.type === 'assistant.interrupted') {
    run.audio.interrupt()
    if (event.type === 'assistant.interrupted') {
      clearTimeout(run.cancelTimer)
      run.cancelTimer = null
    }
  } else if (event.type === 'assistant.done') {
    if (event.id && run.counted.has(event.id)) return
    if (event.id) run.counted.add(event.id)
    for (const [key, count] of Object.entries(event.usage || {})) {
      usage.value[key] = (usage.value[key] ?? 0) + count
    }
  } else if (event.type.startsWith('user.transcript.') || event.type.startsWith('assistant.text.')) {
    transcript(event)
  }
}

async function start() {
  if (current) return
  const run = { counted: new Set() }
  current = run
  lines.value = []
  usage.value = {}
  failed.value = muted.value = false
  phase.value = 'starting'
  message.value = '正在请求麦克风权限…'
  try {
    run.audio = new TrialAudio()
    await run.audio.open(frame => {
      if (current !== run || phase.value !== 'live' || muted.value || run.socket.readyState !== WebSocket.OPEN) return
      if (run.socket.bufferedAmount > 32000) return finish(run, '网络拥堵，已停止试音，请重试。', true)
      run.socket.send(frame)
    }, () => finish(run, '音频设备已断开，请检查麦克风。', true))
    if (current !== run) return
    message.value = '正在建立语音会话…'
    run.timeout = setTimeout(() => finish(run, '连接超时，请重试。', true), 25000)
    const { ticket } = await aiProviderApi.voiceTicket(props.provider.id)
    if (current !== run) return
    const scheme = location.protocol === 'https:' ? 'wss:' : 'ws:'
    const socket = new WebSocket(`${scheme}//${location.host}/api/v1/backoffice/ai-providers/${props.provider.id}/voice/trial`)
    run.socket = socket
    socket.binaryType = 'arraybuffer'
    socket.onopen = () => { if (current === run) socket.send(ticket) }
    socket.onmessage = ({ data }) => {
      if (current !== run) return
      try { receive(run, data) }
      catch { finish(run, '无法处理返回的语音数据，请重试。', true) }
    }
    socket.onclose = socket.onerror = () => finish(run, '语音连接已断开，请检查网络后重试。', true)
  } catch (error) {
    const hints = { NotAllowedError: '麦克风权限被拒绝，请允许访问后重试。', NotFoundError: '未找到麦克风。', NotReadableError: '麦克风不可用，请检查设备是否被占用。' }
    finish(run, hints[error.name] || error.message || '无法开始试音。', true)
  }
}

function toggleMute() {
  if (current?.socket?.readyState !== WebSocket.OPEN) return
  muted.value = !muted.value
  current.socket.send(muted.value ? 'mute' : 'unmute')
  current.audio.setMuted(muted.value)
  message.value = muted.value ? '已静音，暂停上传' : '麦克风已开启'
}
function interrupt() {
  const run = current
  if (run?.socket?.readyState !== WebSocket.OPEN || run.cancelTimer) return
  run.audio.interrupt()
  // Discard frames already in transit until the vendor acknowledges cancellation.
  run.cancelTimer = setTimeout(() => finish(run, '未收到打断确认，请重新试音。', true), 6000)
  run.socket.send('interrupt')
}
function finish(run, text, error = false) {
  if (!run || current !== run) return
  current = null
  clearTimeout(run.timeout)
  clearTimeout(run.cancelTimer)
  clearInterval(run.timer)
  run.audio?.close()
  run.socket?.close()
  phase.value = 'idle'
  message.value = text
  failed.value = error
  if (run.socket) emit('finished')
  if (closing) emit('close')
}
function stop() {
  const run = current
  if (phase.value === 'ending') return
  if (phase.value !== 'live' || run.socket.readyState !== WebSocket.OPEN) return finish(run, '已取消连接')
  phase.value = 'ending'
  message.value = '麦克风已关闭，正在结束会话…'
  clearTimeout(run.cancelTimer)
  clearInterval(run.timer)
  run.audio.close()
  run.socket.send('stop')
  run.timeout = setTimeout(() => finish(run, '已断开，未收到结束确认。', true), 6000)
}
function dismiss() {
  if (!current) return emit('close')
  closing = true
  stop()
}
function release() { finish(current, '已断开') }
onMounted(() => {
  dialog.value.showModal()
  window.addEventListener('pagehide', release)
})
onUnmounted(() => {
  window.removeEventListener('pagehide', release)
  release()
})
</script>

<style scoped>
dialog { margin:auto; width:min(540px,94vw); max-height:92dvh; border:1px solid var(--admin-border); border-radius:18px; padding:22px; background:var(--admin-bg-card); color:var(--admin-text-primary); }
dialog::backdrop { background:rgba(15,23,42,.42); }
header,footer,.status { display:flex; align-items:center; justify-content:space-between; gap:8px; }
h2 { margin:0; font-size:18px; overflow-wrap:anywhere; }
p { margin:12px 0; font-size:12px; line-height:1.7; color:var(--admin-text-secondary); }
.status { margin-bottom:10px; font-size:13px; color:var(--admin-primary); }
.failed { color:var(--admin-danger); }
.log { height:clamp(160px,35vh,360px); padding:14px; border-radius:12px; overflow:auto; background:var(--admin-bg-muted); }
.placeholder { display:flex; flex-direction:column; align-items:center; justify-content:center; gap:8px; height:100%; font-size:13px; color:var(--admin-text-muted); }
.line { display:grid; grid-template-columns:44px 1fr; font-size:14px; line-height:1.7; overflow-wrap:anywhere; }
.line + .line { margin-top:14px; }
.line b { font-size:12px; color:var(--admin-text-muted); }
.assistant b { color:var(--admin-primary); }
footer { justify-content:flex-end; flex-wrap:wrap; }
button:not(.btn-primary) { background:transparent; border:1px solid var(--admin-border); color:inherit; padding:8px 10px; }
header button { display:flex; border:none !important; }
</style>
