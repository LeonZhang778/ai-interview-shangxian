<template>
  <div class="dashboard">
    <div class="dash-inner">

      <!-- 页头 -->
      <header class="dash-header">
        <div>
          <h1 class="dash-title">面试记录</h1>
          <p class="dash-sub" v-if="!loading && !loadError">
            共 {{ interviews.length }} 条<template v-if="visibleInterviews.length !== interviews.length">，当前筛选显示 {{ visibleInterviews.length }} 条</template>
          </p>
        </div>
        <router-link to="/resume/upload" class="btn-new">开始新面试</router-link>
      </header>

      <!-- 游客提示 -->
      <div v-if="authStore.isGuest" class="guest-hint">
        游客模式数据临时保存，
        <router-link to="/register">注册账号</router-link>后永久保留
      </div>

      <!-- 快捷入口：明确是「继续学习」的跳转，不是本页筛选 -->
      <nav v-if="!loading && !loadError && interviews.length" class="quick-nav" aria-label="继续学习">
        <span class="quick-nav-label">继续学习</span>
        <router-link to="/learning-notes" class="quick-item">
          <span class="quick-icon"><img :src="siteIcon('learning-notes')" class="quick-icon-img" alt="" /></span>
          <span class="quick-label">学习笔记</span>
        </router-link>
        <router-link to="/collections" class="quick-item">
          <span class="quick-icon"><img :src="siteIcon('collections')" class="quick-icon-img" alt="" /></span>
          <span class="quick-label">我的收藏</span>
        </router-link>
        <router-link to="/experiences" class="quick-item">
          <span class="quick-icon"><img :src="siteIcon('experience-square')" class="quick-icon-img" alt="" /></span>
          <span class="quick-label">面经广场</span>
        </router-link>
        <router-link to="/analysis" class="quick-item">
          <span class="quick-icon"><img :src="siteIcon('analysis')" class="quick-icon-img" alt="" /></span>
          <span class="quick-label">复盘总览</span>
        </router-link>
      </nav>

      <!-- 加载 -->
      <div v-if="loading" class="state-loading" role="status">正在加载面试记录…</div>
      <div v-else-if="loadError" class="state-empty state-error">
        <p class="empty-title">暂时无法加载面试记录</p>
        <p class="empty-sub">请检查网络后重试，已保存的面试不会受影响。</p>
        <button class="btn-new" type="button" @click="loadInterviews">重试</button>
      </div>

      <!-- 空状态：第一次来时只突出开始练习 -->
      <div v-else-if="interviews.length === 0" class="state-empty first-interview-card">
        <div class="first-step">从一份简历开始</div>
        <h2 class="empty-title">准备好练习下一场面试了吗？</h2>
        <p class="empty-sub">上传简历并填写目标岗位，我们会为你准备本场面试。</p>
        <router-link to="/resume/upload" class="btn-new">上传简历并开始</router-link>
      </div>

      <template v-else>
        <!-- 工具栏：搜索 + 状态筛选 + 排序 -->
        <div class="list-toolbar" role="search">
          <label class="toolbar-search">
            <BaseIcon name="search" :size="16" />
            <span class="sr-only">搜索岗位</span>
            <input v-model.trim="keyword" type="search" placeholder="搜索岗位名称" aria-label="搜索岗位名称" />
          </label>
          <label class="toolbar-select">
            <span class="sr-only">按状态筛选</span>
            <select v-model="statusFilter" aria-label="按状态筛选">
              <option value="all">全部状态</option>
              <option value="completed">已完成</option>
              <option value="evaluating">评估中</option>
              <option value="in_progress">进行中</option>
            </select>
          </label>
          <label class="toolbar-select">
            <span class="sr-only">排序方式</span>
            <select v-model="sortMode" aria-label="排序方式">
              <option value="newest">最新优先</option>
              <option value="oldest">最早优先</option>
              <option value="score">分数从高到低</option>
            </select>
          </label>
        </div>

        <!-- 筛选后为空 -->
        <div v-if="visibleInterviews.length === 0" class="state-empty filter-empty">
          <p class="empty-title">没有符合条件记录</p>
          <p class="empty-sub">换一个关键词或状态试试。</p>
          <button class="btn-ghost-inline" type="button" @click="resetFilters">清除筛选</button>
        </div>

        <!-- 面试列表 -->
        <div v-else class="interview-list">
          <article
            v-for="item in visibleInterviews"
            :key="item.interview_id"
            class="interview-card"
          >
            <div class="card-left">
              <div class="card-top">
                <span class="card-position">{{ item.target_position }}</span>
                <span :class="['card-status', `card-status--${stateMeta(item).tone}`]">
                  <BaseIcon :name="stateMeta(item).icon" :size="13" />
                  {{ stateMeta(item).label }}
                </span>
              </div>
              <div class="card-meta">
                <span>{{ difficultyMap[item.difficulty] || item.difficulty }}</span>
                <span aria-hidden="true">·</span>
                <span>{{ item.total_questions }} 题</span>
                <span aria-hidden="true">·</span>
                <!-- 固定分数列：有分显示「8.6 / 10」，无分给出清楚占位，不再让首行空着 -->
                <span v-if="hasScore(item.overall_score)" class="card-score">
                  {{ formatScore(item.overall_score) }} / 10
                  <em class="card-tier" :class="`tier-${scoreTier(item.overall_score).tone}`">{{ scoreTier(item.overall_score).label }}</em>
                </span>
                <span v-else class="card-score card-score--pending">
                  {{ pendingScoreLabel(item) }}
                </span>
                <span aria-hidden="true">·</span>
                <span :title="fullDate(item.created_at)">{{ shortDate(item.created_at) }}</span>
              </div>
              <div v-if="item.weakest_dimension && hasScore(item.weakest_dimension.score)" class="card-weakness">
                <BaseIcon name="alert-triangle" :size="13" />
                薄弱维度：{{ dimensionLabel(item.weakest_dimension.key) }} {{ formatScore(item.weakest_dimension.score) }} / 10
              </div>
            </div>
            <div class="card-actions">
              <router-link
                v-if="stateKey(item) === 'in_progress'"
                :to="`/interview/${item.interview_id}${item.mode === 'voice' ? '/live' : ''}`"
                class="btn-action btn-action--primary"
              >继续面试</router-link>
              <template v-else>
                <router-link
                  :to="`/interview/${item.interview_id}/report`"
                  class="btn-action btn-action--primary"
                >{{ stateMeta(item).cta }}</router-link>
              </template>
              <details class="more-menu" :open="openMenuId === item.interview_id">
                <summary :aria-label="`更多操作：${item.target_position}`" @click.prevent="toggleMenu(item.interview_id)">
                  <BaseIcon name="more-horizontal" :size="18" />
                </summary>
                <div class="more-menu-panel">
                  <button type="button" class="more-menu-danger" @click="askDelete(item)">
                    <BaseIcon name="trash" :size="15" /> 删除记录
                  </button>
                </div>
              </details>
            </div>
          </article>
        </div>

        <!-- 记录不足一屏：用引导卡明确下一步，而不是留大片空白 -->
        <section v-if="visibleInterviews.length < 3" class="next-guide" aria-label="下一步建议">
          <div>
            <p class="next-guide-kicker">接下来</p>
            <h2>趁热复盘，或再练一场</h2>
            <p>对照薄弱维度去学习笔记整理错题，再用同一岗位练一次，在「复盘总览」对照多场表现。</p>
          </div>
          <div class="next-guide-actions">
            <router-link to="/analysis" class="guide-link">查看复盘总览 <BaseIcon name="arrow-right" :size="14" /></router-link>
            <router-link to="/learning-notes" class="guide-link">去学习笔记 <BaseIcon name="arrow-right" :size="14" /></router-link>
          </div>
        </section>
      </template>

    </div>

    <ConfirmDialog
      :open="deleteTarget !== null"
      title="删除这条面试记录？"
      :message="deleteMessage"
      confirm-text="删除"
      cancel-text="取消"
      danger
      :loading="deleting"
      @confirm="confirmDelete"
      @cancel="cancelDelete"
    />
  </div>
