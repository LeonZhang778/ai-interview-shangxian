<template>
  <section class="review-panel mistake-list" :class="{ compact }" aria-label="错题列表">
    <header class="review-row">
      <h2 v-if="compact"><BaseIcon name="clipboard" />我的错题<small v-if="result && !failed">共 {{ result.total }} 条</small></h2>
      <div v-else class="sources-tabs" role="group" aria-label="错题来源">
        <button v-for="(label, key) in sources" :key="key" :aria-pressed="filters.source === key" @click="change({ source: key })">
          {{ label }} <span>{{ result?.counts[key] ?? '–' }}</span>
        </button>
      </div>
      <router-link v-if="compact" class="review-link" to="/mistakes">全部错题 <BaseIcon name="chevron-right" :size="15" /></router-link>
      <router-link v-else class="review-link" to="/learning-notes/edit?type=mistake">＋ 记录错题</router-link>
    </header>
    <form v-if="!compact" class="review-controls" @submit.prevent="search">
      <input v-model="query" type="search" aria-label="搜索题目或笔记标题" placeholder="搜索题目或笔记标题" maxlength="120" @input="scheduleSearch" />
      <select aria-label="面试岗位" :value="filters.position" @change="change({position: $event.target.value})">
        <option value="">全部岗位</option>
        <option v-for="position in positions" :key="position">{{ position }}</option>
      </select>
      <select aria-label="排序" :value="filters.sort" @change="change({sort: $event.target.value})">
        <option value="recent">最近优先</option><option value="score">低分优先</option>
      </select>
      <button v-if="filtered" type="button" class="review-link" @click="reset">重置</button>
    </form>
    <p v-if="loading" role="status">正在加载错题…</p>
    <p v-else-if="failed" role="alert">暂时无法读取错题。<button class="review-link" @click="load">重试</button></p>
    <div v-else-if="!result?.items.length" class="mistake-empty">
      <template v-if="filtered || page > 1">
        <b>没有符合条件的错题</b><button class="review-link" @click="reset">查看全部错题</button>
      </template>
      <template v-else>
        <b>还没有错题</b>
        <p>{{ compact ? '报告中低于 6 分的已答题目会自动出现在这里。' : '想复习得分较高的题目？也可以手动记下问题和改进思路。' }}</p>
        <router-link class="review-link" to="/learning-notes/edit?type=mistake">记录第一道错题 →</router-link>
      </template>
    </div>
    <template v-else>
      <component :is="item.source === 'auto' ? 'button' : RouterLink" v-for="item in result.items" :key="`${item.source}-${item.id}`"
        v-bind="item.source === 'auto' ? { onClick: () => openDetail(item.id), 'aria-haspopup': 'dialog' } : { to: `/learning-notes/${item.id}` }"
        class="review-row review-item">
        <div>
          <b>{{ item.title }}</b>
          <small>
            <span>{{ sources[item.source] }}<template v-if="item.position"> · {{ item.position }}</template></span>
            <span v-if="item.source === 'auto'" class="number">第 {{ item.question_index + 1 }} 题</span>
            <span v-else-if="item.tags">{{ item.tags }}</span>
            <span class="date">{{ formatDate(item.date) }}</span>
          </small>
        </div>
        <span v-if="item.score != null" class="mark">{{ item.score }}<span> / 10</span></span>
        <BaseIcon name="chevron-right" :size="16" />
      </component>
      <footer v-if="!compact && result.total > size" class="review-row">
        <button class="review-link" :disabled="page === 1" @click="turn(page - 1)">上一页</button>
        <span>{{ page }} / {{ Math.ceil(result.total / size) }}</span>
        <button class="review-link" :disabled="page * size >= result.total" @click="turn(page + 1)">下一页</button>
      </footer>
    </template>
    <dialog ref="modal" aria-label="错题详情" @close="closeDetail" @click.self="modal.close()">
      <article>
        <header class="review-row"><h2>错题详情</h2><button class="review-link" autofocus @click="modal.close()">关闭</button></header>
        <p v-if="detailFailed" role="alert">无法读取原题，请刷新列表后重试。<button class="review-link" @click="modal.close(); load()">刷新列表</button></p>
        <p v-else-if="!detail" role="status">正在读取原题…</p>
        <template v-else>
          <small>{{ detail.position }} · 第 {{ detail.question_index + 1 }} 题 · {{ formatDateTime(detail.date) }}</small>
          <div class="review-row"><h3>{{ detail.title }}</h3><span class="mark">{{ detail.score }}<span> / 10</span></span></div>
          <h4>我的原答</h4><p class="answer">{{ detail.answer }}</p>
          <h4>评分反馈</h4><p>{{ detail.feedback || '原报告未提供文字反馈。' }}</p>
          <details v-if="detail.dimensions.length">
            <summary>查看评分依据</summary>
            <section v-for="(d, index) in detail.dimensions" :key="index">
              <b>{{ d.name || d.key }} <template v-if="d.score != null">{{ d.score }} / {{ d.max_score || 10 }}</template></b>
              <p v-for="(e, i) in d.evidence" :key="i">“{{ e.quote }}”</p>
              <p v-for="(m, i) in d.missing_evidence" :key="i">未覆盖：{{ m.description }}</p>
              <p v-for="action in d.improvement_actions" :key="action">建议：{{ action }}</p>
            </section>
          </details>
          <footer class="review-row">
            <router-link class="review-link" :to="`/interview/${detail.interview_id}/report`">查看原面试报告 →</router-link>
            <router-link class="btn btn-primary" :to="{ path: `/mistakes/${detail.id}/practice`, query: compact ? {} : route.query }">重新作答</router-link>
          </footer>
        </template>
      </article>
    </dialog>
  </section>
