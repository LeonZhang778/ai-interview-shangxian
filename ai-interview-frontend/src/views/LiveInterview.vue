<template>
  <RealtimeInterview v-if="liveData" :id="id" :initial="liveData" :entry="liveEntry" @report="report" />
  <main v-else class="room">
    <img class="ambient" :src="portrait" alt="" />
    <img class="interviewer" :src="portrait" alt="AI 面试官" @error="portrait = defaultInterviewerAvatar" />
    <div class="shade"></div>
    <header>
      <span class="position">{{ position || '沉浸式面试' }}</span>
      <span class="clock"><i :class="{ online: active }"></i>{{ clock }}<span v-if="recording && !audioReady && capturing">本机录音中</span></span>
    </header>
    <section v-if="state && phase !== 'done'" class="conversation">
      <div class="speaker">
        <span class="wave" :class="{ animated: phase === 'speaking' }" aria-hidden="true">
          <i v-for="(height, i) in [6,13,20,10,17,8,4]" :key="i" :style="{height:height+'px', animationDelay:`-${i*.21}s`}"></i>
        </span>
        AI 面试官 {{ state.follow_up ? ' · 追问' : '' }}
      </div>
      <h1 id="question" ref="question" :class="{ expanded }">{{ caption }}</h1>
      <button v-if="overflowing || expanded" class="expand" aria-controls="question" :aria-expanded="expanded" @click="expanded = !expanded">
        {{ expanded ? '收起' : phase === 'speaking' ? '展开已读内容' : '展开全文' }}
      </button>
      <p ref="transcript" class="transcript" :class="{ empty: !answer }">{{ answer || hint }}</p>
      <div class="controls" v-if="active || phase === 'saving'">
        <button aria-label="重复问题" title="重复问题" :disabled="!active" @click="repeat"><BaseIcon name="refresh" :size="21" /></button>
        <button class="mic" :class="{ off: muted }" :aria-label="muted ? '开启麦克风' : '静音'" :title="muted ? '开启麦克风' : '静音'" :disabled="!active" @click="mute">
          <svg viewBox="0 0 24 24" aria-hidden="true"><rect x="9" y="2" width="6" height="13" rx="3"/><path d="M5 10v2a7 7 0 0014 0v-2M12 19v3M9 22h6"/><path v-if="muted" d="M2 2l20 20"/></svg>
        </button>
        <button aria-label="暂停面试" title="暂停面试" :disabled="!active" @click="pause()"><svg viewBox="0 0 24 24" aria-hidden="true"><path d="M8 5v14M16 5v14" stroke-width="3.5"/></svg></button>
        <button class="hangup" :disabled="!active" @click="askFinish">结束面试</button>
      </div>
      <small role="status">{{ status }}</small>
    </section>
    <div v-if="phase === 'paused' || phase === 'done' || error" class="overlay">
      <section class="card" role="dialog" aria-modal="true" aria-labelledby="room-title">
        <h2 id="room-title">{{ title }}</h2>
        <p v-if="error" role="alert">{{ error }}</p>
        <template v-if="phase === 'done'">
          <p>正在整理面试报告。{{ audioUrl ? '离开前别忘了保存你的本机录音。' : audioReady ? '没有录到有效音频。' : '正在保存本机录音…' }}</p>
          <a v-if="audioUrl" :href="audioUrl" :download="`面试录音-${id}.${audioExt}`">下载我的录音</a>
          <button :disabled="!audioReady" @click="report">查看面试报告</button>
        </template>
        <template v-else-if="retry"><button @click="send()">重试保存</button></template>
        <template v-else-if="confirming">
          <p>{{ canFinish ? '已说出的回答会一并保存，未开始的题目不会计入报告。' : '还没有回答问题，可以先返回工作台，稍后继续。' }}</p>
          <button v-if="canFinish" @click="send('finish', answer)">确认结束并生成报告</button>
          <button class="quiet" @click="resume">继续面试</button>
        </template>
        <template v-else-if="phase === 'paused'">
          <p>麦克风已关闭。{{ answer ? '这一轮的内容还在，继续后可以接着说。' : '准备好后会再次为你读题。' }}</p>
          <button @click="resume">继续面试</button>
          <button class="quiet" @click="askFinish">结束面试</button>
        </template>
        <button v-else-if="state" @click="error = ''; lobby.open()">重新检测</button>
        <button v-else @click="load">重新连接</button>
        <button v-if="phase !== 'done'" class="quiet" @click="leave">返回工作台</button>
      </section>
    </div>
    <VoiceLobby ref="lobby" resume @start="connect" @cancel="leave" />
  </main>