</template>

<script setup>
import { ref, computed, onMounted, onBeforeUnmount } from 'vue'
import { getInterviews, deleteInterview } from '../api/interview'
import { useAuthStore } from '../stores/auth'
import { siteIcon } from '../utils/siteIcons'
import BaseIcon from '../components/BaseIcon.vue'
import ConfirmDialog from '../components/ConfirmDialog.vue'
import { formatDateTime, formatDate } from '../utils/format'
import { hasScore, formatScore, scoreTier } from '../utils/score'
import { resolveInterviewState, stateMeta } from '../utils/interviewStatus'

const authStore = useAuthStore()
const interviews = ref([])
const loading = ref(true)
const loadError = ref(false)
const difficultyMap = { easy: '简单', medium: '中等', hard: '困难' }

const DIMENSION_LABELS = {
  technical_accuracy: '技术准确性',
  reasoning: '分析与推理',
  evidence: '项目证据',
  communication: '表达与结构',
}
function dimensionLabel(key) {
  return DIMENSION_LABELS[key] || key
}

// 搜索 / 筛选 / 排序
const keyword = ref('')
const statusFilter = ref('all')
const sortMode = ref('newest')

const visibleInterviews = computed(() => {
  let list = interviews.value
  const kw = keyword.value.toLowerCase()
  if (kw) list = list.filter(i => (i.target_position || '').toLowerCase().includes(kw))
  if (statusFilter.value !== 'all') {
    list = list.filter(i => {
      const state = resolveInterviewState(i)
      if (statusFilter.value === 'completed') return state === 'completed'
      if (statusFilter.value === 'evaluating') return state === 'evaluating' || state === 'generating' || state === 'failed'
      if (statusFilter.value === 'in_progress') return state === 'in_progress'
      return true
    })
  }
  const sorted = [...list]
  if (sortMode.value === 'oldest') {
    sorted.sort((a, b) => new Date(a.created_at) - new Date(b.created_at))
  } else if (sortMode.value === 'score') {
    sorted.sort((a, b) => (hasScore(b.overall_score) ? Number(b.overall_score) : -1) - (hasScore(a.overall_score) ? Number(a.overall_score) : -1))
  } else {
    sorted.sort((a, b) => new Date(b.created_at) - new Date(a.created_at))
  }
  return sorted
})

