<template>
  <div class="experiences-page">
    <div class="main-container">
      <header class="hero-section">
        <div>
          <h1>面经广场</h1>
          <p class="hero-desc">汇集各公司各岗位真实面试经验，助你备战每一场面试</p>
        </div>
        <div class="search-box">
          <BaseIcon name="search" :size="16" class="search-icon" />
          <input
            v-model.trim="filters.q"
            type="search"
            class="search-input"
            placeholder="搜索标题、公司或岗位"
            aria-label="搜索面经"
          />
          <button
            v-if="filters.q"
            type="button"
            class="search-clear"
            aria-label="清除搜索"
            @click="filters.q = ''"
          ><BaseIcon name="x" :size="14" /></button>
        </div>
        <router-link to="/experiences/submit" class="btn-submit-hero">投稿面经</router-link>
      </header>

      <div class="filter-section">
        <div class="filter-row">
          <div class="filter-group">
            <label>公司</label>
            <div class="filter-tags">
              <ArticleTag
                label="全部公司"
                variant="filter"
                :active="!filters.company"
                clickable
                @click="filters.company = ''"
              />
              <ArticleTag
                v-for="c in filterOptions.companies"
                :key="c"
                :label="c"
                variant="filter"
                :active="filters.company === c"
                clickable
                @click="toggleFilter('company', c)"
              />
            </div>
          </div>
        </div>
        <div class="filter-row">
          <div class="filter-group">
            <label>岗位</label>
            <div class="filter-tags">
              <ArticleTag
                label="全部岗位"
                variant="filter"
                :active="!filters.position"
                clickable
                @click="filters.position = ''"
              />
              <ArticleTag
                v-for="p in filterOptions.positions"
                :key="p"
                :label="p"
                variant="filter"
                :active="filters.position === p"
                clickable
                @click="toggleFilter('position', p)"
              />
            </div>
          </div>
        </div>
        <div class="filter-row filter-row-small">
          <div class="filter-group">
            <label>级别</label>
            <div class="filter-tags">
              <ArticleTag
                label="全部"
                variant="filter"
                :active="!filters.level"
                clickable
                @click="filters.level = ''"
              />
              <ArticleTag
                v-for="l in filterOptions.levels"
                :key="l"
                :label="l"
                variant="filter"
                :active="filters.level === l"
                clickable
                @click="toggleFilter('level', l)"
              />
            </div>
          </div>
          <div class="filter-group">
            <label>轮次</label>
            <div class="filter-tags">
              <ArticleTag
                label="全部"
                variant="filter"
                :active="!filters.round"
                clickable
                @click="filters.round = ''"
              />
              <ArticleTag
                v-for="r in filterOptions.rounds"
                :key="r"
                :label="r"
                variant="filter"
                :active="filters.round === r"
                clickable
                @click="toggleFilter('round', r)"
              />
            </div>
          </div>
        </div>
      </div>

      <!-- 列表区 -->
      <div class="list-section">
        <div class="sort-row">
          <div class="sort-tabs" role="tablist" aria-label="排序方式">
            <button
              v-for="s in sortOptions"
              :key="s.value"
              type="button"
              class="sort-tab"
              role="tab"
              :aria-selected="filters.sort === s.value"
              :class="{ active: filters.sort === s.value }"
              @click="filters.sort = s.value"
            >{{ s.label }}</button>
          </div>
          <button
            v-if="hasActiveFilter"
            type="button"
            class="clear-filters"
            @click="resetFilters"
          >清除筛选</button>
          <div class="result-count" aria-live="polite">共 {{ total }} 篇面经</div>
        </div>
        <div v-if="loading && experiences.length === 0" class="loading-state">
          加载中...
        </div>
        <EmptyState
          v-else-if="experiences.length === 0 && hasActiveFilter"
          illustration="search"
          title="没有找到匹配的面经"
          :description="`没有符合「${activeFilterSummary}」的面经，换个关键词或减少筛选条件试试。`"
          primary-label="清除全部筛选"
          @primary="resetFilters"
        />
        <EmptyState
          v-else-if="experiences.length === 0"
          illustration="newspaper"
          title="还没有面经内容"
          description="面经广场还在积累中，欢迎分享你的第一场面试经历。"
          primary-label="投稿面经"
          primary-to="/experiences/submit"
        />
        <template v-else>
          <div class="experience-list">
            <article
              v-for="exp in experiences"
              :key="exp.id"
              class="experience-card"
              @click="goToDetail(exp.id)"
            >
              <div class="card-header">
                <div class="card-tags">
                  <ArticleTag :label="exp.company" semantic="company" />
                  <ArticleTag :label="exp.position" semantic="position" />
                  <ArticleTag v-if="exp.level" :label="exp.level" semantic="level" />
                  <ArticleTag v-if="exp.round" :label="exp.round" semantic="round" />
                </div>
                <h3 class="card-title">
                  <router-link :to="`/experiences/${exp.id}`" class="card-title-link" @click.stop>
                    {{ exp.title }}
                  </router-link>
                </h3>
              </div>
              <p class="card-summary" v-if="exp.summary">{{ exp.summary }}</p>
              <div class="card-footer">
                <div class="card-stats">
                  <span title="阅读"><BaseIcon name="eye" :size="14" /><span class="stat-label">阅读</span>{{ formatCount(exp.view_count) }}</span>
                  <span title="点赞"><BaseIcon name="heart" :size="14" /><span class="stat-label">点赞</span>{{ formatCount(exp.like_count) }}</span>
                  <span title="收藏"><BaseIcon name="star" :size="14" /><span class="stat-label">收藏</span>{{ formatCount(exp.collect_count) }}</span>
                </div>
                <span class="card-date">{{ exp.created_at }}</span>
                <router-link
                  :to="`/experiences/${exp.id}`"
                  class="btn-read"
                  :aria-label="`阅读全文：${exp.title}`"
                  @click.stop
                >阅读全文 <BaseIcon name="arrow-right" :size="14" /></router-link>
              </div>
            </article>
          </div>

          <!-- 分页 -->
          <div v-if="total > size" class="pagination">
            <button class="page-btn" :disabled="page <= 1 || loading" @click="goPage(page - 1)">上一页</button>
            <span class="page-info">{{ page }} / {{ totalPages }}</span>
            <button class="page-btn" :disabled="page >= totalPages || loading" @click="goPage(page + 1)">下一页</button>
          </div>
        </template>
      </div>
    </div>
  </div>
