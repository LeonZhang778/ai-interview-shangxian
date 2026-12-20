<template>
  <div class="announcements-page">
    <div class="container">
      <div class="page-header">
        <div class="page-heading">
          <p class="eyebrow">ANNOUNCEMENTS</p>
          <h1>公告中心</h1>
          <p class="page-sub">产品更新、维护通知与活动公告</p>
        </div>
        <router-link to="/dashboard" class="back-link"><BaseIcon name="chevron-left" :size="16" /> 返回</router-link>
      </div>

      <div v-if="loading" class="loading">
        <div class="loading-spinner"></div>
        <span>加载中…</span>
      </div>

      <div v-else-if="announcements.length === 0" class="empty-state">
        <div class="empty-icon"><EmptyIllustration type="inbox" /></div>
        <p class="empty-title">暂无公告</p>
        <p class="empty-hint">有新的产品动态时会在这里公布</p>
      </div>

      <div v-else>
        <p class="list-meta">共 {{ announcements.length }} 条</p>
        <div class="announcement-list">
          <router-link
            v-for="item in announcements"
            :key="item.id"
            :to="`/announcements/${item.id}`"
            class="announcement-card"
          >
            <div class="card-top-line"></div>
            <div class="card-inner">
              <div class="item-header">
                <span class="tag" :class="`type-${item.type}`">{{ typeLabels[item.type] || '通知' }}</span>
                <span v-if="item.is_pinned" class="pin-badge"><BaseIcon name="pin" :size="13" /> 置顶</span>
              </div>
              <h2 class="item-title">{{ item.title }}</h2>
              <p class="item-preview">{{ preview(item.content) }}</p>
              <div class="item-footer">
                <span class="item-date">{{ formatDateTime(item.published_at) }}</span>
                <span class="read-more" aria-hidden="true">查看详情 <BaseIcon name="arrow-right" :size="14" /></span>
              </div>
            </div>
          </router-link>
        </div>
      </div>
    </div>
  </div>
</template>

<script setup>
import { ref, onMounted } from 'vue'
import { getAnnouncements } from '../api/announcement'
import BaseIcon from '../components/BaseIcon.vue'
import EmptyIllustration from '../components/EmptyIllustration.vue'
import { stripMarkdown } from '../utils/text'
import { formatDateTime } from '../utils/format'

const announcements = ref([])
const loading = ref(true)
const typeLabels = { info: '通知', update: '更新', maintenance: '维护', activity: '活动' }

// 摘要交给 CSS 做两行截断，不再用 ASCII 省略号
function preview(content) {
  return stripMarkdown(content || '').replace(/\s+/g, ' ').trim()
}

onMounted(async () => {
  try {
    const data = await getAnnouncements({ page: 1, size: 50 })
    announcements.value = data.items || []
  } catch (e) {
    console.error(e)
  } finally {
    loading.value = false
  }
})
</script>

<style scoped>
/* ============================================================
   公告中心 —— 暖纸色板；卡片为真实 <a>，键盘可达
   ============================================================ */
.announcements-page {
  min-height: 100vh;
  color: var(--text-primary);
  background: var(--bg);
}

.container {
  max-width: var(--container-reading);
  margin: 0 auto;
  padding: 40px 20px 72px;
}

.page-header {
  display: flex;
  justify-content: space-between;
  align-items: flex-start;
  gap: 20px;
  margin-bottom: 28px;
}
.page-heading { min-width: 0; }
.eyebrow {
  margin: 0 0 8px;
  font-size: 11px;
  font-weight: 700;
  letter-spacing: 0.16em;
  color: var(--accent-primary);
}
.page-header h1 {
  font-family: "Noto Serif SC", "Songti SC", "STSong", serif;
  font-size: 30px;
  font-weight: 600;
  margin: 0 0 6px;
  color: var(--text-primary);
  letter-spacing: -0.01em;
}
.page-sub {
  margin: 0;
  font-size: 14px;
  color: var(--text-secondary);
}
.back-link {
  flex: none;
  color: var(--text-muted);
  font-size: 13px;
  text-decoration: none;
  transition: color 0.2s;
  padding-top: 6px;
}
.back-link:hover { color: var(--accent-primary); }

.list-meta {
  margin: 0 0 14px;
  font-size: 12px;
  color: var(--text-dim);
}

