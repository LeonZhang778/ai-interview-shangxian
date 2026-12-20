<template>
  <div class="announcement-detail-page">
    <div class="container">
      <div class="page-header">
        <router-link to="/announcements" class="back-link"><BaseIcon name="chevron-left" :size="16" /> 返回公告列表</router-link>
      </div>

      <div v-if="loading" class="loading">
        <div class="loading-spinner"></div>
        <span>加载中…</span>
      </div>

      <div v-else-if="!announcement" class="empty-state">
        <div class="empty-icon"><EmptyIllustration type="inbox" /></div>
        <p class="empty-title">公告不存在或已下线</p>
        <router-link to="/announcements" class="btn-solid">查看全部公告</router-link>
      </div>

      <article v-else class="detail-card">
        <div class="detail-header">
          <span class="tag" :class="`type-${announcement.type}`">{{ typeLabels[announcement.type] || '通知' }}</span>
          <span v-if="announcement.is_pinned" class="pin-badge"><BaseIcon name="pin" :size="13" /> 置顶</span>
        </div>
        <h1 class="detail-title">{{ announcement.title }}</h1>
        <div class="detail-meta">
          <span>发布于 {{ formatDateTime(announcement.published_at) }}</span>
          <span v-if="announcement.updated_at && announcement.updated_at !== announcement.published_at">
            更新于 {{ formatDateTime(announcement.updated_at) }}
          </span>
        </div>
        <div class="detail-content" v-html="renderContent(announcement.content)"></div>
      </article>
    </div>
  </div>
</template>

<script setup>
import { ref, onMounted } from 'vue'
import { useRoute } from 'vue-router'
import { getAnnouncementDetail } from '../api/announcement'
import { renderExperienceContent } from '../utils/experienceContent'
import BaseIcon from '../components/BaseIcon.vue'
import EmptyIllustration from '../components/EmptyIllustration.vue'
import { formatDateTime } from '../utils/format'

const route = useRoute()
const announcement = ref(null)
const loading = ref(true)
const typeLabels = { info: '通知', update: '更新', maintenance: '维护', activity: '活动' }

// 复用面经模块的渲染器：marked + 标签/属性白名单清洗（含 on* 与 javascript: 拦截）
// 其 breaks:true 正好保留「单换行即 <br>」的既有公告排版习惯
function renderContent(text) {
  if (!text) return ''
  return renderExperienceContent(text)
}

onMounted(async () => {
  try {
    const data = await getAnnouncementDetail(route.params.id)
    announcement.value = data
  } catch (e) {
    console.error(e)
  } finally {
    loading.value = false
  }
})
</script>

<style scoped>
/* ============================================================
   公告详情 —— 与公告列表共用暖纸色板与四色标签语义
   ============================================================ */
.announcement-detail-page {
  min-height: 100vh;
  color: var(--text-primary);
  background: var(--bg);
}

.container {
  max-width: var(--container-reading);
  margin: 0 auto;
  padding: 40px 20px 72px;
}

.page-header { margin-bottom: 24px; }
.back-link {
  display: inline-flex;
  align-items: center;
  gap: 2px;
  color: var(--text-muted);
  font-size: 13px;
  text-decoration: none;
  transition: color 0.2s;
}
.back-link:hover { color: var(--accent-primary); }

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
  display: flex;
  flex-direction: column;
  align-items: center;
  gap: 10px;
}
.empty-icon { color: var(--text-dim); margin-bottom: 4px; }
.empty-title { font-size: 16px; font-weight: 600; color: var(--text-primary); margin: 0 0 8px; }

.btn-solid {
  display: inline-flex;
  align-items: center;
  justify-content: center;
  min-height: 40px;
  padding: 0 20px;
  border-radius: var(--radius-pill);
  background: var(--accent-primary);
  color: var(--on-accent);
  font-size: 14px;
  font-weight: 600;
  text-decoration: none;
  transition: background 0.15s;
}
.btn-solid:hover { background: var(--accent-dark); }

/* 详情卡片：左侧竖条取代「顶部 2px 通栏」 */
.detail-card {
  background: var(--bg-card);
  border: 1px solid var(--border-default);
  border-left: 3px solid var(--accent-primary);
  border-radius: var(--radius-lg);
  padding: 32px 36px;
}