</template>

<script setup>
import { ref, reactive, computed, onMounted, watch } from 'vue'
import { useRouter, useRoute } from 'vue-router'
import BaseIcon from '../components/BaseIcon.vue'
import ArticleTag from '../components/ArticleTag.vue'
import EmptyState from '../components/EmptyState.vue'
import { getExperiences, getFilterOptions } from '../api/experience'

const router = useRouter()
const route = useRoute()

const experiences = ref([])
const loading = ref(false)
const total = ref(0)
const page = ref(1)
const size = 12

const filters = reactive({
  q: '',
  company: '',
  position: '',
  level: '',
  round: '',
  sort: 'latest'
})

const filterOptions = reactive({
  companies: [],
  positions: [],
  levels: [],
  rounds: []
})

const sortOptions = [
  { label: '最新发布', value: 'latest' },
  { label: '最多阅读', value: 'popular' },
  { label: '最多收藏', value: 'collected' }
]

const totalPages = computed(() => Math.max(1, Math.ceil(total.value / size)))

const hasActiveFilter = computed(() =>
  !!(filters.q || filters.company || filters.position || filters.level || filters.round)
)

const activeFilterSummary = computed(() =>
  [filters.q, filters.company, filters.position, filters.level, filters.round]
    .filter(Boolean).join(' / ')
)

function toggleFilter(key, value) {
  filters[key] = filters[key] === value ? '' : value
}

function resetFilters() {
  filters.q = ''
  filters.company = ''
  filters.position = ''
  filters.level = ''
  filters.round = ''
}

function formatCount(n) {
  if (!n) return '0'
  if (n >= 10000) return (n / 10000).toFixed(1) + 'w'
  if (n >= 1000) return (n / 1000).toFixed(1) + 'k'
  return n.toString()
}

function goToDetail(id) {
  router.push(`/experiences/${id}`)
}

