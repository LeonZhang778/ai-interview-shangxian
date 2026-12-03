<template>
  <div class="dashboard">
    <div class="dash-inner">

      <!-- 页头 -->
      <header class="dash-header">
        <div>
          <h1 class="dash-title">面试记录</h1>
          <p class="dash-sub" v-if="!loading">共 {{ interviews.length }} 条</p>
        </div>
        <router-link to="/resume/upload" class="btn-new">开始新面试</router-link>
      </header>

      <!-- 游客提示 -->
      <div v-if="authStore.isGuest" class="guest-hint">
        游客模式数据临时保存，
        <router-link to="/register">注册账号</router-link>后永久保留
      </div>

      <!-- 快捷入口 -->
      <nav class="quick-nav" aria-label="快捷入口">
        <router-link to="/learning-notes" class="quick-item">
          <span class="quick-icon"><BaseIcon name="notebook" :size="18" /></span>
          <span class="quick-label">学习笔记</span>
        </router-link>
        <router-link to="/collections" class="quick-item">
          <span class="quick-icon"><BaseIcon name="star" :size="18" /></span>
          <span class="quick-label">我的收藏</span>
        </router-link>
        <router-link to="/experiences" class="quick-item">
          <span class="quick-icon"><BaseIcon name="newspaper" :size="18" /></span>
          <span class="quick-label">面经广场</span>
        </router-link>
        <router-link to="/analysis" class="quick-item">
          <span class="quick-icon"><BaseIcon name="chart" :size="18" /></span>
          <span class="quick-label">面试分析</span>
        </router-link>
      </nav>

      <!-- 加载 -->
      <div v-if="loading" class="state-loading">
        <span>加载中…</span>
      </div>

      <!-- 空状态 -->
      <div v-else-if="interviews.length === 0" class="state-empty">
        <EmptyIllustration type="clipboard" :size="80" />
        <p class="empty-title">还没有面试记录</p>
        <p class="empty-sub">上传简历，开始第一次 AI 模拟面试</p>
        <router-link to="/resume/upload" class="btn-new">开始第一次面试</router-link>
      </div>

      <!-- 面试列表 -->
      <div v-else class="interview-list">
        <article
          v-for="item in interviews"
          :key="item.interview_id"
          class="interview-card"
        >
          <div class="card-left">
            <div class="card-top">
              <span class="card-position">{{ item.target_position }}</span>
              <span :class="['card-status', item.status]">
                {{ item.status === 'completed' ? '已完成' : '进行中' }}
              </span>
            </div>
            <div class="card-meta">
              <span>{{ difficultyMap[item.difficulty] || item.difficulty }}</span>
              <span>{{ item.total_questions }} 题</span>
              <span v-if="item.overall_score" class="card-score">{{ item.overall_score }} 分</span>
              <span>{{ formatDate(item.created_at) }}</span>
            </div>
          </div>
          <div class="card-actions">
            <router-link
              v-if="item.status === 'in_progress'"
              :to="`/interview/${item.interview_id}`"
              class="btn-action btn-action--primary"
            >继续</router-link>
            <router-link
              v-else
              :to="`/interview/${item.interview_id}/report`"
              class="btn-action"
            >报告</router-link>
            <button class="btn-action btn-action--danger" @click="handleDelete(item.interview_id)">
              删除
            </button>
          </div>
        </article>
      </div>

    </div>
  </div>
</template>

<script setup>
import { ref, onMounted } from 'vue'
import { getInterviews, deleteInterview } from '../api/interview'
import { useAuthStore } from '../stores/auth'
import BaseIcon from '../components/BaseIcon.vue'
import EmptyIllustration from '../components/EmptyIllustration.vue'

const authStore = useAuthStore()
const interviews = ref([])
const loading = ref(true)
const difficultyMap = { easy: '简单', medium: '中等', hard: '困难' }

function formatDate(str) {
  if (!str) return ''
  return new Date(str).toLocaleString('zh-CN', {
    month: '2-digit', day: '2-digit',
    hour: '2-digit', minute: '2-digit'
  })
}