</template>

<script setup>
import { computed, onBeforeUnmount, onMounted, ref, watch } from 'vue'
import { useRoute, useRouter } from 'vue-router'
import BaseIcon from '../components/BaseIcon.vue'
import RealtimeInterview from '../components/RealtimeInterview.vue'
import VoiceLobby from '../components/VoiceLobby.vue'
import { useVoiceInterview } from '../composables/useVoiceInterview'
import { getMessages } from '../api/interview'
import { getInterviewerAvatar, defaultInterviewerAvatar } from '../utils/interviewerAvatar'
import { consumeVoiceEntry } from '../utils/voiceDevices'

const router = useRouter(), id = useRoute().params.id
const portrait = ref(getInterviewerAvatar(id)), position = ref(''), lobby = ref(null), transcript = ref(null)
const report = () => router.replace(`/interview/${id}/report`)
const { state, phase, active, capturing, allowInterrupt, spoken, muted, error, recording, audioUrl, audioReady, audioExt, answer, seconds, supplement,
  canFinish, confirming, retry, connect, mute, pause, resume, askFinish, send, repeat } = useVoiceInterview(id, report)
const clock = computed(() => [Math.floor(seconds.value / 60), seconds.value % 60].map(n => String(n).padStart(2,'0')).join(':'))
const question = ref(null), expanded = ref(false), overflowing = ref(false)
const caption = computed(() => {
  if (phase.value === 'speaking') return spoken.value
  if (['waiting', 'connecting'].includes(phase.value)) return ''
  return state.value?.prompt || ''
})
function followCaption() {
  const el = question.value
  if (!el) return
  if (expanded.value) return
  overflowing.value = el.scrollHeight > el.clientHeight + 1
  el.scrollTop = el.scrollHeight
}
watch(phase, value => { if (value === 'speaking') expanded.value = false })
watch([caption, expanded], ([, isOpen], [, wasOpen]) => {
  if (isOpen && !wasOpen && question.value) question.value.scrollTop = 0
  followCaption()
}, { flush: 'post' })
onMounted(() => window.addEventListener('resize', followCaption))
onBeforeUnmount(() => window.removeEventListener('resize', followCaption))
const hint = computed(() => supplement.value ? '正在补充回答' : '可以说「再说一遍」「让我想想」「跳过这题」')
const status = computed(() => {
  if (muted.value) return '已静音 · 点击麦克风后继续'
  return { speaking: allowInterrupt.value ? '面试官正在说话 · 可直接开口打断' : '面试官正在说话 · 请等「正在听」再回答', listening: '正在听 · 停顿后自动提交',
    saving: '面试官正在思考…', waiting: '等待接通', connecting: '正在接通…', paused: '已暂停' }[phase.value]
})
const title = computed(() => {
  if (phase.value === 'done') return '面试结束，辛苦了'
  if (confirming.value) return '确定结束这场面试吗？'
  if (phase.value === 'paused') return '面试已暂停'
  return '暂时无法接通'
})
watch(answer, () => {
  if (transcript.value) transcript.value.scrollTop = transcript.value.scrollHeight
}, { flush: 'post' })
function leave() {
  if ((answer.value || recording.value || retry.value) && !window.confirm('未确认保存的回答和本机录音将丢失，仍要离开吗？')) return
  router.replace('/dashboard')
}
const liveData = ref(null), liveEntry = ref(null)
let disposed = false
async function load() {
  error.value = ''
  const entry = consumeVoiceEntry(id)
  try {
    const data = await getMessages(id)
    if (disposed) return
    if (data.status === 'completed') return report()
    if (data.mode !== 'voice') return router.replace(`/interview/${id}`)
    if (data.realtime) {
      liveEntry.value = entry
      liveData.value = data
      return
    }
    position.value = data.target_position
    state.value = data.voice
    if (entry) await connect(entry)
    else lobby.value.open()
  } catch (e) { error.value = e.message }
}
onMounted(load)
onBeforeUnmount(() => { disposed = true })
</script>

