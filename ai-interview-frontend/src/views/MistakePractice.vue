<template>
  <main class="review-page practice">
    <nav><router-link class="review-link" :to="{ path: '/mistakes', query: route.query }"><BaseIcon name="chevron-left" :size="16" />我的错题</router-link> / 重新作答</nav>
    <p v-if="loading" role="status">正在读取题目和练习记录…</p>
    <section v-else-if="loadError" class="review-panel" role="alert">
      <p>{{ loadError }}</p><button class="review-link" @click="load">重新加载</button>
    </section>
    <template v-else-if="source">
      <header>
        <small>{{ source.position }} · 第 {{ source.question_index + 1 }} 题 · {{ formatDate(source.date) }}</small>
        <h1>{{ source.title }}</h1>
      </header>
      <div class="workspace">
        <section class="review-panel writing">
          <template v-if="selected">
            <header class="review-row">
              <h2 ref="heading" tabindex="-1">我的练习回答</h2>
              <span class="saved" role="status"><BaseIcon name="check-circle" :size="16" />已保存</span>
            </header>
            <small>{{ formatDateTime(selected.created_at) }} · 仅自己可见</small>
            <div class="response">{{ selected.answer }}</div>
            <PracticeEvaluation :key="selected.attempt_id" :attempt="selected" :auto-start="autoStart"
              @started="autoStart = false" @update="updateRecord">
              <PracticeComparison :source="source" :current="selected" :history="history" :has-more="hasMore"
                :fetching="fetching" :more-error="moreError" @more="more" />
            </PracticeEvaluation>
            <footer class="review-row">
              <small>本次练习不计入原面试成绩。</small>
              <button class="btn-primary" @click="again">再练一次</button>
            </footer>
          </template>
          <form v-else @submit.prevent="submit(true)">
            <header class="review-row"><h2><label for="new-answer">你的新回答</label></h2><small>{{ draft.length }} / 5000</small></header>
            <p v-if="reminder" class="reminder"><b>这次试着补上</b>{{ reminder }}</p>
            <textarea id="new-answer" ref="editor" v-model="draft" maxlength="5000" :readonly="saving" placeholder="试着像在面试中一样，先说思路，再用具体例子解释。" @input="edited"></textarea>
            <p v-if="failure" role="alert">{{ failure }}</p>
            <footer class="review-row">
              <small>提交后，AI 将根据题目和新回答打分，不影响原成绩。</small>
              <div class="actions">
                <button type="button" class="review-link" :disabled="!draft.trim() || saving || stale" @click="submit(false)">{{ failure && !submitForEvaluation && !stale ? '重试保存' : '仅保存' }}</button>
                <button class="btn-primary" type="submit" :disabled="!draft.trim() || saving || stale">{{ stale ? '请重新打开错题' : saving ? '保存中…' : failure && submitForEvaluation ? '重试提交' : '提交练习' }}</button>
              </div>
            </footer>
          </form>
        </section>
        <aside v-if="!stale">
          <details class="review-panel reference">
            <summary class="review-row"><b>原答与反馈</b><span>原分 {{ source.score }} / 10 <BaseIcon name="chevron-down" :size="16" /></span></summary>
            <small>我的原答</small><p>{{ source.answer }}</p>
            <small>评分反馈</small><p>{{ source.feedback || '原报告未提供文字反馈。' }}</p>
            <router-link class="review-link" :to="`/interview/${source.interview_id}/report`">查看原面试报告 →</router-link>
          </details>
          <section class="review-panel history">
            <h2><BaseIcon name="history" :size="18" />练习记录</h2>
            <p v-if="!history.length">保存后，你可以在这里回看每次回答。</p>
            <button v-for="item in history" :key="item.attempt_id" class="record" :aria-current="selected?.attempt_id === item.attempt_id" :disabled="saving" @click="open(item)">
              <small>{{ formatDateTime(item.created_at) }}<span v-if="item === history[0]">最近一次</span></small>
              <span>{{ item.answer }}</span>
              <small class="record-result">{{ item.evaluation ? `练习得分 ${item.evaluation.score} / 10` : labels[item.status] }}</small>
            </button>
            <p v-if="moreError" role="alert">暂时无法读取更早记录。</p>
            <button v-if="hasMore" class="review-link" :disabled="fetching || saving" @click="more">{{ fetching ? '加载中…' : '加载更早记录' }}</button>
          </section>
        </aside>
      </div>
    </template>
  </main>