function resetFilters() {
  keyword.value = ''
  statusFilter.value = 'all'
  sortMode.value = 'newest'
}

function stateKey(item) {
  return resolveInterviewState(item)
}

function pendingScoreLabel(item) {
  const state = resolveInterviewState(item)
  if (state === 'failed') return '报告生成失败'
  if (state === 'evaluating') return '评估中'
  if (state === 'generating') return '生成报告中'
  if (state === 'in_progress') return `进度 ${Math.min(item.current_question_index || 0, item.total_questions || 0)} / ${item.total_questions || 0} 题`
  return '—'
}

// 日期：列表用短格式（同时保留完整时间在 title），跨年时带上年份
function shortDate(value) {
  if (!value) return ''
  const date = new Date(value)
  if (Number.isNaN(date.getTime())) return ''
  const now = new Date()
  const sameYear = date.getFullYear() === now.getFullYear()
  return sameYear ? formatDateTime(value).slice(5) : formatDate(value)
}
function fullDate(value) {
  return formatDateTime(value)
}

// 「···」菜单
const openMenuId = ref(null)
function toggleMenu(id) {
  openMenuId.value = openMenuId.value === id ? null : id
}
function closeMenuOnOutsideClick(event) {
  if (!event.target.closest?.('.more-menu')) openMenuId.value = null
}
onMounted(() => document.addEventListener('click', closeMenuOnOutsideClick))
onBeforeUnmount(() => document.removeEventListener('click', closeMenuOnOutsideClick))

async function loadInterviews() {
  loading.value = true
  loadError.value = false
  try {
    const data = await getInterviews()
    interviews.value = data.items || []
  } catch (e) {
    console.error('加载面试记录失败:', e)
    loadError.value = true
  } finally {
    loading.value = false
  }
}

onMounted(loadInterviews)

// 删除：先弹确认框（标题带岗位与日期），确认后才发请求
const deleteTarget = ref(null)
const deleting = ref(false)
const deleteMessage = computed(() => {
  if (!deleteTarget.value) return ''
  const d = deleteTarget.value
  return `将删除「${d.target_position}」在 ${formatDateTime(d.created_at)} 的面试记录与报告，删除后无法恢复。`
})

