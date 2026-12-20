<template>
  <div class="my-experiences-page">
    <div class="main-container">
      <!-- 标题行：左侧标题/说明，右侧主按钮「投稿面经」 -->
      <header class="page-head">
        <div class="page-head-text">
          <h1>我的投稿</h1>
          <p class="page-head-desc">查看投稿状态，继续修改待完善内容</p>
        </div>
        <router-link to="/experiences/submit" class="btn-submit-hero">
          <BaseIcon name="pencil" :size="15" />
          <span>投稿面经</span>
        </router-link>
      </header>

      <!-- 状态筛选 + 共 N 篇 -->
      <div class="list-toolbar">
        <div class="status-tabs" role="tablist" aria-label="按投稿状态筛选">
          <button
            v-for="tab in STATUS_TABS"
            :key="tab.value"
            type="button"
            role="tab"
            class="status-tab"
            :class="{ active: activeStatus === tab.value, 'is-zero': countOf(tab.value) === 0 }"
            :aria-selected="activeStatus === tab.value"
            :title="`${tab.label}：${countOf(tab.value)} 篇`"
            @click="switchStatus(tab.value)"
          >
            <span class="status-tab-label">{{ tab.label }}</span>
            <span class="status-tab-count">{{ countOf(tab.value) }}</span>
          </button>
        </div>
        <p class="list-count" aria-live="polite">共 {{ total }} 篇投稿</p>
      </div>

      <div v-if="loading" class="loading-state" role="status">加载中…</div>

      <!-- 空态：无投稿 -->
      <EmptyState
        v-else-if="items.length === 0 && !activeStatus"
        illustration="newspaper"
        title="你还没有投稿过面经"
        description="把真实的面试经历写下来，既能帮到后面的人，也能留下自己的复盘。"
        primary-label="去投稿"
        primary-to="/experiences/submit"
      />

      <!-- 空态：当前状态筛选下没有内容 -->
      <EmptyState
        v-else-if="items.length === 0"
        illustration="newspaper"
        title="该状态下暂无投稿"
        description="换个状态标签看看，或继续完善草稿后重新提交。"
        primary-label="查看全部投稿"
        @primary="switchStatus('')"
      />

      <template v-else>
        <div class="experience-list">
          <article
            v-for="item in items"
            :key="item.id"
            class="experience-card"
          >
            <div class="card-main">
              <div class="card-top">
                <h3 class="card-title">
                  <router-link :to="detailLink(item)" class="card-title-link">
                    {{ item.title || '未命名投稿' }}
                  </router-link>
                </h3>
                <span
                  class="status-badge"
                  :class="`status-${item.status || 'pending'}`"
                  :title="`投稿状态：${statusLabel(item.status)}`"
                  :aria-label="`投稿状态：${statusLabel(item.status)}`"
                >
                  <!-- 审核中必须是「时钟」语义；BaseIcon 里没有 clock，这里内联一个同规格图标 -->
                  <svg
                    v-if="!item.status || item.status === 'pending'"
                    class="status-icon"
                    width="13"
                    height="13"
                    viewBox="0 0 24 24"
                    fill="none"
                    stroke="currentColor"
                    stroke-width="1.8"
                    stroke-linecap="round"
                    stroke-linejoin="round"
                    aria-hidden="true"
                    focusable="false"
                  >
                    <circle cx="12" cy="12" r="9" />
                    <path d="M12 7v5l3 2" />
                  </svg>
                  <BaseIcon v-else :name="statusMeta(item.status).icon || 'info'" :size="13" class="status-icon" />
                  <span>{{ statusLabel(item.status) }}</span>
                </span>
              </div>

              <p v-if="statusMeta(item.status).hint" class="status-hint">
                {{ statusMeta(item.status).hint }}
              </p>

              <div class="meta-row">
                <span class="meta-item">{{ item.company || '—' }}</span>
                <span class="meta-sep" aria-hidden="true">·</span>
                <span class="meta-item">{{ item.position || '—' }}</span>
                <span class="meta-sep" aria-hidden="true">·</span>
                <span class="meta-item">提交于 {{ item.created_at || '—' }}</span>
              </div>

              <div class="card-stats">
                <span class="stat-item"><BaseIcon name="eye" :size="14" class="stat-icon" /> 阅读 {{ num(item.view_count) }}</span>
                <span class="stat-sep" aria-hidden="true">·</span>
                <span class="stat-item"><BaseIcon name="thumbs-up" :size="14" class="stat-icon" /> 点赞 {{ num(item.like_count) }}</span>
                <span class="stat-sep" aria-hidden="true">·</span>
                <span class="stat-item"><BaseIcon name="star" :size="14" class="stat-icon" /> 收藏 {{ num(item.collect_count) }}</span>
              </div>

              <div v-if="item.tags?.length" class="tags-row">
                <ArticleTag v-for="tag in item.tags" :key="tag" :label="tag" semantic="topic" />
              </div>
            </div>

            <div class="card-actions">
              <router-link
                v-if="item.status === 'published'"
                :to="`/experiences/${item.id}`"
                class="btn-primary"
              >查看详情</router-link>
              <router-link
                v-else
                :to="`/my/experiences/${item.id}/edit`"
                class="btn-primary"
              >继续编辑</router-link>
              <router-link
                :to="`/my/experiences/${item.id}/edit`"
                class="btn-secondary"
                :aria-label="`编辑投稿：${item.title || '未命名投稿'}`"
              >编辑</router-link>
              <button
                class="btn-danger"
                type="button"
                :disabled="deletingId === item.id"
                @click="removeExperience(item)"
              >{{ deletingId === item.id ? '删除中…' : '删除' }}</button>
            </div>
          </article>
        </div>

        <div v-if="totalPages > 1" class="pagination">
          <button class="page-btn" :disabled="page <= 1 || loading" @click="changePage(page - 1)">上一页</button>
          <span class="page-info" aria-live="polite">{{ page }} / {{ totalPages }}</span>
          <button class="page-btn" :disabled="page >= totalPages || loading" @click="changePage(page + 1)">下一页</button>
        </div>
      </template>
    </div>
  </div>