.detail-header {
  display: flex;
  align-items: center;
  gap: 8px;
  margin-bottom: 16px;
}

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

.detail-title {
  font-family: "Noto Serif SC", "Songti SC", "STSong", serif;
  font-size: 28px;
  font-weight: 600;
  color: var(--text-primary);
  margin: 0 0 14px;
  line-height: 1.4;
  letter-spacing: -0.01em;
}

.detail-meta {
  display: flex;
  flex-wrap: wrap;
  gap: 4px 16px;
  font-size: 13px;
  color: var(--text-dim);
  padding-bottom: 20px;
  border-bottom: 1px solid var(--border-default);
  margin-bottom: 24px;
}

.detail-content {
  font-size: 15px;
  line-height: 1.85;
  color: var(--text-secondary);
  word-break: break-word;
}
.detail-content :deep(strong) {
  color: var(--text-primary);
  font-weight: 600;
}

/* ---- Markdown 渲染结果的排版层级 ---- */
.detail-content :deep(h1),
.detail-content :deep(h2),
.detail-content :deep(h3),
.detail-content :deep(h4) {
  margin: 28px 0 12px;
  color: var(--text-primary);
  font-weight: 700;
  line-height: 1.45;
}
.detail-content :deep(h1) { font-size: 22px; }
.detail-content :deep(h2) { font-size: 19px; }
.detail-content :deep(h3) { font-size: 16px; }
.detail-content :deep(h4) { font-size: 15px; }
.detail-content :deep(h1:first-child),
.detail-content :deep(h2:first-child),
.detail-content :deep(h3:first-child) { margin-top: 0; }

.detail-content :deep(p) { margin: 0 0 14px; }
.detail-content :deep(p:last-child) { margin-bottom: 0; }

.detail-content :deep(ul),
.detail-content :deep(ol) {
  margin: 0 0 14px;
  padding-left: 22px;
}
.detail-content :deep(li) { margin-bottom: 7px; }
.detail-content :deep(li::marker) { color: var(--text-muted); }

.detail-content :deep(blockquote) {
  margin: 0 0 14px;
  padding: 10px 16px;
  border-left: 3px solid var(--border-hover);
  background: var(--bg-surface);
  border-radius: 0 var(--radius-md) var(--radius-md) 0;
  color: var(--text-muted);
}

.detail-content :deep(code) {
  padding: 2px 5px;
  border-radius: 4px;
  background: var(--code-inline-bg);
  border: 1px solid var(--code-border);
  color: var(--code-text);
  font-family: var(--mono, ui-monospace, Consolas, monospace);
  font-size: 0.9em;
}

.detail-content :deep(pre) {
  margin: 0 0 14px;
  padding: 14px 16px;
  border-radius: var(--radius-md);
  background: var(--code-bg);
  border: 1px solid var(--code-border);
  overflow-x: auto;
}
.detail-content :deep(pre code) {
  padding: 0;
  border: 0;
  background: none;
  color: var(--code-text);
  font-size: 13px;
  line-height: 1.7;
}

.detail-content :deep(a) {
  color: var(--accent-primary);
  text-decoration: underline;
  text-underline-offset: 2px;
}
.detail-content :deep(a:hover) { color: var(--accent-dark); }

.detail-content :deep(hr) {
  margin: 24px 0;
  border: 0;
  border-top: 1px solid var(--border-default);
}

.detail-content :deep(table) {
  width: 100%;
  margin: 0 0 14px;
  border-collapse: collapse;
  font-size: 14px;
}
.detail-content :deep(th),
.detail-content :deep(td) {
  padding: 8px 12px;
  border: 1px solid var(--border-default);
  text-align: left;
}
.detail-content :deep(th) {
  background: var(--bg-surface);
  color: var(--text-primary);
  font-weight: 600;
}

.detail-content :deep(img) {
  max-width: 100%;
  height: auto;
  border-radius: var(--radius-md);
}

@media (max-width: 640px) {
  .container { padding: 24px 16px 56px; }
  .detail-card { padding: 20px 18px; }
  .detail-title { font-size: 22px; }
}
</style>
