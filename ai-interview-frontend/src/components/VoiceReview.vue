<template>
  <section class="voice-review" aria-label="语音复盘">
    <div v-for="(probe, index) in probes" :key="index" class="probe">
      <p><strong>面试官追问</strong> {{ probe.question }}</p>
      <template v-if="probe.quotes?.length">
        <p class="note">评分引用了以下补答：</p>
        <blockquote v-for="quote in probe.quotes" :key="quote">{{ quote }}</blockquote>
      </template>
      <p v-else class="note">{{ probe.answered ? '已收到补答，评分依据中没有单独引用补答原文。' : '追问后未记录到补答。' }}</p>
      <p v-if="index === probes.length - 1 && probe.actions?.length"><strong>本题练习建议</strong> {{ probe.actions.join('；') }}</p>
    </div>
    <details>
      <summary>查看语音对话</summary>
      <p class="note">按转写和提问顺序展示。仅你的回答和补答参与评分。</p>
      <ol>
        <li v-for="(turn, i) in review.turns" :key="i" :class="turn.kind">
          <span>{{ turn.kind === 'answer' && probeIndex >= 0 && i > probeIndex ? '我的补答' : labels[turn.kind] }}</span>
          <p>{{ turn.text }}</p>
        </li>
      </ol>
      <p v-if="!review.turns.some(turn => turn.kind === 'answer')" class="note">本题已跳过</p>
    </details>
  </section>
</template>

<script setup>
import { computed } from 'vue'

const props = defineProps({ review: { type: Object, required: true } })
const labels = { answer: '我的回答', interaction: '我的互动', probe: '追问', hint: '提示', comfort: '鼓励', check: '声音确认', ack: '面试官回应', redirect: '回到题目' }
const probes = computed(() => props.review.probes ?? (props.review.probe ? [props.review.probe] : []))
const probeIndex = computed(() => props.review.turns.findIndex(turn => turn.kind === 'probe'))
</script>

<style scoped>
.voice-review { margin: 10px 0; font-size: 14px; color: var(--text-secondary); line-height: 1.7; overflow-wrap: anywhere; }
.probe { padding: 10px 14px; border-left: 3px solid var(--accent-primary); background: var(--bg-secondary); border-radius: 0 8px 8px 0; }
p, blockquote { margin: 0; white-space: pre-wrap; }
p + p, blockquote + p { margin-top: 6px; }
strong { color: var(--text-primary); margin-right: 6px; font-weight: 600; }
.note { font-size: 13px; color: var(--text-muted); }
blockquote { color: var(--text-primary); padding: 2px 0 2px 12px; }
summary { cursor: pointer; width: fit-content; color: var(--accent-light); padding: 6px 0; }
ol { list-style: none; margin: 8px 0 0; padding: 0; }
li { display: grid; grid-template-columns: 5em minmax(0, 1fr); gap: 8px; padding: 6px 0; }
li + li { border-top: 1px solid var(--border-default); }
li span { font-size: 13px; color: var(--text-muted); }
.answer span, .interaction span { color: var(--accent-light); }
</style>
