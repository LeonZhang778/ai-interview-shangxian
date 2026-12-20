<template>
  <main class="studio">
    <img class="backdrop" :src="portrait" alt="" />
    <img class="portrait" :src="portrait" alt="AI 面试官" @error="portrait = defaultInterviewerAvatar" />
    <header>
      <h1>{{ initial.target_position }}</h1>
      <time><i :class="{ online: active }"></i>{{ clock }}</time>
      <small v-if="recording && listening">本机录音中</small>
    </header>
    <section class="subtitles" aria-label="实时字幕">
      <p v-if="notice && active" role="alert">{{ notice }}</p>
      <strong v-if="caption || userCaption">{{ userCaption ? '我' : 'AI 面试官' }}</strong>
      <p ref="subtitle" class="caption" aria-live="polite">{{ userCaption || caption }}</p>
      <div class="status">
        <span role="status">{{ status }}</span>
        <button v-if="speaking && active" @click="interrupt">打断面试官</button>
        <button v-if="phase === 'connecting'" @click="pause()">取消连接</button>
      </div>
    </section>
    <footer>
      <button :class="{ off: muted }" :disabled="!active" @click="toggleMute">
        <svg viewBox="0 0 24 24" aria-hidden="true"><rect x="9" y="2" width="6" height="13" rx="3"/><path d="M5 10v2a7 7 0 0014 0v-2M12 19v3M9 22h6"/><path v-if="muted" d="M2 2l20 20"/></svg>
        {{ muted ? '开启麦克风' : '静音' }}
      </button>
      <button :disabled="!active" @click="pause()"><svg viewBox="0 0 24 24" aria-hidden="true"><path d="M8 5v14M16 5v14" stroke-width="3.5"/></svg>暂停面试</button>
      <button class="hangup" :disabled="!active || pending" @click="askFinish">
        <svg viewBox="0 0 24 24" aria-hidden="true"><path d="M2 14v-2c0-5 20-5 20 0v2a1 1 0 01-1 1h-4a1 1 0 01-1-1v-2a17 17 0 00-8 0v2a1 1 0 01-1 1H3a1 1 0 01-1-1Z"/></svg>结束面试
      </button>
    </footer>
    <VoiceLobby ref="lobby" resume realtime @start="connect" @cancel="leave" />
    <dialog ref="modal" aria-labelledby="live-dialog-title" @cancel.prevent="cancelFinish">
      <template v-if="phase === 'done'">
        <h2 id="live-dialog-title">面试已结束</h2>
        <p>报告正在生成。离开前请保存需要的本机录音。</p>
      </template>
      <template v-else-if="phase === 'paused'">
        <h2 id="live-dialog-title">面试已暂停</h2>
        <p v-if="notice" role="alert">{{ notice }}</p>
        <p>麦克风已关闭。已保存的回答会保留，未完成转写的部分需要重新说。</p>
      </template>
      <template v-else>
        <h2 id="live-dialog-title">确定结束这场面试吗？</h2>
        <p>{{ canFinish ? '已保存的回答将用于生成报告，未开始的题目不计入。' : '还没有回答问题，可先返回工作台，稍后继续。' }}</p>
        <button v-if="canFinish" class="btn-primary" :disabled="pending" @click="command('finish')">确认结束并生成报告</button>
        <button class="btn-secondary" @click="cancelFinish">继续面试</button>
      </template>
      <a v-for="(clip, n) of clips" :key="clip.url" :href="clip.url" :download="`面试录音-${id}-${n+1}.${clip.ext}`">下载我的录音 · 第 {{ n+1 }} 段</a>
      <button v-if="phase === 'done'" class="btn-primary" :disabled="savingClip" @click="emit('report')">查看面试报告</button>
      <template v-else>
        <button v-if="phase === 'paused'" class="btn-primary" :disabled="savingClip" @click="connect()">重新接通</button>
        <button class="btn-ghost" @click="leave">返回工作台</button>
      </template>
    </dialog>
  </main>
</template>

<script setup>
import { computed, onMounted, ref, watch } from 'vue'
import { useRouter } from 'vue-router'
import VoiceLobby from './VoiceLobby.vue'
import { useRealtimeInterview } from '../composables/useRealtimeInterview'
import { defaultInterviewerAvatar, getInterviewerAvatar } from '../utils/interviewerAvatar'

const props = defineProps({ id: String, initial: Object, entry: Object })
const emit = defineEmits(['report'])
const router = useRouter()
const lobby = ref(null), modal = ref(null), subtitle = ref(null)
const portrait = ref(getInterviewerAvatar(props.id))
const { phase, index, active, speaking, listening, allowInterrupt, muted, recording, clips, savingClip,
  seconds, draft, userCaption, caption, pending, notice, connect, interrupt, toggleMute, pause, command } =
  useRealtimeInterview(props.id, props.initial.voice, () => emit('report'))