</template>
<script setup>
import { nextTick, onBeforeUnmount, onMounted, ref, watch } from 'vue'
import { onBeforeRouteLeave, onBeforeRouteUpdate, useRoute } from 'vue-router'
import { getAttempts, saveAttempt } from '../api/learningNote'
import { formatDate, formatDateTime } from '../utils/format'
import PracticeComparison from '../components/PracticeComparison.vue'
import PracticeEvaluation from '../components/PracticeEvaluation.vue'
import BaseIcon from '../components/BaseIcon.vue'
import '../styles/review.css'

const route = useRoute()
const source = ref(null), history = ref([]), selected = ref(null)
const loading = ref(true), loadError = ref(''), hasMore = ref(false), fetching = ref(false), moreError = ref(false)
const editor = ref(null), heading = ref(null), draft = ref(''), saving = ref(false), failure = ref(''), stale = ref(false)
const reminder = ref('')
const autoStart = ref(false), submitForEvaluation = ref(false)
const labels = { accepted: '待评价', pending: '排队中', running: '评价中', failed: '评价未完成' }
let key, version = 0

function updateRecord(record) {
  const item = history.value.find(row => row.attempt_id === record.attempt_id)
  if (item) Object.assign(item, record)
}

async function load() {
  const id = route.params.messageId
  const current = ++version
  autoStart.value = false
  loading.value = true
  loadError.value = ''
  source.value = selected.value = null
  history.value = []
  draft.value = failure.value = reminder.value = ''
  stale.value = moreError.value = fetching.value = false
  key = null
  try {
    const page = await getAttempts(id)
    if (current !== version) return
    source.value = page.source
    history.value = page.items
    selected.value = page.items[0] || null
    hasMore.value = page.has_more
  } catch (err) {
    if (current === version) loadError.value = err.code === 1004 ? '这道错题已失效或无法访问，请返回我的错题。' : '暂时无法读取练习，请稍后重试。'
  } finally {
    if (current === version) loading.value = false
  }
}
watch(() => route.params.messageId, load, { immediate: true })

