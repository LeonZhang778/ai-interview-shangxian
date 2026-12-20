<template>
  <dialog ref="panel" aria-labelledby="lobby-title" @cancel.prevent="close">
    <button class="close" aria-label="关闭" @click="close"><BaseIcon name="x" :size="20" /></button>
    <span class="eyebrow">{{ testing ? '面试候场室' : '选择面试方式' }}</span>
    <h2 id="lobby-title">{{ testing ? '先试试声音' : '是否进入沉浸式面试体验？' }}</h2>
    <template v-if="!testing">
      <p>面试官会实时提问和追问。你说的话将自动转写，无需手动输入，不能反复编辑。面试结束后再统一查看评分和建议。</p>
      <button class="btn-primary" @click="checkVoice">是，进入候场室</button>
      <button class="btn-secondary" @click="start('text')">否，使用文字面试</button>
    </template>
    <template v-else-if="checking || unavailable">
      <p v-if="checking" role="status">正在检查实时语音服务…</p>
      <template v-else>
        <p role="alert">暂时无法确认语音服务状态，请稍后重试。</p>
        <button class="btn-primary" @click="checkVoice">重新检查</button>
      </template>
      <button class="btn-ghost" @click="start('text')">改用文字面试</button>
    </template>
    <template v-else>
      <p><strong>{{ live ? '实时语音面试' : '浏览器兼容模式' }}</strong> · {{ live ? '像聊天一样回答，面试官会根据你的回答追问或换题。可以随时提问、要提示，或说「让我想想」。长时间无回应会暂停。' : '使用浏览器识别和朗读，停顿后自动提交。' }}</p>
      <p>试着说一句话，看看音量条是否有变化。默认在面试官说完后才收音，避免把外放当成你的回答。</p>
      <div class="devices">
        <button class="btn-secondary" :disabled="!!issue || busy" @click="testMic">{{ busy ? '等待授权…' : ready ? '重新检测' : '检测麦克风' }}</button>
        <button class="btn-secondary" :disabled="!!issue" @click="preview"><BaseIcon name="volume" /> {{ live ? '检测扬声器' : '试听面试官' }}</button>
      </div>
      <div class="meter"><i :style="{width: level + '%'}" /></div>
      <small v-if="issue || error" role="alert">{{ issue || error }}</small>
      <small v-else role="status">{{ ready ? '麦克风已连接' : '尚未连接麦克风' }}</small>
      <div class="privacy">
        <label><input v-model="allowInterrupt" type="checkbox" /> 允许开口打断面试官（仅建议戴耳机时开启）</label>
        <label v-if="canRecord"><input v-model="record" type="checkbox" /> 在本机录制我的声音，结束后可下载</label>
        <span v-if="live">接通后，麦克风音频经本站实时转发给语音服务商。本站保存回答、求助等互动转写及面试官提示，供面试后复盘，不保存原始音频。</span>
        <span v-else>浏览器可能将语音发送给其识别服务。本站只保存转写后的回答，不上传录音。</span>
        离开页面将丢失未下载的本机录音。
      </div>
      <button class="btn-primary" :disabled="!ready" @click="start('voice')">接通面试</button>
      <button class="btn-ghost" @click="resume ? close() : start('text')">{{ resume ? '返回工作台' : '改用文字面试' }}</button>
    </template>
  </dialog>
</template>

<script setup>
import { getVoiceCapabilities } from '../api/interview'
import { ref, computed, onBeforeUnmount } from 'vue'
import BaseIcon from './BaseIcon.vue'
import { deviceIssue, openMic, stopMic, utterance } from '../utils/voiceDevices'