/** 把当前筛选状态写进 URL，刷新/分享/后退都能复现同一屏结果 */
function syncQuery() {
  const query = {}
  for (const key of ['q', 'company', 'position', 'level', 'round', 'sort']) {
    if (filters[key] && !(key === 'sort' && filters[key] === 'latest')) query[key] = filters[key]
  }
  if (page.value > 1) query.page = String(page.value)
  router.replace({ query }).catch(() => {})
}

function readQuery() {
  const q = route.query
  filters.q = typeof q.q === 'string' ? q.q : ''
  filters.company = typeof q.company === 'string' ? q.company : ''
  filters.position = typeof q.position === 'string' ? q.position : ''
  filters.level = typeof q.level === 'string' ? q.level : ''
  filters.round = typeof q.round === 'string' ? q.round : ''
  filters.sort = typeof q.sort === 'string' ? q.sort : 'latest'
  page.value = Number(q.page) > 0 ? Number(q.page) : 1
}

async function fetchExperiences() {
  loading.value = true
  try {
    const params = { page: page.value, size }
    if (filters.company) params.company = filters.company
    if (filters.position) params.position = filters.position
    if (filters.level) params.level = filters.level
    if (filters.round) params.round = filters.round
    if (filters.q) params.q = filters.q
    if (filters.sort) params.sort = filters.sort

    const data = await getExperiences(params)
    experiences.value = data.items || []
    total.value = data.total || 0
  } catch (e) {
    console.error('加载面经列表失败:', e)
    experiences.value = []
    total.value = 0
  } finally {
    loading.value = false
  }
}

function goPage(next) {
  if (next < 1 || next > totalPages.value) return
  page.value = next
  syncQuery()
  fetchExperiences()
  window.scrollTo({ top: 0, behavior: 'smooth' })
}

async function fetchFilters() {
  try {
    const data = await getFilterOptions()
    filterOptions.companies = data.companies || []
    filterOptions.positions = data.positions || []
    filterOptions.levels = data.levels || []
    filterOptions.rounds = data.rounds || []
  } catch (e) {
    console.error('加载筛选选项失败:', e)
    // 后端不可用时的兜底选项
    filterOptions.companies = ['字节跳动', '腾讯', '阿里巴巴', '美团', '百度', '京东', '快手', '小红书', '华为']
    filterOptions.positions = ['后端开发', '前端开发', '算法工程师', '测试开发', '产品经理']
    filterOptions.levels = ['校招', '1-3年', '3-5年', '5年以上']
    filterOptions.rounds = ['一面', '二面', '三面', 'HR 面', '综合']
  }
}

// 筛选变化统一走「回到第 1 页 + 重新请求」，搜索输入做防抖
let debounceTimer = null
watch(() => ({ ...filters }), (next, prev) => {
  const queryChanged = ['q', 'company', 'position', 'level', 'round', 'sort']
    .some(k => next[k] !== prev[k])
  if (!queryChanged) return
  clearTimeout(debounceTimer)
  debounceTimer = setTimeout(() => {
    page.value = 1
    syncQuery()
    fetchExperiences()
  }, next.q !== prev.q ? 300 : 0)
}, { deep: true })

onMounted(async () => {
  readQuery()
  await fetchFilters()
  await fetchExperiences()
})
</script>

<style scoped>
.experiences-page {
  min-height: 100vh;
}

.main-container {
  max-width: 1800px;
  margin: 0 auto;
  padding: 28px clamp(20px, 4vw, 72px) 48px;
}

.hero-section {
  display: flex;
  align-items: center;
  gap: 16px;
  margin-bottom: 20px;
}

.hero-section h1 {
  font-size: 28px;
  line-height: 1.35;
  font-weight: 800;
  margin: 0 0 6px;
  color: var(--text-primary);
}

.hero-desc {
  font-size: 14px;
  color: var(--text-muted);
  margin: 0;
}

.btn-submit-hero {
  padding: 0 20px;
  line-height: 40px;
  white-space: nowrap;
  border-radius: var(--radius-md);
  font-size: 14px;
  font-weight: 600;
  background: var(--accent-primary);
  color: var(--on-accent);
  text-decoration: none;
  box-shadow: var(--shadow-sm);
}

.btn-submit-hero:hover { background: var(--accent-dark); }

.filter-section {
  background: var(--bg-card);
  border: 1px solid var(--border-default);
  border-radius: var(--radius-md);
  padding: 16px 20px;
}