onMounted(async () => {
  try {
    const data = await getInterviews()
    interviews.value = data.items || []
  } catch (e) {
    console.error(e)
  } finally {
    loading.value = false
  }
})

async function handleDelete(interviewId) {
  if (!confirm('确定删除这条记录？删除后无法恢复。')) return
  try {
    await deleteInterview(interviewId)
    interviews.value = interviews.value.filter(i => i.interview_id !== interviewId)
  } catch (e) {
    alert('删除失败：' + e.message)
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
  max-width: 860px;
  margin: 0 auto;
}

/* ---- 页头 ---- */
.dash-header {
  display: flex;
  justify-content: space-between;
  align-items: flex-start;
  margin-bottom: 32px;
}

.dash-title {
  font-size: 26px;
  font-weight: 700;
  color: var(--text-primary);
  letter-spacing: -0.02em;
  font-family: Inter, sans-serif;
  margin: 0 0 4px;
}

.dash-sub {
  font-size: 13px;
  color: var(--text-muted);
  margin: 0;
}

.btn-new {
  display: inline-block;
  padding: 10px 22px;
  background: var(--accent-primary);
  color: var(--bg-base);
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
.btn-new:hover { opacity: 0.85; transform: translateY(-1px); }

/* ---- 游客提示 ---- */
.guest-hint {
  padding: 10px 14px;
  border: 1px solid var(--border-default);
  border-radius: var(--radius-md);
  font-size: 13px;
  color: var(--text-secondary);
  margin-bottom: 24px;
  background: var(--bg-hover);
}
.guest-hint a { color: var(--accent-primary); font-weight: 600; }

/* ---- 快捷入口 ---- */
.quick-nav {
  display: flex;
  gap: 8px;
  margin-bottom: 36px;
  flex-wrap: wrap;
}

.quick-item {
  display: flex;
  align-items: center;
  gap: 7px;
  padding: 8px 16px;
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

.quick-label { font-weight: 500; }

/* ---- 状态 ---- */
.state-loading {
  text-align: center;
  padding: 80px 0;
  color: var(--text-muted);
  font-size: 14px;
}

.state-empty {
  text-align: center;
  padding: 80px 0;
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

.empty-sub {
  font-size: 14px;
  color: var(--text-muted);
  margin: 0 0 20px;
}

/* ---- 面试列表 ---- */
.interview-list {
  display: flex;
  flex-direction: column;
  gap: 1px;
  border: 1px solid var(--border-default);
  border-radius: var(--radius-lg);
  overflow: hidden;
}

.interview-card {
  display: flex;
  align-items: center;
  justify-content: space-between;
  gap: 16px;
  padding: 18px 20px;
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
  flex-shrink: 0;
  font-size: 11px;
  font-weight: 600;
  padding: 2px 8px;
  border-radius: 999px;
  letter-spacing: 0.03em;
}

.card-status.completed {
  background: var(--green-bg);
  color: var(--state-success);
}

.card-status.in_progress {
  background: var(--amber-bg);
  color: var(--state-warning);
}

.card-meta {
  display: flex;
  gap: 14px;
  font-size: 12px;
  color: var(--text-muted);
  flex-wrap: wrap;
}

.card-score {
  color: var(--accent-primary);
  font-weight: 600;
}

.card-actions {
  display: flex;
  gap: 8px;
  flex-shrink: 0;
}

.btn-action {
  display: inline-block;
  padding: 6px 14px;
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
  color: var(--bg-base);
}

.btn-action--primary:hover {
  opacity: 0.85;
  background: var(--accent-primary);
  color: var(--bg-base);
}

.btn-action--danger {
  color: var(--state-error);
  border-color: transparent;
}

.btn-action--danger:hover {
  background: var(--red-bg);
  border-color: var(--state-error);
  color: var(--state-error);
}

/* ---- 响应式 ---- */
@media (max-width: 600px) {
  .dashboard { padding: 32px 16px; }
  .interview-card { flex-direction: column; align-items: flex-start; }
  .card-actions { width: 100%; justify-content: flex-end; }
  .quick-nav { gap: 6px; }
}
</style>