/* 加载 */
.loading {
  text-align: center;
  padding: 80px 20px;
  color: var(--text-muted);
  display: flex;
  flex-direction: column;
  align-items: center;
  gap: 16px;
}
.loading-spinner {
  width: 28px; height: 28px;
  border: 2px solid var(--border-default);
  border-top-color: var(--accent-primary);
  border-radius: 50%;
  animation: spin 0.8s linear infinite;
}
@keyframes spin { to { transform: rotate(360deg); } }

/* 空状态 */
.empty-state {
  text-align: center;
  padding: 72px 20px;
  min-height: 320px;
  display: flex;
  flex-direction: column;
  justify-content: center;
  align-items: center;
  gap: 6px;
}
.empty-icon { margin-bottom: 8px; color: var(--text-dim); }
.empty-title { font-size: 16px; font-weight: 600; color: var(--text-primary); margin: 0; }
.empty-hint { font-size: 13px; color: var(--text-dim); margin: 0; }

/* 列表 */
.announcement-list {
  display: flex;
  flex-direction: column;
  gap: 14px;
}

.announcement-card {
  display: block;
  background: var(--bg-card);
  border: 1px solid var(--border-default);
  border-radius: var(--radius-lg);
  overflow: hidden;
  text-decoration: none;
  color: inherit;
  transition: border-color 0.2s, box-shadow 0.2s, transform 0.2s;
}
.announcement-card:hover {
  border-color: var(--border-hover);
  transform: translateY(-2px);
  box-shadow: var(--shadow-md);
}
.announcement-card:focus-visible {
  outline: 2px solid var(--accent-primary);
  outline-offset: 3px;
}

/* 顶线常态可见，hover 加深 —— 不再「只有 hover 才出现」 */
.card-top-line {
  height: 2px;
  background: var(--accent-primary);
  opacity: 0.3;
  transition: opacity 0.2s;
}
.announcement-card:hover .card-top-line,
.announcement-card:focus-visible .card-top-line { opacity: 1; }

.card-inner { padding: 20px 24px; }

.item-header {
  display: flex;
  align-items: center;
  gap: 8px;
  margin-bottom: 10px;
}

/* 四类标签各用不同色 —— 原实现里四种全是同一个蓝 */
.tag {
  font-size: 11px;
  padding: 3px 10px;
  border-radius: var(--radius-pill);
  font-weight: 600;
  letter-spacing: 0.2px;
}
.tag.type-info { background: var(--tag-cyan-bg); color: var(--accent-cyan); }
.tag.type-update { background: var(--green-bg); color: var(--state-success); }
.tag.type-maintenance { background: var(--red-bg); color: var(--state-error); }
.tag.type-activity { background: var(--amber-bg); color: var(--state-warning); }

.pin-badge {
  display: inline-flex;
  align-items: center;
  gap: 3px;
  font-size: 11px;
  color: var(--accent-primary);
  font-weight: 600;
}
.pin-badge :deep(svg) { stroke: currentColor; }

.item-title {
  font-family: "Noto Serif SC", "Songti SC", "STSong", serif;
  font-size: 18px;
  font-weight: 600;
  margin: 0 0 8px;
  color: var(--text-primary);
  line-height: 1.45;
}

/* 两行截断取代 ASCII '...' */
.item-preview {
  font-size: 14px;
  color: var(--text-secondary);
  line-height: 1.65;
  margin: 0 0 12px;
  display: -webkit-box;
  -webkit-line-clamp: 2;
  line-clamp: 2;
  -webkit-box-orient: vertical;
  overflow: hidden;
}

.item-footer {
  display: flex;
  justify-content: space-between;
  align-items: center;
  gap: 12px;
}
.item-date { font-size: 12px; color: var(--text-dim); }
.read-more {
  display: inline-flex;
  align-items: center;
  gap: 4px;
  font-size: 13px;
  color: var(--accent-primary);
  transition: color 0.2s;
}
.announcement-card:hover .read-more { color: var(--accent-dark); }

@media (max-width: 640px) {
  .container { padding: 24px 16px 56px; }
  .card-inner { padding: 16px 18px; }
  .page-header h1 { font-size: 26px; }
  .item-title { font-size: 17px; }
}
</style>