const clock = computed(() => [Math.floor(seconds.value / 60), seconds.value % 60].map(n => String(n).padStart(2, '0')).join(':'))
const canFinish = computed(() => !!(index.value || draft.value))
const status = computed(() => {
  if (!active.value) return { waiting: '等待接通', connecting: '正在接通…', switching: '正在保存…', paused: '已暂停', done: '已结束' }[phase.value]
  if (muted.value) return '麦克风已静音'
  if (speaking.value) return allowInterrupt.value ? '面试官说话中 · 可直接开口打断' : '面试官说话中 · 收音已关闭'
  return listening.value ? '正在听' : '正在准备收音…'
})
let restoreMic = false
function askFinish() {
  restoreMic = !muted.value
  if (restoreMic) toggleMute()
  modal.value.showModal()
}
function cancelFinish() {
  if (!active.value) return
  modal.value.close()
  if (restoreMic && muted.value) toggleMute()
}
function leave() {
  if (recording.value && !window.confirm('未下载的本机录音将丢失，仍要离开吗？')) return
  router.replace('/dashboard')
}
watch(phase, value => {
  if (value === 'paused' || value === 'done') modal.value.showModal()
  else modal.value.close()
})
watch([caption, userCaption], () => { subtitle.value.scrollTop = subtitle.value.scrollHeight }, { flush: 'post' })
onMounted(() => props.entry ? connect(props.entry) : lobby.value.open())
</script>

<style scoped>
.studio { position:fixed; inset:0; isolation:isolate; display:flex; flex-direction:column; overflow:hidden; background:#171b22; color:white; padding:max(24px,env(safe-area-inset-top)) 4vw max(32px,env(safe-area-inset-bottom)) }
.studio img,.studio::after { position:absolute; inset:0; width:100%; height:100%; pointer-events:none; z-index:-1 }
.backdrop { object-fit:cover; filter:blur(40px) brightness(.8); transform:scale(1.15) }
.portrait { object-fit:contain; mask-image:linear-gradient(to right,transparent calc(50% - 50dvh),#000 calc(50% - 34dvh),#000 calc(50% + 34dvh),transparent calc(50% + 50dvh)) }
.studio::after { content:''; background:linear-gradient(#0b101968,transparent 20%,transparent 42%,#080e1859 57%,#080e18c9 80%,#080e18eb) }
header,time,footer,.status,footer button { display:flex; align-items:center; gap:12px }
header { text-shadow:0 1px 5px #0007 }
h1 { font-size:18px; font-weight:600; white-space:nowrap; overflow:hidden; text-overflow:ellipsis; margin:0 }
time { margin-left:auto; border-radius:22px; background:#11182366; padding:6px 13px; font-size:14px; font-variant-numeric:tabular-nums; gap:8px }
time i { width:7px; height:7px; border-radius:50%; background:#ccc }
.online { background:#79ebbb }
small { flex:none }
.subtitles { margin:auto auto 0; width:min(740px,100%); text-align:center; text-shadow:0 2px 6px #0009 }
strong { font-size:14px; color:#b6f6e4; font-weight:600 }
.caption { margin:8px 0; font-size:clamp(18px,2vw,25px); font-weight:500; line-height:1.55; max-height:4.65em; overflow-y:auto; scrollbar-width:none; overflow-wrap:anywhere; text-wrap:balance; white-space:pre-line }
.status { justify-content:center; font-size:13px; min-height:40px; color:#f0f3f9 }
.status button,footer button { color:white; border:1px solid #ffffff42; background:#ffffff1a; border-radius:32px; cursor:pointer }
.status button { padding:7px 12px; flex:none; font-size:13px }
footer { justify-content:center; margin-top:clamp(14px,4vh,42px); gap:clamp(8px,2vw,22px) }
footer button { min-height:52px; padding:0 22px; gap:8px; font-size:15px; justify-content:center }
footer svg { width:21px; height:21px; stroke:currentColor; fill:none; stroke-width:1.8; stroke-linecap:round; stroke-linejoin:round }
footer .off { background:white; color:#182032 }
footer .hangup { background:#d83b46; border-color:transparent }
button:disabled { opacity:.55; cursor:default }
footer button:hover:enabled,.status button:hover { filter:brightness(1.2); box-shadow:0 0 0 2px #fff6 }
dialog { margin:auto; padding:28px; background:var(--bg-card); color:var(--text-primary); border:1px solid var(--border-default); border-radius:24px; width:min(390px,92vw) }
dialog::backdrop { background:#1c130e80; backdrop-filter:blur(6px) }
dialog h2 { margin:0 0 12px }
dialog p,dialog a { display:block; font-size:14px; line-height:1.8; margin:10px 0; color:var(--text-secondary) }
dialog a { color:var(--accent-primary) }
dialog button { width:100%; margin-top:10px; min-height:44px }
@media (max-aspect-ratio:1/1) {
  .portrait { object-fit:cover; mask-image:none }
}
@media (max-width:580px) {
  footer button { flex-direction:column; width:88px; min-height:68px; border-radius:24px; padding:8px 0; font-size:13px; gap:4px }
  .status { gap:6px; font-size:12px }
}
@media (max-height:490px) {
  .studio { padding-block:10px }
  .caption { font-size:16px; max-height:3.1em; margin:0 }
  footer { margin-top:4px }
}
</style>