function askDelete(item) {
  openMenuId.value = null
  deleteTarget.value = item
}
function cancelDelete() {
  if (deleting.value) return
  deleteTarget.value = null
}
async function confirmDelete() {
  if (!deleteTarget.value || deleting.value) return
  deleting.value = true
  const id = deleteTarget.value.interview_id
  try {
    await deleteInterview(id)
    interviews.value = interviews.value.filter(i => i.interview_id !== id)
    deleteTarget.value = null
  } catch (e) {
    alert('删除失败：' + (e?.message || '请稍后再试'))
  } finally {
    deleting.value = false
  }
}
</script>

<style scoped>
.dashboard {
  min-height: 100vh;
  background: var(--bg-base);
  padding: 48px 20px;
}

.dash-inner {
  max-width: 1040px;
  margin: 0 auto;
}

/* ---- 页头 ---- */
.dash-header {
  display: flex;
  justify-content: space-between;
  align-items: flex-start;
  margin-bottom: 24px;
}

.dash-title {
  font-size: 26px;
  font-weight: 700;
  color: var(--text-primary);
  letter-spacing: -0.02em;
  font-family: "Noto Sans SC", sans-serif;
  margin: 0 0 4px;
}

.dash-sub {
  font-size: 13px;
  color: var(--text-muted);
  margin: 0;
}

.btn-new {
  display: inline-flex;
  align-items: center;
  justify-content: center;
  min-height: 40px;
  padding: 0 22px;
  background: var(--accent-primary);
  color: var(--on-accent);
  border: none;
  border-radius: var(--radius-md);
  font-size: 14px;
  font-weight: 600;
  cursor: pointer;
  text-decoration: none;
  transition: opacity 0.15s, transform 0.15s;
  white-space: nowrap;
  flex-shrink: 0;
}
.btn-new:hover { background: var(--accent-dark); color: var(--on-accent); }

/* ---- 游客提示 ---- */
.guest-hint {
  padding: 10px 14px;
  border: 1px solid var(--border-default);
  border-radius: var(--radius-md);
  font-size: 13px;
  color: var(--text-secondary);
  margin-bottom: 20px;
  background: var(--bg-hover);
}
.guest-hint a { color: var(--accent-primary); font-weight: 600; }

/* ---- 快捷入口（继续学习） ---- */
.quick-nav {
  display: flex;
  align-items: center;
  gap: 8px;
  margin-bottom: 20px;
  flex-wrap: wrap;
}
.quick-nav-label {
  flex: 0 0 auto;
  margin-right: 4px;
  color: var(--text-muted);
  font-size: 12px;
  font-weight: 600;
  letter-spacing: 0.04em;
}

.quick-item {
  display: flex;
  align-items: center;
  gap: 7px;
  padding: 7px 14px;
  border: 1px solid var(--border-default);
  border-radius: 999px;
  text-decoration: none;
  font-size: 13px;
  color: var(--text-secondary);
  background: var(--bg-card);
  transition: border-color 0.15s, color 0.15s, background 0.15s;
}

.quick-item:hover {
  border-color: var(--border-hover);
  color: var(--text-primary);
  background: var(--bg-hover);
}

.quick-icon {
  display: flex;
  align-items: center;
  color: var(--accent-primary);
}

.quick-icon-img {
  width: 20px;
  height: 20px;
  object-fit: contain;
}

.quick-label { font-weight: 500; }

/* ---- 工具栏 ---- */
.list-toolbar {
  display: flex;
  gap: 10px;
  flex-wrap: wrap;
  margin-bottom: 14px;
}
.toolbar-search {
  display: flex;
  align-items: center;
  gap: 8px;
  flex: 1 1 240px;
  max-width: 320px;
  min-height: 40px;
  padding: 0 12px;
  border: 1px solid var(--border-default);
  border-radius: 10px;
  background: var(--bg-card);
  color: var(--text-muted);
}
.toolbar-search input {
  flex: 1;
  min-width: 0;
  border: 0;
  outline: 0;
  background: transparent;
  color: var(--text-primary);
  font-size: 13px;
}
.toolbar-search:focus-within { border-color: var(--border-focus); }
.toolbar-select select {
  min-height: 40px;
  padding: 0 30px 0 12px;
  border: 1px solid var(--border-default);
  border-radius: 10px;
  background: var(--bg-card);
  color: var(--text-secondary);
  font-size: 13px;
  cursor: pointer;
}
.sr-only {
  position: absolute;
  width: 1px;
  height: 1px;
  padding: 0;
  margin: -1px;
  overflow: hidden;
  clip: rect(0, 0, 0, 0);
  white-space: nowrap;
  border: 0;
}