</template>

<script setup>
import { computed, onMounted, ref } from 'vue'
import BaseIcon from '../components/BaseIcon.vue'
import ArticleTag from '../components/ArticleTag.vue'
import EmptyState from '../components/EmptyState.vue'
import { getMyExperiences, deleteMyExperience } from '../api/experience'

/** 状态 tab 定义：value 为空表示「全部」（不带 status 参数） */
const STATUS_TABS = [
  { value: '', label: '全部' },
  { value: 'pending', label: '审核中' },
  { value: 'published', label: '已发布' },
  { value: 'rejected', label: '已驳回' },
  { value: 'draft', label: '草稿' }
]

/** 状态展示配置：文案 + 图标 + 卡片内小字说明 */
const STATUS_META = {
  published: { label: '已发布', icon: 'check-circle', hint: '' },
  pending: {
    label: '审核中',
    // 时钟图标在模板里内联（BaseIcon 无 clock），这里留空不回退
    icon: '',
    hint: '审核中，预计 1 个工作日内完成审核；修改后将重新进入审核'
  },
  rejected: {
    label: '已驳回',
    icon: 'alert-triangle',
    hint: '已驳回，请根据审核意见修改后重新提交'
  },
  draft: {
    label: '草稿',
    icon: 'pencil',
    hint: '草稿尚未提交，完善后可提交审核'
  }
}

const items = ref([])
const loading = ref(true)
const total = ref(0)
const page = ref(1)
const size = 20
const activeStatus = ref('')
const statusCounts = ref({})
const deletingId = ref(null)

const totalPages = computed(() => Math.max(1, Math.ceil(total.value / size)))

function statusMeta(status) {
  return STATUS_META[status] || STATUS_META.pending
}

function statusLabel(status) {
  return statusMeta(status).label
}

/** 状态 tab 计数：接口缺 key 时兜底 0 */
function countOf(status) {
  const key = status || 'all'
  const raw = statusCounts.value?.[key]
  const n = Number(raw)
  return Number.isFinite(n) ? n : 0
}

/** 数字缺失时显示 — ，避免出现 undefined / NaN */
function num(value) {
  if (value === null || value === undefined || value === '') return '—'
  const n = Number(value)
  return Number.isFinite(n) ? n : '—'
}

/** 已发布才可看详情；其余状态（审核中/已驳回/草稿）去编辑页，避免 404 */
function detailLink(item) {
  return item.status === 'published'
    ? `/experiences/${item.id}`
    : `/my/experiences/${item.id}/edit`
}

async function loadData() {
  loading.value = true
  try {
    const params = { page: page.value, size }
    if (activeStatus.value) params.status = activeStatus.value
    const data = await getMyExperiences(params)
    items.value = data.items || []
    total.value = data.total || 0
    statusCounts.value = data.status_counts || {}
  } finally {
    loading.value = false
  }
}

async function removeExperience(item) {
  if (!window.confirm(`确定删除“${item.title || '未命名投稿'}”吗？删除后无法恢复。`)) return
  deletingId.value = item.id
  try {
    await deleteMyExperience(item.id)
    await loadData()
  } catch (e) {
    window.alert(e?.message || '面经删除失败，请稍后重试')
  } finally {
    deletingId.value = null
  }
}

function switchStatus(status) {
  if (activeStatus.value === status) return
  activeStatus.value = status
  page.value = 1
  loadData()
}

function changePage(nextPage) {
  page.value = nextPage
  loadData()
}

onMounted(loadData)
</script>