const emit = defineEmits(['start', 'cancel'])
const props = defineProps({ resume: Boolean, realtime: Boolean })
const panel = ref(null), testing = ref(false), busy = ref(false), ready = ref(false)
const error = ref(''), level = ref(0), record = ref(false), allowInterrupt = ref(false)
const canRecord = !!window.MediaRecorder
const live = ref(false), checking = ref(false), unavailable = ref(false)
const issue = computed(() => deviceIssue(live.value))
let tone
async function checkVoice() {
  const token = ++attempt
  testing.value = checking.value = true
  unavailable.value = false
  try {
    const result = await getVoiceCapabilities()
    if (token === attempt) live.value = result?.realtime === true
  } catch {
    if (token === attempt) unavailable.value = true
  } finally {
    if (token === attempt) checking.value = false
  }
}
let stream, context, frame, sample, attempt = 0
function open() {
  live.value = props.realtime
  checking.value = unavailable.value = false
  testing.value = props.resume
  record.value = allowInterrupt.value = false
  error.value = ''
  panel.value.showModal()
}
defineExpose({ open })
function cleanup() {
  attempt++
  tone?.close()
  tone = null
  cancelAnimationFrame(frame)
  context?.close()
  context = null
  stopMic(stream)
  stream = null
  if (sample) {
    sample.onerror = null
    speechSynthesis.cancel()
    sample = null
  }
  level.value = 0
  ready.value = busy.value = false
}
function close() {
  cleanup()
  panel.value.close()
  emit('cancel')
}
function start(mode) {
  cleanup()
  panel.value.close()
  emit('start', { mode, realtime: live.value, record: record.value, allowInterrupt: allowInterrupt.value })
}
function preview() {
  if (live.value) {
    if (tone) return
    const audio = tone = new AudioContext()
    const note = audio.createOscillator(), volume = audio.createGain()
    note.frequency.value = 523
    volume.gain.value = .12
    volume.gain.exponentialRampToValueAtTime(.001, audio.currentTime + .5)
    note.connect(volume).connect(audio.destination)
    note.onended = () => { if (tone === audio) { audio.close(); tone = null } }
    note.start()
    note.stop(audio.currentTime + .5)
    return
  }
  if (sample) sample.onerror = null
  speechSynthesis.cancel()
  sample = utterance('你好，能听到我的声音吗？我们一会儿见。')
  sample.onerror = () => { error.value = '无法播放，请检查设备音量和中文语音设置。' }
  speechSynthesis.speak(sample)
}
async function testMic() {
  cleanup()
  const token = attempt
  busy.value = true
  error.value = ''
  try {
    const mic = await openMic()
    if (attempt !== token) return stopMic(mic)
    stream = mic
    context = new AudioContext()
    const analyser = context.createAnalyser()
    context.createMediaStreamSource(mic).connect(analyser)
    const data = new Uint8Array(analyser.fftSize)
    function measure() {
      analyser.getByteTimeDomainData(data)
      level.value = Math.min(100, Math.max(...data.map(x => Math.abs(x - 128))) * 3)
      frame = requestAnimationFrame(measure)
    }
    measure()
    stream.getAudioTracks()[0].onended = () => {
      if (attempt === token) { cleanup(); error.value = '麦克风已断开，请重新检测。' }
    }
    ready.value = true
    busy.value = false
  } catch {
    if (attempt !== token) return
    cleanup()
    error.value = '无法连接麦克风，请检查设备和浏览器权限后重试。'
  }
}
onBeforeUnmount(cleanup)
</script>

<style scoped>
dialog { margin:auto; width:min(440px, 92vw); max-height:92dvh; border:1px solid var(--border-default); border-radius:22px; padding:clamp(22px,5vw,34px); background:var(--bg-card); color:var(--text-primary); box-shadow:0 24px 90px #100c0933 }
dialog::backdrop { background:#15110e88; backdrop-filter:blur(6px) }
.close { position:absolute; top:17px; right:17px; background:none; border:none; padding:6px; color:inherit }
.eyebrow { font-size:13px; color:var(--accent-primary); font-weight:650; letter-spacing:.12em }
h2 { font-size:clamp(20px,5vw,25px); margin:10px 0 }
p,.privacy,small { color:var(--text-secondary); line-height:1.8; font-size:14px }
p { margin-bottom:14px }
dialog > button:not(.close),.devices button { width:100%; min-height:44px; margin-top:10px; border-radius:12px }
.devices { display:flex; gap:10px }
.devices button { padding:0 4px; gap:6px }
.meter { background:var(--bg-hover); height:6px; margin:18px 0 5px; border-radius:6px; overflow:hidden }
.meter i { display:block; height:100%; background:var(--accent-primary); transition:width 80ms }
[role=alert] { color:var(--accent-primary) }
.privacy { font-size:12px; margin:18px 0 6px; border-top:1px solid var(--border-default); padding-top:14px }
label { display:flex; align-items:center; gap:8px; margin-bottom:8px; font-size:13px; color:var(--text-primary) }
input { width:auto; accent-color:var(--accent-primary) }
</style>