.search-box {
  position: relative;
  display: flex;
  align-items: center;
  flex: 1 1 240px;
  max-width: 380px;
  margin-left: auto;
  min-width: 0;
}

.search-icon {
  position: absolute;
  left: 12px;
  color: var(--text-muted);
  pointer-events: none;
}

.search-input {
  width: 100%;
  height: 40px;
  padding: 0 36px 0 34px;
  border: 1px solid var(--border-default);
  border-radius: var(--radius-md);
  background: var(--bg-input);
  color: var(--text-primary);
  font-size: 14px;
  outline: none;
  transition: border-color .12s, box-shadow .12s;
}

.search-input:focus {
  border-color: var(--border-focus);
  box-shadow: 0 0 0 2px var(--accent-soft);
}

/* 去掉 Chrome 自带的 search 清除按钮，用自定义的（带无障碍标签） */
.search-input::-webkit-search-cancel-button { display: none; }

.search-clear {
  position: absolute;
  right: 8px;
  display: inline-flex;
  align-items: center;
  justify-content: center;
  width: 24px;
  height: 24px;
  border: none;
  border-radius: var(--radius-sm);
  background: transparent;
  color: var(--text-muted);
  cursor: pointer;
}

.search-clear:hover {
  background: var(--bg-hover);
  color: var(--text-primary);
}

.result-count {
  margin-left: auto;
  font-size: 13px;
  color: var(--text-muted);
  font-variant-numeric: tabular-nums;
  white-space: nowrap;
}

.filter-row {
  margin-bottom: 10px;
  display: flex;
  gap: 20px;
}
.filter-row:last-child { margin-bottom: 0; }
.filter-row-small { flex-wrap: wrap; }

.filter-group {
  min-width: 0;
  display: flex;
  align-items: flex-start;
  gap: 10px;
}
.filter-group label {
  font-size: 14px;
  font-weight: 600;
  color: var(--text-secondary);
  white-space: nowrap;
  padding-top: 7px;
  min-width: 36px;
}

.filter-tags {
  display: flex;
  flex-wrap: wrap;
  gap: 8px;
}

.filter-tags :deep(.tag-item),
.card-tags :deep(.tag-item) {
  max-width: 100%;
  height: auto;
  min-height: 24px;
  line-height: 1.4;
  white-space: normal;
  overflow-wrap: anywhere;
}

.filter-tags :deep(.tag-interactive) { min-height: 32px; }
.filter-tags :deep([aria-pressed="true"]) {
  color: var(--on-accent);
  background: var(--accent-primary);
  border-color: var(--accent-primary);
}

.sort-row {
  display: flex;
  align-items: center;
  flex-wrap: wrap;
  gap: 10px;
  margin: 18px 0 14px;
}

.sort-tabs { display: flex; gap: 4px; }

.sort-tab {
  padding: 6px 14px;
  font-size: 13px;
  font-family: inherit;
  background: transparent;
  border: none;
  border-bottom: 2px solid transparent;
  color: var(--text-muted);
  cursor: pointer;
  transition: color .12s, border-color .12s;
}

.sort-tab:hover { color: var(--text-primary); }

.sort-tab.active {
  color: var(--accent-primary);
  border-bottom-color: var(--accent-primary);
  font-weight: 600;
}

.sort-tab:focus-visible {
  outline: 2px solid var(--accent-soft);
  outline-offset: 2px;
}

.clear-filters {
  padding: 6px 12px;
  font-size: 13px;
  font-family: inherit;
  background: transparent;
  border: 1px solid var(--border-default);
  border-radius: var(--radius-pill);
  color: var(--text-muted);
  cursor: pointer;
}

.clear-filters:hover {
  border-color: var(--border-hover);
  color: var(--text-primary);
  background: var(--bg-hover);
}

/* 列表区 */
.experience-list {
  display: grid;
  grid-template-columns: repeat(3, minmax(0, 1fr));
  gap: 18px;
}
.experience-card {
  display: flex;
  flex-direction: column;
  overflow-wrap: anywhere;
  background: var(--bg-card);
  border: 1px solid var(--border-default);
  border-radius: var(--radius-md);
  padding: 20px;
  cursor: pointer;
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

.card-header { margin-bottom: 10px; }

.card-title {
  font-size: 17px;
  font-weight: 700;
  color: var(--text-primary);
  margin: 12px 0 0;
  line-height: 1.45;
}

/* 标题本身即入口：不用整卡点击当唯一交互 */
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
  outline: 2px solid var(--accent-soft);
  outline-offset: 2px;
  border-radius: var(--radius-sm);
}