<style scoped>
.my-experiences-page {
  min-height: 100vh;
  padding: 32px 0 60px;
}

/* 容器宽度统一 960 */
.main-container {
  max-width: 960px;
  margin-inline: auto;
  padding-inline: 24px;
}

/* 标题行 */
.page-head {
  display: flex;
  align-items: flex-end;
  justify-content: space-between;
  gap: 16px;
  flex-wrap: wrap;
  margin-bottom: 24px;
}

.page-head-text h1 {
  margin: 0 0 6px;
  font-size: 26px;
  font-weight: 800;
  color: var(--text-primary);
  line-height: 1.3;
}

.page-head-desc {
  margin: 0;
  font-size: 13px;
  color: var(--text-muted);
}

.btn-submit-hero {
  display: inline-flex;
  align-items: center;
  justify-content: center;
  gap: 6px;
  min-height: 40px;
  padding: 0 18px;
  border-radius: var(--radius-pill);
  background: var(--accent-primary);
  color: var(--on-accent);
  font-size: 14px;
  font-weight: 600;
  text-decoration: none;
  white-space: nowrap;
  transition: background .12s;
}

.btn-submit-hero:hover {
  background: var(--accent-dark);
  color: var(--on-accent);
}

.btn-submit-hero:focus-visible {
  outline: 2px solid var(--accent-primary);
  outline-offset: 2px;
}

/* 状态筛选行 + 计数 */
.list-toolbar {
  display: flex;
  align-items: center;
  gap: 16px;
  flex-wrap: wrap;
  margin-bottom: 16px;
  border-bottom: 1px solid var(--border-default);
  padding-bottom: 10px;
}

.status-tabs {
  display: flex;
  align-items: center;
  gap: 2px;
  flex: 1 1 auto;
  overflow-x: auto;
  -webkit-overflow-scrolling: touch;
}

.status-tab {
  display: inline-flex;
  align-items: center;
  gap: 6px;
  padding: 7px 12px;
  border: none;
  border-bottom: 2px solid transparent;
  background: transparent;
  color: var(--text-muted);
  font-family: inherit;
  font-size: 13px;
  white-space: nowrap;
  cursor: pointer;
  transition: color .12s, border-color .12s;
}

.status-tab:hover {
  color: var(--text-primary);
}

/* 选中态：赭红强调色下划线 + 强调色文字（与全站筛选一致） */
.status-tab.active {
  color: var(--accent-primary);
  border-bottom-color: var(--accent-primary);
  font-weight: 600;
}

.status-tab:focus-visible {
  outline: 2px solid var(--accent-primary);
  outline-offset: 2px;
  border-radius: var(--radius-sm);
}

.status-tab-count {
  min-width: 20px;
  padding: 0 5px;
  border-radius: var(--radius-pill);
  background: var(--bg-hover);
  color: var(--text-secondary);
  font-size: 12px;
  font-weight: 600;
  font-variant-numeric: tabular-nums;
  text-align: center;
  line-height: 18px;
}

.status-tab.active .status-tab-count {
  background: var(--accent-soft);
  color: var(--accent-primary);
}

/* 计数为 0 的 tab 保留但视觉弱化 */
.status-tab.is-zero {
  color: var(--text-dim);
}

.status-tab.is-zero:not(.active) .status-tab-count {
  background: transparent;
  border: 1px solid var(--border-default);
  color: var(--text-dim);
}

.list-count {
  margin: 0 0 0 auto;
  flex: none;
  font-size: 13px;
  color: var(--text-muted);
  font-variant-numeric: tabular-nums;
}

/* 状态提示 */
.loading-state {
  padding: 64px 20px;
  text-align: center;
  color: var(--text-muted);
  font-size: 14px;
}

/* 列表 */
.experience-list {
  display: flex;
  flex-direction: column;
  gap: 12px;
}

.experience-card {
  display: flex;
  align-items: flex-start;
  justify-content: space-between;
  gap: 16px;
  padding: 18px 20px;
  border: 1px solid var(--border-default);
  border-radius: var(--radius-md);
  background: var(--bg-card);
  transition: border-color .12s, box-shadow .12s;
}

.experience-card:hover {
  border-color: var(--border-hover);
  box-shadow: var(--shadow-sm);
}

.experience-card:focus-within {
  border-color: var(--border-focus);
  box-shadow: 0 0 0 2px var(--accent-soft);
}

.card-main {
  flex: 1;
  min-width: 0;
}

.card-top {
  display: flex;
  align-items: flex-start;
  justify-content: space-between;
  gap: 12px;
  margin-bottom: 8px;
}

.card-title {
  margin: 0;
  font-size: 17px;
  font-weight: 700;
  line-height: 1.45;
  color: var(--text-primary);
  min-width: 0;
}

.card-title-link {
  color: inherit;
  text-decoration: none;
}