/* ---- 状态 ---- */
.state-loading {
  text-align: center;
  padding: 80px 0;
  color: var(--text-muted);
  font-size: 14px;
}

.state-empty {
  text-align: center;
  padding: 44px 24px;
  border: 1px solid var(--border-default);
  border-radius: var(--radius-lg);
  background: var(--bg-card);
  display: flex;
  flex-direction: column;
  align-items: center;
  gap: 8px;
}

.empty-title {
  font-size: 17px;
  font-weight: 600;
  color: var(--text-primary);
  margin: 8px 0 0;
}

.first-interview-card { min-height: 300px; justify-content: center; }
.first-step { color: var(--accent-primary); font-size: 12px; font-weight: 700; letter-spacing: .04em; }
.state-error .empty-title { color: var(--state-error); }
.empty-sub {
  font-size: 14px;
  color: var(--text-muted);
  margin: 0 0 20px;
}
.filter-empty { padding: 36px 24px; }
.btn-ghost-inline {
  padding: 8px 16px;
  border: 1px solid var(--border-default);
  border-radius: 8px;
  background: var(--bg-card);
  color: var(--text-secondary);
  font-size: 13px;
  cursor: pointer;
}
.btn-ghost-inline:hover { color: var(--text-primary); border-color: var(--border-hover); }

/* ---- 面试列表 ---- */
.interview-list {
  display: flex;
  flex-direction: column;
  gap: 1px;
  border: 1px solid var(--border-default);
  border-radius: var(--radius-lg);
  overflow: hidden;
  background: var(--border-default);
}

.interview-card {
  display: flex;
  align-items: flex-start;
  justify-content: space-between;
  gap: 16px;
  padding: 16px 20px;
  background: var(--bg-card);
  border-bottom: 1px solid var(--border-default);
  transition: background 0.15s;
}
.interview-card:last-child { border-bottom: none; }
.interview-card:hover { background: var(--bg-hover); }

.card-left { flex: 1; min-width: 0; }

.card-top {
  display: flex;
  align-items: center;
  gap: 10px;
  margin-bottom: 6px;
  flex-wrap: wrap;
}

.card-position {
  font-size: 15px;
  font-weight: 600;
  color: var(--text-primary);
  overflow: hidden;
  text-overflow: ellipsis;
  white-space: nowrap;
}

.card-status {
  display: inline-flex;
  align-items: center;
  gap: 4px;
  flex-shrink: 0;
  font-size: 11px;
  font-weight: 600;
  padding: 2px 8px;
  border-radius: 999px;
  letter-spacing: 0.03em;
}
.card-status--success { background: var(--green-bg); color: var(--state-success); }
.card-status--warning { background: var(--amber-bg); color: var(--state-warning); }
.card-status--danger { background: var(--red-bg); color: var(--state-error); }
.card-status--info { background: var(--soft-info); color: var(--state-info); }

.card-meta {
  display: flex;
  align-items: center;
  gap: 8px;
  font-size: 12px;
  color: var(--text-muted);
  flex-wrap: wrap;
  font-variant-numeric: tabular-nums;
}

.card-score {
  color: var(--text-primary);
  font-weight: 600;
  display: inline-flex;
  align-items: center;
  gap: 6px;
}
.card-score--pending { color: var(--text-muted); font-weight: 500; }
.card-tier {
  font-style: normal;
  font-size: 11px;
  font-weight: 600;
  padding: 1px 6px;
  border-radius: 999px;
}
.card-tier.tier-success { background: var(--green-bg); color: var(--state-success); }
.card-tier.tier-warning { background: var(--amber-bg); color: var(--state-warning); }
.card-tier.tier-danger { background: var(--red-bg); color: var(--state-error); }