.card-tags { display: flex; flex-wrap: wrap; gap: 6px; }

.card-summary {
  font-size: 14px;
  color: var(--text-muted);
  line-height: 1.65;
  margin: 0 0 12px;
  display: -webkit-box;
  -webkit-line-clamp: 2;
  -webkit-box-orient: vertical;
  overflow: hidden;
}

.card-footer {
  display: flex;
  align-items: center;
  flex-wrap: wrap;
  gap: 8px 14px;
  margin-top: auto;
  border-top: 1px solid var(--border-default);
  padding-top: 12px;
  font-size: 12px;
  color: var(--text-muted);
  font-variant-numeric: tabular-nums;
}

.card-stats {
  display: flex;
  gap: 12px;
}

.card-stats > span, .btn-read {
  display: inline-flex;
  align-items: center;
  gap: 4px;
}

.stat-label {
  position: absolute;
  width: 1px;
  height: 1px;
  overflow: hidden;
  clip-path: inset(50%);
}

.btn-read {
  margin-left: auto;
  font-size: 13px;
  font-weight: 600;
  color: var(--accent-primary);
  text-decoration: none;
}

.btn-read:hover { text-decoration: underline; }

.btn-read:focus-visible {
  outline: 2px solid var(--accent-soft);
  outline-offset: 2px;
}

.loading-state {
  text-align: center;
  padding: 60px 20px;
  color: var(--text-muted);
  font-size: 15px;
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
  padding: 8px 18px;
  border-radius: var(--radius-md);
  border: 1px solid var(--border-default);
  background: var(--bg-card);
  color: var(--text-secondary);
  font-size: 13px;
  font-family: inherit;
  cursor: pointer;
  transition: border-color .12s, background .12s;
}

.page-btn:hover:not(:disabled) {
  border-color: var(--border-hover);
  background: var(--bg-hover);
}

.page-btn:disabled {
  opacity: 0.45;
  cursor: not-allowed;
}

.page-info {
  font-size: 13px;
  color: var(--text-muted);
  font-variant-numeric: tabular-nums;
}

@media (min-width: 1680px) {
  .experience-list { grid-template-columns: repeat(4, minmax(0, 1fr)); }
}

@media (max-width: 1150px) {
  .experience-list { grid-template-columns: repeat(2, minmax(0, 1fr)); }
}

@media (max-width: 820px) {
  .main-container { padding: 20px 16px 32px; }
  .hero-section { flex-wrap: wrap; gap: 14px; margin-bottom: 14px; }
  .hero-section h1 { font-size: 24px; margin: 0; }
  .hero-desc { display: none; }
  .btn-submit-hero { margin-left: auto; }
  .search-box { order: 1; flex-basis: 100%; max-width: none; }
  .filter-section { padding: 14px; }
  .filter-tags { gap: 6px; }
  .filter-tags :deep(.tag-interactive) { padding: 0 10px; }
  .filter-row-small { gap: 10px; }
  .sort-tab { padding: 6px 8px; }
  .experience-list { gap: 14px; }
  .experience-card { padding: 16px; }
  .card-title { font-size: 16px; }
}

@media (max-width: 740px) {
  .experience-list { grid-template-columns: minmax(0, 1fr); }
  .filter-row { gap: 6px; margin-bottom: 6px; }
  .filter-group { width: 100%; gap: 6px; }
  .filter-group label { min-width: 30px; }
  .filter-tags {
    flex-wrap: nowrap;
    min-width: 0;
    overflow-x: auto;
    scrollbar-width: thin;
    padding: 2px;
  }
  .filter-tags :deep(.tag-item) {
    flex-shrink: 0;
    max-width: none;
    white-space: nowrap;
  }
  .clear-filters { order: 1; }
  .card-footer { column-gap: 8px; }
  .card-stats { gap: 8px; }
  .btn-read { margin-right: 22px; }
}

@media (max-width: 389px) {
  .card-date { order: -1; flex-basis: 100%; }
}
</style>