.card-title-link:hover {
  color: var(--accent-primary);
  text-decoration: underline;
  text-underline-offset: 3px;
}

.card-title-link:focus-visible {
  outline: 2px solid var(--accent-primary);
  outline-offset: 2px;
  border-radius: var(--radius-sm);
}

/* 状态徽章：图标 + 文案，不只靠颜色 */
.status-badge {
  display: inline-flex;
  align-items: center;
  gap: 4px;
  flex: none;
  height: 24px;
  padding: 0 8px;
  border-radius: var(--radius-pill);
  font-size: 12px;
  font-weight: 600;
  white-space: nowrap;
}

.status-icon {
  flex: none;
}

.status-published {
  background: var(--green-bg);
  color: var(--state-success);
}

.status-pending {
  background: var(--amber-bg);
  color: var(--state-warning);
}

.status-rejected {
  background: var(--red-bg);
  color: var(--state-error);
}

.status-draft {
  background: var(--bg-hover);
  color: var(--text-secondary);
}

/* 审核中 / 已驳回 的说明小字 */
.status-hint {
  margin: 0 0 8px;
  font-size: 12px;
  line-height: 1.6;
  color: var(--text-muted);
}

/* meta 行：字段之间用 · 分隔 */
.meta-row {
  display: flex;
  flex-wrap: wrap;
  align-items: center;
  gap: 6px;
  margin-bottom: 6px;
  font-size: 13px;
  color: var(--text-muted);
  font-variant-numeric: tabular-nums;
}

.meta-item {
  min-width: 0;
  overflow-wrap: anywhere;
}

.meta-sep,
.stat-sep {
  color: var(--text-dim);
}

.card-stats {
  display: flex;
  flex-wrap: wrap;
  align-items: center;
  gap: 6px;
  margin-bottom: 10px;
  font-size: 12px;
  color: var(--text-dim);
  font-variant-numeric: tabular-nums;
}

.stat-item {
  display: inline-flex;
  align-items: center;
  gap: 4px;
}

.tags-row {
  display: flex;
  flex-wrap: wrap;
  gap: 6px;
}

/* 操作区：同一行右对齐 */
.card-actions {
  display: flex;
  gap: 8px;
  align-items: center;
  justify-content: flex-end;
  flex: none;
}

.btn-primary,
.btn-secondary {
  display: inline-flex;
  align-items: center;
  justify-content: center;
  min-height: 36px;
  padding: 0 16px;
  border-radius: var(--radius-pill);
  border: 1px solid transparent;
  font-size: 13px;
  font-weight: 600;
  text-decoration: none;
  white-space: nowrap;
  transition: background .12s, border-color .12s, color .12s;
}

.btn-primary {
  background: var(--accent-primary);
  color: var(--on-accent);
}

.btn-primary:hover {
  background: var(--accent-dark);
  color: var(--on-accent);
}

.btn-secondary {
  background: var(--bg-card);
  border-color: var(--border-default);
  color: var(--text-primary);
}

.btn-danger {
  min-height: 36px;
  padding: 0 14px;
  border: 1px solid var(--state-error);
  border-radius: var(--radius-pill);
  background: transparent;
  color: var(--state-error);
  font-size: 13px;
  font-weight: 600;
  cursor: pointer;
}
.btn-danger:hover:not(:disabled) { background: var(--red-bg); }
.btn-danger:disabled { opacity: .55; cursor: wait; }

.btn-secondary:hover {
  background: var(--bg-hover);
  border-color: var(--border-hover);
  color: var(--text-primary);
}

.btn-primary:focus-visible,
.btn-secondary:focus-visible {
  outline: 2px solid var(--accent-primary);
  outline-offset: 2px;
}

/* 分页 */
.pagination {
  display: flex;
  align-items: center;
  justify-content: center;
  gap: 16px;
  margin-top: 24px;
}

.page-btn {
  min-height: 36px;
  padding: 0 18px;
  border-radius: var(--radius-pill);
  border: 1px solid var(--border-default);
  background: var(--bg-card);
  color: var(--text-secondary);
  font-family: inherit;
  font-size: 13px;
  cursor: pointer;
  transition: background .12s, border-color .12s;
}

.page-btn:hover:not(:disabled) {
  background: var(--bg-hover);
  border-color: var(--border-hover);
}

.page-btn:focus-visible {
  outline: 2px solid var(--accent-primary);
  outline-offset: 2px;
}

.page-btn:disabled {
  opacity: .5;
  cursor: not-allowed;
}

.page-info {
  font-size: 13px;
  color: var(--text-muted);
  font-variant-numeric: tabular-nums;
}

@media (max-width: 768px) {
  .experience-card {
    flex-direction: column;
    align-items: stretch;
  }

  .card-actions {
    justify-content: flex-start;
  }

  .list-count {
    margin-left: 0;
  }
}
</style>