</template>
<script setup>
import { computed, onBeforeUnmount, ref, watch } from 'vue'
import { RouterLink, useRoute, useRouter } from 'vue-router'
import { getMistakes, getMistake } from '../api/learningNote'
import { formatDate, formatDateTime } from '../utils/format'
import BaseIcon from './BaseIcon.vue'

const props = defineProps({ compact: Boolean })
const route = useRoute()
const router = useRouter()
const sources = { all: '全部', auto: '自动收录', manual: '手动记录' }
const size = props.compact ? 2 : 10
const query = ref('')
const result = ref(null)
const loading = ref(true)
const failed = ref(false)
const filters = computed(() => {
  const q = props.compact ? {} : route.query
  return {
    source: ['auto', 'manual'].includes(q.source) ? q.source : 'all',
    sort: q.sort === 'score' ? 'score' : 'recent',
    keyword: typeof q.keyword === 'string' ? q.keyword.slice(0, 120) : '',
    position: typeof q.position === 'string' ? q.position.slice(0, 255) : '',
    page: Number.isSafeInteger(+q.page) && +q.page > 0 ? +q.page : 1,
  }
})
const page = computed(() => filters.value.page)
const positions = computed(() => [...new Set([...(result.value?.positions || []), filters.value.position].filter(Boolean))])
const filtered = computed(() => filters.value.source !== 'all' || filters.value.keyword || filters.value.position || filters.value.sort !== 'recent')
let timer, request = 0
function change(patch) {
  clearTimeout(timer)
  const next = { ...filters.value, keyword: query.value.trim(), page: 1, ...patch }
  router.replace({ query: {
    keyword: next.keyword || undefined,
    position: next.position || undefined,
    source: next.source === 'all' ? undefined : next.source,
    sort: next.sort === 'recent' ? undefined : next.sort,
    page: next.page === 1 ? undefined : next.page,
  } })
}
function search() { change({}) }
function scheduleSearch() { clearTimeout(timer); timer = setTimeout(search, 320) }
function reset() { clearTimeout(timer); query.value = ''; router.replace({ query: {} }) }
function turn(index) { change({ page: index }); window.scrollTo(0, 0) }
async function load() {
  const id = ++request
  loading.value = true
  failed.value = false
  try {
    const data = await getMistakes({ ...filters.value, size })
    if (id === request) result.value = data
  } catch {
    if (id === request) failed.value = true
  } finally {
    if (id === request) loading.value = false
  }
}
watch(filters, value => { query.value = value.keyword; load() }, { immediate: true })
onBeforeUnmount(() => clearTimeout(timer))