.card-weakness {
  display: inline-flex;
  align-items: center;
  gap: 5px;
  margin-top: 7px;
  padding: 2px 8px;
  border-radius: 999px;
  background: var(--amber-bg);
  color: var(--state-warning);
  font-size: 11px;
  font-weight: 600;
}

.card-actions {
  display: flex;
  align-items: center;
  gap: 6px;
  flex-shrink: 0;
}

.btn-action {
  display: inline-flex;
  align-items: center;
  justify-content: center;
  min-height: 36px;
  padding: 0 14px;
  border: 1px solid var(--border-default);
  border-radius: var(--radius-md);
  font-size: 13px;
  font-weight: 500;
  color: var(--text-secondary);
  background: transparent;
  text-decoration: none;
  cursor: pointer;
  transition: background 0.15s, border-color 0.15s, color 0.15s;
  white-space: nowrap;
}

.btn-action:hover {
  background: var(--bg-hover);
  border-color: var(--border-hover);
  color: var(--text-primary);
}

.btn-action--primary {
  background: var(--accent-primary);
  border-color: var(--accent-primary);
  color: var(--on-accent);
}
.btn-action--primary:hover {
  background: var(--accent-dark);
  border-color: var(--accent-dark);
  color: var(--on-accent);
}

/* 「···」更多菜单：删除收进二级菜单，不再与主操作并排 */
.more-menu { position: relative; }
.more-menu summary {
  display: flex;
  align-items: center;
  justify-content: center;
  width: 36px;
  height: 36px;
  border-radius: var(--radius-md);
  color: var(--text-muted);
  cursor: pointer;
  list-style: none;
}
.more-menu summary::-webkit-details-marker { display: none; }
.more-menu summary:hover { background: var(--bg-hover); color: var(--text-primary); }
.more-menu-panel {
  position: absolute;
  right: 0;
  top: calc(100% + 6px);
  z-index: 20;
  min-width: 150px;
  padding: 6px;
  border: 1px solid var(--border-default);
  border-radius: 10px;
  background: var(--bg-card);
  box-shadow: var(--shadow-lg);
}
.more-menu-danger {
  display: flex;
  align-items: center;
  gap: 8px;
  width: 100%;
  padding: 9px 10px;
  border: 0;
  border-radius: 8px;
  background: transparent;
  color: var(--state-error);
  font-size: 13px;
  font-weight: 500;
  cursor: pointer;
  text-align: left;
}
.more-menu-danger:hover { background: var(--red-bg); }

/* ---- 引导卡 ---- */
.next-guide {
  display: flex;
  align-items: center;
  justify-content: space-between;
  gap: 24px;
  margin-top: 16px;
  padding: 20px 22px;
  border: 1px solid var(--border-default);
  border-left: 3px solid var(--accent-primary);
  border-radius: 14px;
  background: color-mix(in srgb, var(--accent-primary) 4%, var(--bg-card));
}
.next-guide-kicker {
  margin: 0 0 4px;
  color: var(--accent-primary);
  font-size: 11px;
  font-weight: 700;
  letter-spacing: 0.06em;
}
.next-guide h2 { margin: 0 0 6px; font-size: 16px; color: var(--text-primary); }
.next-guide p { margin: 0; font-size: 13px; color: var(--text-secondary); line-height: 1.7; }
.next-guide-actions { display: flex; flex-direction: column; gap: 6px; flex-shrink: 0; }
.guide-link {
  display: inline-flex;
  align-items: center;
  gap: 6px;
  color: var(--accent-primary);
  font-size: 13px;
  font-weight: 600;
  text-decoration: none;
}
.guide-link:hover { color: var(--accent-dark); }

/* ---- 响应式 ---- */
@media (max-width: 700px) {
  .dashboard { padding: 28px 16px; }
  .interview-card { flex-direction: column; align-items: stretch; gap: 12px; }
  .card-actions { justify-content: flex-end; }
  .quick-nav { gap: 6px; }
  .next-guide { flex-direction: column; align-items: flex-start; gap: 12px; }
  .toolbar-search { max-width: none; }
}
</style>
