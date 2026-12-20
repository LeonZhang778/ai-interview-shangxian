<template>
  <main class="review-page">
    <header class="review-header">
      <div>
        <router-link v-if="!overview" class="review-link" :to="link('/analysis')">← 复盘总览</router-link>
        <h1>{{ overview ? '复盘总览' : history ? '面试记录' : '薄弱知识点' }}</h1>
        <p>{{ overview ? '对照多场面试，找到下一次最值得改进的地方。' : history ? '这里收录已结束的面试。进行中的面试可以在「练习」中继续。' : '按报告中的薄弱项原文归类，同一场面试只计一次。' }}</p>
      </div>
      <div class="review-controls">
        <select aria-label="时间范围" :value="days" @change="filter('days', $event.target.value)">
          <option value="">全部时间</option><option value="7">近 7 天</option><option value="30">近 30 天</option><option value="90">近 90 天</option>
        </select>
        <select aria-label="面试岗位" :value="position" @change="filter('position', $event.target.value)">
          <option value="">全部岗位</option><option v-for="name in positions" :key="name">{{ name }}</option>
        </select>
      </div>
    </header>
    <div v-if="loading" class="review-panel review-empty" role="status">正在整理面试记录…</div>
    <div v-else-if="failed" class="review-panel review-empty" role="alert">面试记录加载失败。<button class="review-link" @click="load">重新加载</button></div>
    <div v-else-if="!filtered.length" class="review-panel review-empty">
      <h2>{{ position || days ? '没有符合条件的面试' : '还没有已结束的面试' }}</h2>
      <router-link v-if="position || days" class="review-link" :to="route.path">清除筛选</router-link>
      <router-link v-else class="review-link" to="/dashboard">去练习 →</router-link>
    </div>
    <template v-else>
      <section v-if="overview" class="review-panel metrics" aria-label="面试统计">
        <div><span>可读报告</span><strong>{{ reports.length }}</strong><small>共结束 {{ filtered.length }} 场面试</small></div>
        <div><span>综合均分</span><div class="average-score"><strong>{{ stats.average }}</strong><span v-if="stats.scored">/ 10</span></div><small>{{ stats.scored }} 场有评分</small></div>
        <div><span>薄弱知识点</span><strong>{{ stats.frequent.length }}</strong><small>{{ repeated ? `${repeated} 项在多场出现` : '暂无跨场重复项' }}</small></div>
        <div v-if="priority" class="priority">
          <span><BaseIcon name="target" :size="16" /> 优先关注 · {{ repeated ? `${priority.sources.length} 场提到` : '最近提到' }}</span>
          <b>{{ priority.keyword }}</b>
          <router-link class="review-link" :to="sourceLink(priority.sources[0])">查看来源报告 <BaseIcon name="arrow-right" :size="14" /></router-link>
        </div>
        <div v-else class="priority"><span>优先关注</span><b>暂无可归纳的薄弱项</b><router-link class="review-link" :to="link('/analysis/history')">查看面试记录 →</router-link></div>
      </section>
      <div :class="{ 'review-grid': overview }">
        <section v-if="overview || history" class="review-panel">
          <header class="review-row"><h2><BaseIcon name="history" />{{ overview ? '最近面试' : `已结束 · ${filtered.length} 场` }}</h2>
            <router-link v-if="overview" class="review-link" :to="link('/analysis/history')">全部记录 <BaseIcon name="chevron-right" :size="15" /></router-link>
          </header>
          <router-link v-for="item in overview ? filtered.slice(0, 4) : filtered" :key="item.interview_id" class="review-row review-item interview-entry" :to="sourceLink(item)">
            <div><b>{{ item.target_position || '未指定岗位' }}</b><small>{{ formatDateTime(item.created_at) }} · {{ item.total_questions }} 题</small></div>
            <span class="result" :class="{ scored: item.report_status === 'ready' && hasScore(item.overall_score) }">{{ item.report_status !== 'ready' ? stateMeta(item).label : hasScore(item.overall_score) ? formatScore(item.overall_score) + ' 分' : '未评分' }}</span>
            <BaseIcon name="chevron-right" :size="16" />
          </router-link>
        </section>
        <section v-if="!history" class="review-panel">
          <header class="review-row"><h2><BaseIcon name="target" />{{ overview ? '薄弱知识点' : `匹配 ${topics.length} 项` }}</h2>
            <router-link v-if="overview" class="review-link" :to="link('/analysis/weaknesses')">查看全部 <BaseIcon name="chevron-right" :size="15" /></router-link>
            <div v-else class="review-controls">
              <input v-model.trim="search" type="search" aria-label="搜索薄弱知识点" placeholder="搜索薄弱知识点" />
              <select v-model="sort" aria-label="排序"><option value="frequent">高频优先</option><option value="recent">最近提到</option></select>
            </div>
          </header>
          <p v-if="!topics.length" class="review-empty">{{ search ? '没有匹配的薄弱项，试试其他关键词。' : '当前范围暂无薄弱项记录，可打开单场报告查看反馈。' }}</p>
          <details v-for="topic in topics" :key="topic.keyword" class="topic">
            <summary class="review-row review-item"><div><b>{{ topic.keyword }}</b><small>{{ topic.sources[0].target_position || '未指定岗位' }} · {{ formatDate(topic.sources[0].created_at) }}</small></div><span class="frequency">{{ topic.sources.length }} 场</span><BaseIcon name="chevron-down" :size="16" /></summary>
            <div class="sources">
              <b>来源报告</b>
              <router-link v-for="row in topic.sources" :key="row.interview_id" class="review-link" :to="sourceLink(row)">{{ row.target_position }} · {{ formatDateTime(row.created_at) }} →</router-link>
              <template v-if="!overview">
                <b>相关面经</b>
                <span v-if="recLoading">加载中…</span>
                <button v-else-if="recFailed" class="review-link" @click="loadRecommendations">加载失败，重新获取</button>
                <template v-else-if="experiences.get(topic.keyword)?.length">
                  <router-link v-for="exp in experiences.get(topic.keyword)" :key="exp.id" class="review-link" :to="`/experiences/${exp.id}`">{{ exp.title }} →</router-link>
                </template>
                <span v-else>暂无匹配面经</span>
              </template>
            </div>
          </details>
        </section>
      </div>
    </template>
    <div v-if="overview" class="review-grid">
      <MistakeList compact />
      <section class="review-panel">
        <h2>继续学习</h2>
        <router-link v-for="entry in studyLinks" :key="entry.to" class="review-row review-item" :to="entry.to">
          <BaseIcon :name="entry.icon" /><div><b>{{ entry.label }}</b><small>{{ entry.description }}</small></div><BaseIcon name="chevron-right" :size="16" />
        </router-link>
      </section>
    </div>
  </main>
