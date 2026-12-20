<template>
  <section class="comparison" aria-label="回答对比">
    <header class="review-row">
      <h3>回答对比</h3>
      <select v-if="options.length" v-model="choice" aria-label="选择对比回答">
        <option v-for="(row, i) in options" :key="row.attempt_id" :value="row.attempt_id">
          {{ i === 0 ? '上次评分' : `往前第 ${i + 1} 次评分` }} · {{ formatDateTime(row.created_at) }} · {{ row.evaluation.score }} 分
        </option>
        <option value="original">原面试回答</option>
      </select>
      <small v-else>与原面试回答对照</small>
    </header>
    <template v-if="diff">
      <p class="change" aria-live="polite">总分 {{ prior.evaluation.score }} → {{ current.evaluation.score }}
        <strong :class="tone(diff.delta)">{{ diff.label }}</strong>
      </p>
      <div class="dimensions" aria-label="选择维度查看评分依据">
        <button v-for="row in diff.rows" :key="row.name" type="button" :aria-pressed="focus.name === row.name" @click="inspect(row.name)">
          <b>{{ row.name }}</b><span>{{ row.before.score }} → {{ row.after.score }}</span>
          <strong :class="tone(row.delta)">{{ row.label }}</strong>
        </button>
      </div>
      <p class="feedback"><b>当时的建议</b>{{ prior.evaluation.improvement }}</p>
      <details :key="prior.attempt_id" ref="evidence" class="evidence">
        <summary>查看{{ focus.name }}的两次评分依据</summary>
        <div class="pair">
          <div v-for="(item, index) in [focus.before, focus.after]" :key="index">
            <b>{{ index ? '本次' : '对比回答' }} · {{ item.score }} 分</b>
            <div class="quote">「{{ item.quote }}」</div><p>{{ item.reason }}</p>
          </div>
        </div>
      </details>
    </template>
    <template v-else>
      <p class="feedback"><b>原面试反馈</b>{{ source.feedback || '原报告未提供文字反馈。' }}</p>
      <small>面试和练习的评分标准不同，仅对照原文。两次同标准的练习评分可计算分差。</small>
    </template>
    <details class="answers">
      <summary>对照两份回答原文</summary>
      <div class="pair">
        <div><b>{{ prior ? '对比回答' : '原面试回答' }}</b><p>{{ prior ? prior.answer : source.answer }}</p></div>
        <div><b>本次回答</b><p>{{ current.answer }}</p></div>
      </div>
    </details>
    <p v-if="moreError" role="alert">读取更早记录失败，请重试。</p>
    <button v-if="hasMore" type="button" class="review-link" :disabled="fetching" @click="$emit('more')">
      {{ fetching ? '加载中…' : '加载更早记录参与对比' }}
    </button>
  </section>
</template>
<script setup>
import { computed, ref, watch } from 'vue'
import { formatDateTime } from '../utils/format'
import { earlierAttempts, compareGrades } from '../utils/practiceComparison'

const props = defineProps({
  source: { type: Object, required: true }, current: { type: Object, required: true },
  history: { type: Array, required: true }, hasMore: Boolean, fetching: Boolean, moreError: Boolean,
})
defineEmits(['more'])
const options = computed(() => earlierAttempts(props.current, props.history))
const picked = ref(null), dimension = ref(null)
const choice = computed({
  get: () => picked.value ?? options.value[0]?.attempt_id ?? 'original',
  set: value => { picked.value = value },
})
const prior = computed(() => options.value.find(row => row.attempt_id === choice.value))
const diff = computed(() => prior.value && compareGrades(prior.value.evaluation, props.current.evaluation))
watch(choice, () => { dimension.value = null })
const focus = computed(() => diff.value.rows.find(row => row.name === dimension.value) || diff.value.focus)
const evidence = ref(null)
function inspect(name) {
  dimension.value = name
  evidence.value.open = true
}
const tone = delta => delta > 0 ? 'gain' : delta < 0 ? 'loss' : ''
</script>
<style scoped>
.comparison { margin-top: 18px; padding-top: 16px; border-top: 1px solid var(--border-default); font-variant-numeric: tabular-nums; }
.comparison header { flex-wrap: wrap; gap: 8px; }
h3 { margin: 0; font-size: 16px; }
select { max-width: 100%; min-width: 0; padding: 8px; font: inherit; font-size: 13px; color: inherit; border: 1px solid var(--border-default); border-radius: 8px; background: var(--bg-card); cursor: pointer; }
.comparison .change { margin: 12px 0 8px; color: var(--text-primary); font-size: 16px; }
.change strong { margin-left: 8px; }
.gain { color: var(--state-success); }
.loss { color: var(--state-error); }
.dimensions { display: grid; grid-template-columns: repeat(3, minmax(0, 1fr)); gap: 6px; }
.dimensions button { display: grid; justify-items: center; gap: 2px; padding: 9px 3px; color: inherit; font: inherit; border-radius: 9px; background: var(--bg-surface); border: 1px solid var(--border-default); }
.dimensions button:hover { border-color: var(--border-hover); }
.dimensions button[aria-pressed=true] { background: var(--accent-soft); border-color: var(--accent-light); }
.dimensions strong { font-size: 13px; font-weight: 550; }
.comparison .feedback { margin: 12px 0 6px; }
.feedback b { margin-right: 8px; color: var(--text-primary); }
summary { padding: 7px 0; cursor: pointer; color: var(--accent-light); font-weight: 550; }
.pair { display: grid; grid-template-columns: repeat(2, minmax(0, 1fr)); gap: 16px; padding: 14px; margin-bottom: 8px; background: var(--bg-surface); border-radius: 10px; }
.pair p, .quote { white-space: pre-wrap; margin-top: 5px; }
.comparison .review-link { min-height: 36px; }
@media (max-width: 600px) {
  .pair { grid-template-columns: minmax(0, 1fr); }
  .dimensions button { font-size: 13px; }
  .comparison select { width: 100%; }
}
</style>
