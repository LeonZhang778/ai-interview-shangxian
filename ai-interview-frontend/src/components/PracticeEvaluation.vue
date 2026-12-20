<template>
  <section class="evaluation" aria-label="AI 练习评价">
    <header class="review-row">
      <h2>AI 练习评价</h2>
      <div v-if="result" class="grade"><strong>{{ result.score }}</strong> / {{ result.max_score }}</div>
    </header>
    <template v-if="result">
      <small>三个维度等权平均 · 练习量表 v1</small>
      <slot />
      <div class="tip"><b>下次可以这样答</b><p>{{ result.improvement }}</p></div>
      <article v-for="item in result.dimensions" :key="item.name">
        <h3>{{ item.name }} <span>{{ item.score }} / 10</span></h3>
        <blockquote>{{ item.quote }}</blockquote>
        <p>{{ item.reason }}</p>
      </article>
    </template>
    <div v-else class="progress" role="status">
      <template v-if="problem">
        <p>{{ problem }}</p>
        <button v-if="!unavailable" class="review-link" :disabled="busy" @click="sync(false)">刷新状态</button>
      </template>
      <p v-else-if="busy || inFlight"><span class="pulse"></span>{{ attempt.status === 'running' ? '正在分析回答，核对评分依据…' : '正在等待 AI 评价…' }} 可以离开，稍后从练习记录查看。</p>
      <template v-else-if="attempt.status === 'failed'">
        <p>{{ errors[attempt.error_code] || errors.provider }} 回答已保存。</p>
        <div v-if="attempt.retries_left" class="review-row">
          <button class="review-link" :disabled="wait > 0" @click="sync(true)">{{ wait ? `${wait} 秒后可重试` : '重试评价' }}</button>
          <small>还可重试 {{ attempt.retries_left }} 次</small>
        </div>
        <small v-else>本次回答的评价次数已用完。你可以保留记录，或再练一次。</small>
      </template>
      <template v-else>
        <p>AI 将根据题目和本次回答给出评分与建议。</p>
        <button class="review-link" @click="sync(true)">开始评价</button>
      </template>
    </div>
  </section>
</template>
<script setup>
import { computed, onBeforeUnmount, onMounted, ref } from 'vue'
import { evaluateAttempt, getAttempt } from '../api/learningNote'

const props = defineProps({ attempt: { type: Object, required: true }, autoStart: Boolean })
const emit = defineEmits(['started', 'update'])
const errors = {
  timeout: '等待评价超时。', dispatch: '评价任务未能发送。',
  invalid_output: '未能核实 AI 的评分或引文。', provider: 'AI 服务暂时不可用。',
}
const result = computed(() => props.attempt.evaluation)
const inFlight = computed(() => ['pending', 'running'].includes(props.attempt.status))
const wait = ref(0), busy = ref(false), problem = ref(''), unavailable = ref(false)
let timer, closed = false

function schedule(record) {
  clearTimeout(timer)
  if (['pending', 'running'].includes(record.status)) {
    timer = setTimeout(() => sync(false), 2000)
  } else if (record.status === 'failed' && record.retries_left) {
    const until = Date.now() + record.retry_after * 1000
    function tick() {
      wait.value = Math.max(0, Math.ceil((until - Date.now()) / 1000))
      if (wait.value) timer = setTimeout(tick, 1000)
    }
    tick()
  }
}

async function sync(start) {
  if (busy.value || closed) return
  clearTimeout(timer)
  busy.value = true
  problem.value = ''
  const { source_message_id: source, attempt_id: id, generation = 0 } = props.attempt
  try {
    const record = start ? await evaluateAttempt(source, id, generation) : await getAttempt(source, id)
    if (closed) return
    emit('update', record)
    schedule(record)
  } catch (err) {
    unavailable.value = err.code === 1004
    problem.value = unavailable.value ? '原题已失效，请返回我的错题。' : '回答已保存，暂时无法确认评价进度。'
  } finally {
    busy.value = false
  }
}

onMounted(() => {
  if (props.autoStart) {
    emit('started')
    sync(true)
  } else if (!result.value && props.attempt.status !== 'accepted') sync(false)
})
onBeforeUnmount(() => { closed = true; clearTimeout(timer) })
</script>
<style scoped>
.evaluation { padding: 20px 0; border-bottom: 1px solid var(--border-default); }
.evaluation .grade { color: var(--text-secondary); font-size: 14px; }
.grade strong { color: var(--accent-light); font-size: 30px; line-height: 1.2; font-weight: 650; }
.evaluation .tip { margin: 16px 0 6px; padding: 14px 16px; background: var(--accent-tint); border-radius: 12px; }
.tip b { color: var(--accent-light); }
.evaluation .tip p { color: var(--text-primary); margin-top: 5px; }
.evaluation article { padding-top: 18px; }
.evaluation h3 { display: flex; gap: 12px; margin: 0; font-size: 15px; font-weight: 600; }
.evaluation h3 span { font-weight: 500; color: var(--accent-light); font-variant-numeric: tabular-nums; }
blockquote { margin: 7px 0; border-left: 3px solid var(--accent-primary); padding-left: 12px; white-space: pre-wrap; }
.evaluation p { line-height: 1.75; }
.progress { display: grid; gap: 10px; margin-top: 10px; }
.progress button { min-height: 36px; justify-self: start; }
.pulse { display: inline-block; width: 8px; height: 8px; border-radius: 50%; background: var(--accent-primary); margin-right: 8px; }
</style>