<style scoped>
.room { position:fixed; inset:0; isolation:isolate; background:#201f1d; color:white; overflow:hidden; display:flex; flex-direction:column; justify-content:space-between }
.ambient,.interviewer,.shade { position:absolute; inset:0; width:100%; height:100%; z-index:-1; object-fit:cover; pointer-events:none }
.ambient { filter:blur(32px) brightness(.72); transform:scale(1.12) }
.interviewer { margin:auto; max-width:115dvh; object-position:center 18%; mask-image:linear-gradient(90deg,transparent,#000 17% 83%,transparent) }
.shade { background:linear-gradient(180deg,#14100d80,transparent 20% 34%,#12100f70 55%,#100e0de8 87%,#100e0df7) }
header,.clock,.speaker,.wave,.controls,.room button { display:flex; align-items:center }
header { justify-content:space-between; gap:16px; padding:clamp(18px,3vw,40px); font-size:15px; text-shadow:0 1px 6px #0006 }
.position { white-space:nowrap; overflow:hidden; text-overflow:ellipsis }
.clock { gap:9px; white-space:nowrap; padding:8px 15px; border:1px solid #fff3; border-radius:40px; background:#15141359; font-size:13px; font-variant-numeric:tabular-nums }
.clock i { width:7px; height:7px; border-radius:50%; background:#ddd }
.clock .online { background:#84e4a4 }
.conversation { width:min(860px,88%); margin:0 auto; padding-bottom:max(4dvh,env(safe-area-inset-bottom)); text-align:center; overflow:auto; text-shadow:0 2px 12px #14110d66 }
.speaker,.wave,.controls,.room button { justify-content:center }
.speaker { gap:11px; font-weight:600; font-size:15px; letter-spacing:.035em }
.wave { gap:3px; height:24px }
.wave i { width:3px; border-radius:5px; background:#ff9967 }
.animated i { animation:wave .68s ease-in-out infinite alternate }
@keyframes wave { to { transform:scaleY(.32) } }
h1 { max-width:740px; font-size:clamp(16px,1.45vw,20px); line-height:1.6; font-weight:500; margin:10px auto; min-height:1.6em; max-height:4.8em; overflow:hidden; overflow-wrap:anywhere; text-shadow:0 1px 6px #100e0dc9 }
h1.expanded { max-height:32dvh; overflow:auto; text-align:left; background:#100e0da6; border-radius:10px; padding:10px 14px }
.room .expand { margin:0 auto 6px; padding:4px 12px; border:1px solid #ffffff38; border-radius:20px; background:#100e0d59; color:#fff; font-size:12px }
.transcript { margin:0 auto; max-width:680px; color:#ffdecb; font-size:15px; line-height:1.65; min-height:30px; max-height:11dvh; overflow:auto; overflow-wrap:anywhere }
.empty,small { color:#f5f3f0c9; font-size:13px }
.controls { gap:14px; margin:clamp(16px,3.5dvh,42px) 0 14px }
.controls button { border:1px solid #ffffff38; width:50px; height:50px; border-radius:30px; color:white; background:#ffffff1c; transition:background .2s }
.controls button:hover { background:#ffffff40 }
.controls svg { width:23px; fill:none; stroke:currentColor; stroke-width:1.8; stroke-linecap:round }
.controls .mic { background:#fff; color:#211a17; width:62px; height:62px }
.controls .mic:hover,.controls .mic.off { background:#ffd4bf }
.controls .hangup { background:#b73c34; width:auto; padding:0 22px; font-size:14px; border:0 }
.controls .hangup:hover { background:#c74c42 }
.overlay { position:absolute; inset:0; background:#0f0d0c80; backdrop-filter:blur(12px); display:grid; place-items:center; padding:20px }
.card { max-width:380px; max-height:90dvh; overflow:auto; background:#201f1df5; border:1px solid #fff2; border-radius:24px; padding:30px; text-align:center }
.card h2 { font-size:22px }
.card p { color:#dfdcd9; margin:14px 0; line-height:1.7; font-size:14px }
.card button,.card a { width:100%; padding:12px; border-radius:30px; background:#fff; color:#201f1d; border:0; margin-top:10px; font-size:15px }
.card a { display:block }
.card .quiet,.card a { background:transparent; color:#ffbd9e }
@media (max-aspect-ratio:1/1) { .interviewer { mask-image:none; height:84%; margin:0; } .shade { background:linear-gradient(#100e0d77,transparent 22% 32%,#100e0db0 59%,#100e0d 84%) } }
@media (max-width:500px) { .controls { gap:10px } .controls .hangup { padding:0 15px } .controls button { width:44px; height:44px } .controls .mic { width:54px; height:54px } .empty { font-size:12px } }
@media (prefers-reduced-motion:reduce) { .animated i { animation:none } }
</style>