const modal = ref(null)
const detail = ref(null)
const detailFailed = ref(false)
let selection = 0
function closeDetail() { selection++; detail.value = null; detailFailed.value = false }
async function openDetail(id) {
  const current = ++selection
  detail.value = null
  detailFailed.value = false
  modal.value.showModal()
  modal.value.scrollTop = 0
  try {
    const data = await getMistake(id)
    if (current === selection) detail.value = data
  } catch {
    if (current === selection) detailFailed.value = true
  }
}
</script>
<style scoped>
.sources-tabs { display: flex; gap: 4px; flex-wrap: wrap; }
.sources-tabs button { border-radius: 9px; font: inherit; color: var(--text-secondary); padding: 8px 12px; }
.sources-tabs button[aria-pressed=true] { background: var(--accent-tint); color: var(--accent-light); font-weight: 600; }
.sources-tabs span { font-variant-numeric: tabular-nums; margin-left: 3px; }
.mistake-list .review-controls { justify-content: start; flex-wrap: wrap; padding: 6px 0 16px; border-bottom: 1px solid var(--border-default); }
.mistake-list input { flex: 1; max-width: none; min-width: 170px; }
.mistake-list .review-item { width: 100%; text-align: left; font: inherit; overflow-wrap: anywhere; }
.review-item small { display: flex; flex-wrap: wrap; column-gap: 7px; }
.review-item small span + span::before { content: '·'; margin-right: 7px; }
.date, .number { white-space: nowrap; }
.review-item b { display: -webkit-box; -webkit-line-clamp: 2; -webkit-box-orient: vertical; overflow: hidden; }
.mark { font-size: 19px; font-weight: 650; white-space: nowrap; color: var(--text-primary); }
.mark span { color: var(--text-muted); font-size: 12px; font-weight: 400; }
.mistake-list dialog { background: var(--bg-surface); color: var(--text-primary); width: min(600px, 94vw); max-height: 85dvh; padding: 0; margin: auto; border: 1px solid var(--border-default); border-radius: 18px; overscroll-behavior: contain; }
dialog::backdrop { background: rgb(12 18 35 / 46%); }
article { overflow-wrap: anywhere; padding: clamp(18px, 4vw, 28px); }
article header { margin-bottom: 20px; }
article h3 { font-size: 18px; margin: 6px 0; }
article h4 { margin: 18px 0 6px; }
article p { white-space: pre-wrap; }
article .answer { padding: 14px; background: var(--bg-hover); border-radius: 10px; color: var(--text-primary); }
article details { margin-top: 16px; }
article summary { cursor: pointer; font-weight: 550; }
article section { margin-top: 10px; }
article footer { margin-top: 22px; flex-wrap: wrap; }
@media (max-width: 640px) {
  .sources-tabs button { padding: 8px 5px; font-size: 13px; }
  .mistake-list input { flex-basis: 100%; }
  .mistake-list select { flex: 1; }
  .mark { font-size: 16px; }
  .mistake-list .review-item small { font-size: 12px; }
  /* Keep scores clear of the floating feedback control while scrolling. */
  .mistake-list .review-item { gap: 6px; padding-right: 24px; }
  .mistake-list .review-item > svg { display: none; }
}
@media (max-width: 440px) {
  .review-item small span:first-child { flex-basis: 100%; }
  .review-item small span:nth-child(2)::before { content: none; }
}
</style>