async function more() {
  if (fetching.value || !hasMore.value) return
  const current = version
  fetching.value = true
  moreError.value = false
  try {
    const page = await getAttempts(source.value.id, history.value.at(-1).attempt_id)
    if (current !== version) return
    if (page.report_version !== source.value.report_version) {
      moreError.value = true
      return
    }
    history.value.push(...page.items)
    hasMore.value = page.has_more
  } catch {
    if (current === version) moreError.value = true
  } finally {
    if (current === version) fetching.value = false
  }
}
function edited() {
  if (!stale.value) failure.value = ''
  key = null
}
async function submit(evaluate) {
  if (!draft.value.trim() || saving.value || stale.value) return
  submitForEvaluation.value = evaluate
  saving.value = true
  try {
    key ||= Array.from(crypto.getRandomValues(new Uint8Array(16)), b => b.toString(16).padStart(2, '0')).join('')
    const record = await saveAttempt(source.value.id, {
      interview_id: source.value.interview_id, report_version: source.value.report_version,
      answer: draft.value.trim(), idempotency_key: key,
    })
    history.value.unshift(record)
    draft.value = ''
    edited()
    autoStart.value = evaluate && record.status === 'accepted'
    selected.value = record
    await nextTick()
    focusPractice(heading.value)
  } catch (err) {
    stale.value = [1004, 4091, 4092].includes(err.code)
    failure.value = stale.value ? '题目或记录已变化。请复制新回答，再返回错题列表核对。'
      : err.code === 1001 ? err.message : '暂时无法确认是否保存成功。回答已保留在本页，可直接重试。'
  } finally {
    saving.value = false
  }
}
function focusPractice(target) {
  if (!target) return
  target.focus({ preventScroll: true })
  // Keep the question visible below the sticky navigation, except for very long questions.
  window.scrollTo({ top: 0, behavior: 'instant' })
  if (target.getBoundingClientRect().top > window.innerHeight * 0.7) {
    target.scrollIntoView({ block: 'center', behavior: 'instant' })
  }
}
async function again() {
  reminder.value = selected.value?.evaluation?.improvement || ''
  selected.value = null
  await nextTick()
  focusPractice(editor.value)
}
function canDiscard() {
  return !saving.value && (!draft.value.trim() || window.confirm('新回答还未确认保存，确定放弃并离开吗？'))
}
async function open(item) {
  if (!canDiscard()) return
  draft.value = failure.value = reminder.value = ''
  key = null
  selected.value = item
  await nextTick()
  focusPractice(heading.value)
}
function warn(event) {
  if (draft.value.trim()) { event.preventDefault(); event.returnValue = true }
}
onBeforeRouteLeave(canDiscard)
onBeforeRouteUpdate((to, from) => to.params.messageId === from.params.messageId || canDiscard())
onMounted(() => window.addEventListener('beforeunload', warn))
onBeforeUnmount(() => window.removeEventListener('beforeunload', warn))
</script>
<style scoped>
.practice nav { display: flex; align-items: center; gap: 10px; color: var(--text-secondary); }
.practice h1 { margin-top: 6px; line-height: 1.45; text-wrap: pretty; }
.workspace { display: grid; grid-template-columns: minmax(0, 2.1fr) minmax(300px, 1fr); align-items: start; gap: 20px; }
aside { display: grid; gap: 14px; min-width: 0; }
.writing { padding: clamp(18px, 3vw, 30px); }
.actions { display: flex; align-items: center; justify-content: flex-end; gap: 22px; margin-left: auto; }
.record .record-result { margin: 5px 0 0; color: var(--accent-light); }
.writing .reminder { margin-top: 12px; padding: 12px 14px; background: var(--accent-tint); border-radius: 10px; }
.reminder b { margin-right: 8px; color: var(--accent-light); }
.writing footer { flex-wrap: wrap; margin-top: 16px; }
.writing .btn-primary { background: var(--accent-primary); margin-left: auto; }
.writing .btn-primary:hover:enabled { background: var(--accent-dark); }
textarea { width: 100%; resize: vertical; display: block; margin: 16px 0 0; min-height: 280px; padding: 16px; font: inherit; font-size: 16px; line-height: 1.85; color: inherit; background: var(--bg-surface); border: 1px solid var(--border-default); border-radius: 12px; }
textarea:focus { outline: 2px solid var(--accent-primary); outline-offset: 1px; }
.response, .reference p { white-space: pre-wrap; line-height: 1.9; }
.response { font-size: 16px; margin-top: 20px; padding-bottom: 24px; border-bottom: 1px solid var(--border-default); }
.reference summary { list-style: none; cursor: pointer; }
.reference summary span, .saved { display: inline-flex; align-items: center; gap: 6px; font-size: 13px; color: var(--accent-light); }
.reference[open] svg { transform: rotate(180deg); }
.reference small, .reference a, .history .review-link { margin-top: 14px; }
.reference p { color: var(--text-primary); }
.record { width: 100%; display: grid; text-align: left; padding: 12px; color: inherit; font: inherit; border-radius: 10px; }
.record small { display: flex; justify-content: space-between; gap: 6px; flex-wrap: wrap; margin-bottom: 3px; }
.record small span, .practice p[role=alert] { color: var(--accent-light); }
.practice p[role=alert] { margin-top: 12px; }
.record > span { overflow: hidden; text-overflow: ellipsis; white-space: nowrap; }
.history .record:hover { background: var(--bg-hover); }
.history .record[aria-current=true] { background: var(--accent-tint); }
@media (max-width: 850px) {
  .workspace { grid-template-columns: minmax(0, 1fr); gap: 14px; }
  textarea { min-height: 215px; }
  .actions { width: 100%; }
  .actions .review-link { flex-shrink: 0; }
  .writing footer .btn-primary { width: 100%; }
  .practice h1 { font-size: 22px; }
}
</style>