</template>

<script setup>
import { computed, onMounted, ref, watch } from 'vue'
import { useRoute, useRouter } from 'vue-router'
import { getInterviews } from '../api/interview'
import { getWeaknessRecommendations } from '../api/learningNote'
import BaseIcon from '../components/BaseIcon.vue'
import MistakeList from '../components/MistakeList.vue'
import { formatDate, formatDateTime } from '../utils/format'
import { hasScore, formatScore } from '../utils/score'
import { stateMeta } from '../utils/interviewStatus'
import { previewTopics, reviewStats } from '../utils/review'
import '../styles/review.css'

const route = useRoute()
const router = useRouter()
const overview = computed(() => route.name === 'Analysis')
const history = computed(() => route.name === 'ReviewHistory')
const studyLinks = [
  { to: '/learning-notes', icon: 'notebook', label: '学习笔记', description: '整理答题思路与项目经验' },
  { to: '/flashcards', icon: 'repeat', label: '闪卡复习', description: '回忆知识点，巩固记忆' },
]
const interviews = ref([])
const loading = ref(true)
const failed = ref(false)
const position = computed(() => typeof route.query.position === 'string' ? route.query.position : '')
const days = computed(() => ['7', '30', '90'].includes(route.query.days) ? route.query.days : '')
const positions = computed(() => [...new Set([...interviews.value.map(i => i.target_position), position.value].filter(Boolean))])
function link(path) {
  return { path, query: { days: days.value || undefined, position: position.value || undefined } }
}
function sourceLink(row) {
  return link(`/interview/${row.interview_id}/report`)
}
function filter(key, value) {
  router.replace({ query: { ...route.query, [key]: value || undefined } })
}
const filtered = computed(() => {
  const since = Date.now() - Number(days.value) * 86400000
  return interviews.value.filter(row => (!days.value || Date.parse(row.created_at) >= since)
    && (!position.value || row.target_position === position.value))
})
const reports = computed(() => filtered.value.filter(row => row.report_status === 'ready'))
const stats = computed(() => reviewStats(reports.value))
const repeated = computed(() => stats.value.frequent.filter(item => item.sources.length > 1).length)
const priority = computed(() => stats.value.frequent[0])
const search = ref('')
const sort = ref('frequent')
const topics = computed(() => overview.value
  ? previewTopics(stats.value.frequent)
  : stats.value[sort.value].filter(item => item.keyword.toLowerCase().includes(search.value.toLowerCase())))
const recLoading = ref(false)
const recFailed = ref(false)
const experiences = ref(new Map())
async function loadRecommendations() {
  recLoading.value = true
  recFailed.value = false
  try {
    const groups = await getWeaknessRecommendations(20)
    experiences.value = new Map(groups.map(group => [group.keyword, group.experiences]))
  } catch {
    recFailed.value = true
  } finally {
    recLoading.value = false
  }
}
async function load() {
  loading.value = true
  failed.value = false
  try {
    const data = await getInterviews({ include_weaknesses: true })
    interviews.value = data.items.filter(row => row.status === 'completed')
  } catch {
    failed.value = true
  } finally {
    loading.value = false
  }
}
watch(() => route.name, name => {
  search.value = ''
  sort.value = 'frequent'
  if (name === 'ReviewWeaknesses') loadRecommendations()
}, { immediate: true })
onMounted(load)
</script>
