<template>
  <div class="detail-page">
    <div v-if="loading" class="loading-state">加载中...</div>
    <div v-else-if="!experience" class="empty-wrap">
      <EmptyState
        illustration="newspaper"
        title="面经不存在或已被删除"
        description="这篇面经可能已被作者删除，或还没有通过审核。"
        primary-label="返回面经广场"
        primary-to="/experiences"
      />
    </div>
    <template v-else>
      <!-- 面包屑 -->
      <div class="breadcrumb-bar">
        <div class="breadcrumb-content">
          <router-link to="/experiences">面经广场</router-link>
          <span class="sep">/</span>
          <span>{{ experience.company }}</span>
          <span class="sep">/</span>
          <span>{{ experience.position }}</span>
        </div>
      </div>

      <!-- 文章头部 -->
      <div class="article-header">
        <h1>{{ experience.title }}</h1>
        <div class="meta-row">
          <span class="author">{{ experience.author_name }}</span>
          <span class="dot">·</span>
          <span class="date">{{ experience.created_at }}</span>
          <span class="dot">·</span>
          <span class="views"><BaseIcon name="eye" :size="13" /> 阅读 {{ formatCount(experience.view_count) }}</span>
          <span class="dot">·</span>
          <span class="likes"><BaseIcon name="heart" :size="13" /> 点赞 {{ formatCount(experience.like_count) }}</span>
          <span class="dot">·</span>
          <span class="collects"><BaseIcon name="star" :size="13" /> 收藏 {{ formatCount(experience.collect_count) }}</span>
        </div>
        <div class="tags-row">
          <ArticleTag :label="experience.company" semantic="company" />
          <ArticleTag :label="experience.position" semantic="position" />
          <ArticleTag v-if="experience.level" :label="experience.level" semantic="level" />
          <ArticleTag v-if="experience.round" :label="experience.round" semantic="round" />
          <!-- 话题标签：已由后端去重并剔除与上面字段重复的项，可能为空 -->
          <ArticleTag v-for="tag in experience.tags" :key="tag" :label="tag" semantic="topic" />
        </div>
      </div>

      <!-- 文章内容 -->
      <div class="article-body-wrapper">
        <div class="article-body" v-html="renderedContent"></div>
      </div>

      <!-- 互动操作条：与正文、评论区明确分区 -->
      <div class="action-bar">
        <button
          class="action-btn interact-btn"
          :class="{ liked }"
          :aria-pressed="liked"
          @click="handleLike"
        >
          <span class="icon"><BaseIcon :name="liked ? 'heart-fill' : 'heart'" :size="16" /></span>
          <span>{{ liked ? '已点赞' : '点赞' }} {{ experience.like_count }}</span>
        </button>
        <button
          class="action-btn interact-btn"
          :class="{ collected }"
          :aria-pressed="collected"
          @click="handleCollect"
        >
          <span class="icon"><BaseIcon :name="collected ? 'star-fill' : 'star'" :size="16" /></span>
          <span>{{ collected ? '已收藏' : '收藏' }} {{ experience.collect_count }}</span>
        </button>
        <button class="action-btn" @click="copyArticle">
          <span class="icon"><BaseIcon name="clipboard" :size="16" /></span>
          <span>{{ copyStatus === 'done' ? '已复制' : copyStatus === 'fail' ? '复制失败' : '复制文章' }}</span>
        </button>
      </div>

      <!-- 评论区 -->
      <div class="comment-section">
        <div class="comment-section-head">
          <h2 class="comment-title">评论 ({{ commentTotal }})</h2>
        </div>

        <!-- 评论输入框 -->
        <div class="comment-input-box">
          <textarea
            v-model="commentContent"
            placeholder="写下你的评论..."
            rows="3"
            maxlength="1000"
            :aria-describedby="'comment-limit'"
          ></textarea>
          <div class="comment-input-actions">
            <span id="comment-limit" class="char-count" :class="{ 'near-limit': commentContent.length > 800 }">
              {{ commentContent.length }}/1000
            </span>
            <button
              class="btn-primary btn-sm"
              :disabled="!commentContent.trim() || commentSubmitting"
              :title="!commentContent.trim() ? '输入评论内容后可发表' : ''"
              @click="submitComment(null)"
            >
              {{ commentSubmitting ? '发送中...' : '发表评论' }}
            </button>
          </div>
        </div>

        <!-- 评论列表 -->
        <div v-if="comments.length === 0" class="comment-empty">暂无评论，快来抢沙发吧</div>

        <div v-for="(c, index) in comments" :key="c.id" class="comment-item">
          <div class="comment-header">
            <img v-if="c.user.avatar" :src="c.user.avatar" class="comment-avatar-img" alt="" />
            <span v-else class="comment-avatar">{{ (c.user.first_name || '?')[0] }}</span>
            <span class="comment-name">{{ c.user.first_name || '匿名用户' }}</span>
            <span class="comment-floor" :aria-label="`第 ${index + 1} 条评论`">#{{ index + 1 }}</span>
            <span class="comment-time">{{ formatTime(c.created_at) }}</span>
            <button
              v-if="Number(authStore.userId) === c.user.id"
              class="comment-delete"
              @click="handleDeleteComment(c.id)"
            >删除</button>
          </div>
          <div class="comment-body">{{ c.content }}</div>
          <div class="comment-footer">
            <button class="reply-btn" @click="replyTo = replyTo === c.id ? null : c.id">
              {{ replyTo === c.id ? '取消回复' : '回复' }}
            </button>
          </div>

          <!-- 回复输入框 -->
          <div v-if="replyTo === c.id" class="reply-input-box">
            <textarea v-model="replyContent" placeholder="回复..." rows="2" maxlength="500"></textarea>
            <button
              class="btn-primary btn-sm"
              :disabled="!replyContent.trim() || commentSubmitting"
              @click="submitReply(c.id)"
            >回复</button>
          </div>

          <!-- 子回复：一层缩进 + 引用被回复人 -->
          <div v-for="r in c.replies" :key="r.id" class="comment-item reply-item">
            <div class="comment-header">
              <img v-if="r.user.avatar" :src="r.user.avatar" class="comment-avatar-img small" alt="" />
              <span v-else class="comment-avatar small">{{ (r.user.first_name || '?')[0] }}</span>
              <span class="comment-name">{{ r.user.first_name || '匿名用户' }}</span>
              <span class="reply-to">回复 {{ c.user.first_name || '匿名用户' }}</span>
              <span class="comment-time">{{ formatTime(r.created_at) }}</span>
              <button
                v-if="Number(authStore.userId) === r.user.id"
                class="comment-delete"
                @click="handleDeleteComment(r.id)"
              >删除</button>
            </div>
            <div class="comment-body">{{ r.content }}</div>
          </div>
        </div>

        <!-- 加载更多 -->
        <div v-if="comments.length < commentTotal" class="comment-load-more">
          <button class="btn-sm" @click="loadComments(commentPage + 1)">加载更多评论</button>
        </div>
      </div>

      <!-- AI 模拟面试入口：补上「与这篇面经的关联」信息 -->
      <div class="cta-section">
        <div class="cta-content">
          <h3>基于这篇面经，AI 为你模拟面试</h3>
          <p class="cta-match">
            关联本篇：{{ experience.title }} ·
            {{ experience.company }}·{{ experience.position }}{{ experience.level ? ' · ' + experience.level : '' }} ·
            从本文的题目中抽取 <strong>{{ practiceCount }}</strong> 题
          </p>
          <div class="practice-options">
            <label class="practice-label" for="practice-count">题量：</label>
            <select id="practice-count" v-model="practiceCount" class="practice-select">
              <option :value="3">3 题</option>
              <option :value="5">5 题</option>
              <option :value="8">8 题</option>
              <option :value="10">10 题</option>
            </select>
            <button class="cta-btn" :disabled="practiceLoading" @click="handlePractice">
              {{ practiceLoading ? '生成中...' : '用这篇面经开始模拟面试' }}
            </button>
          </div>
        </div>
      </div>

      <!-- 相关面经 -->
      <div v-if="experience.related && experience.related.length > 0" class="related-section">
        <div class="related-head">
          <h2>相关面经推荐</h2>
          <span class="related-count">共 {{ experience.related_total || experience.related.length }} 条</span>
        </div>
        <div class="related-list">
          <div
            v-for="item in experience.related"
            :key="item.id"
            class="related-card"
            @click="goToDetail(item.id)"
          >
            <h4>
              <router-link :to="`/experiences/${item.id}`" class="related-link" @click.stop>
                {{ item.title }}
              </router-link>
            </h4>
            <div class="related-tags">
              <ArticleTag :label="item.company" semantic="company" />
              <ArticleTag :label="item.position" semantic="position" />
            </div>
            <div class="related-stats">
              <span><BaseIcon name="eye" :size="13" /> 阅读 {{ item.view_count }}</span>
              <span>{{ item.created_at }}</span>
            </div>
          </div>
        </div>
      </div>
    </template>
  </div>
</template>

<script setup>
import { ref, computed, onMounted, watch } from 'vue'
import { useRoute, useRouter } from 'vue-router'
import EmptyState from '../components/EmptyState.vue'
import ArticleTag from '../components/ArticleTag.vue'
import { getExperienceDetail, likeExperience, collectExperience, getInteractionStatus, getComments, createComment, deleteComment } from '../api/experience'
import { startPractice } from '../api/interview'
import { useAuthStore } from '../stores/auth'
import BaseIcon from '../components/BaseIcon.vue'
import { renderExperienceContent } from '../utils/experienceContent'
import { formatDateTime } from '../utils/format'

const route = useRoute()
const router = useRouter()
const authStore = useAuthStore()

const experience = ref(null)
const loading = ref(true)
const liked = ref(false)
const collected = ref(false)

const practiceCount = ref(5)
const practiceLoading = ref(false)
const copyStatus = ref('idle')

/** 大数字缩写，与列表页保持同一套口径 */
function formatCount(n) {
  if (!n) return '0'
  if (n >= 10000) return (n / 10000).toFixed(1) + 'w'
  if (n >= 1000) return (n / 1000).toFixed(1) + 'k'
  return String(n)
}

async function copyArticle() {
  if (!experience.value?.content) return
  try {
    await navigator.clipboard.writeText(experience.value.content)
    copyStatus.value = 'done'
    setTimeout(() => { copyStatus.value = 'idle' }, 2000)
  } catch {
    // fallback: create textarea
    const ta = document.createElement('textarea')
    ta.value = experience.value.content
    document.body.appendChild(ta)
    ta.select()
    document.execCommand('copy')
    document.body.removeChild(ta)
    copyStatus.value = 'done'
    setTimeout(() => { copyStatus.value = 'idle' }, 2000)
  }
}

const comments = ref([])
const commentTotal = ref(0)
const commentPage = ref(1)
const commentContent = ref('')
const commentSubmitting = ref(false)
const replyTo = ref(null)
const replyContent = ref('')

const renderedContent = computed(() => {
  if (!experience.value?.content) return ''
  return renderExperienceContent(experience.value.content)
})

async function fetchDetail() {
  loading.value = true
  try {
    const id = route.params.id
    const data = await getExperienceDetail(id)
    experience.value = data
    await Promise.all([loadInteractionStatus(), loadComments(1)])
  } catch (e) {
    console.error('加载面经详情失败:', e)
    experience.value = null
  } finally {
    loading.value = false
  }
}

async function loadInteractionStatus() {
  if (!authStore.token) return
  try {
    const data = await getInteractionStatus(experience.value.id)
    liked.value = data.liked
    collected.value = data.collected
  } catch (e) { /* ignore */ }
}

async function loadComments(page) {
  try {
    const data = await getComments(experience.value.id, { page, size: 20 })
    if (page === 1) {
      comments.value = data.items
    } else {
      comments.value = [...comments.value, ...data.items]
    }
    commentTotal.value = data.total
    commentPage.value = page
  } catch (e) { console.error(e) }
}

async function handleLike() {
  if (!authStore.token) { router.push('/login'); return }
  try {
    const data = await likeExperience(experience.value.id)
    liked.value = data.liked
    experience.value.like_count = data.like_count
  } catch (e) {
    console.error('点赞失败:', e)
  }
}

async function handleCollect() {
  if (!authStore.token) { router.push('/login'); return }
  try {
    const data = await collectExperience(experience.value.id)
    collected.value = data.collected
    experience.value.collect_count = data.collect_count
  } catch (e) {
    console.error('收藏失败:', e)
  }
}

async function submitComment(parentId) {
  if (!authStore.token) { router.push('/login'); return }
  const content = parentId ? replyContent.value : commentContent.value
  if (!content.trim()) return
  commentSubmitting.value = true
  try {
    const newComment = await createComment(experience.value.id, { content: content.trim(), parent_id: parentId || null })
    if (parentId) {
      const parent = comments.value.find(c => c.id === parentId)
      if (parent) { if (!parent.replies) parent.replies = []; parent.replies.push(newComment) }
      replyContent.value = ''
      replyTo.value = null
    } else {
      comments.value.unshift({ ...newComment, replies: newComment.replies || [] })
      commentContent.value = ''
    }
    commentTotal.value++
  } catch (e) {
    alert('评论失败: ' + e.message)
  } finally {
    commentSubmitting.value = false
  }
}

async function submitReply(parentId) {
  await submitComment(parentId)
}

async function handleDeleteComment(commentId) {
  if (!confirm('确定删除这条评论？')) return
  try {
    await deleteComment(commentId)
    // Remove from list
    comments.value = comments.value.filter(c => {
      if (c.id === commentId) return false
      c.replies = (Array.isArray(c.replies) ? c.replies : []).filter(r => r.id !== commentId)
      return true
    })
    commentTotal.value--
  } catch (e) {
    alert('删除失败: ' + e.message)
  }
}

async function handlePractice() {
  if (!authStore.token) { router.push('/login'); return }
  practiceLoading.value = true
  try {
    const data = await startPractice(experience.value.id, practiceCount.value)
    router.push(`/interview/${data.interview_id}`)
  } catch (e) {
    alert('创建模拟面试失败: ' + e.message)
  } finally {
    practiceLoading.value = false
  }
}

function formatTime(str) {
  // 统一到 YYYY-MM-DD HH:mm，避免出现「12/12 20:56」这种缺年份的写法
  return formatDateTime(str)
}

function goToDetail(id) {
  router.push(`/experiences/${id}`)
}

watch(() => route.params.id, (newId) => {
  if (newId) fetchDetail()
})

onMounted(() => {
  fetchDetail()
})
</script>

<style scoped>
.detail-page {
  min-height: 100vh;
  padding-bottom: 40px;
}
.loading-state, .empty-state { text-align: center; padding: 80px 20px; color: var(--text-dim); font-size: 15px; }

.breadcrumb-bar {
  background: var(--bg-surface);
  border-bottom: 1px solid var(--border-default);
  padding: 12px 0;
}
.breadcrumb-content { max-width: 800px; margin: 0 auto; padding: 0 20px; font-size: 13px; color: var(--text-muted); }
.breadcrumb-content a { color: var(--accent-primary); text-decoration: none; }
.breadcrumb-content a:hover { text-decoration: underline; }
.sep { margin: 0 8px; color: var(--text-dim); }

.article-header {
  max-width: 800px; margin: 0 auto; padding: 32px 24px 24px;
  background: var(--bg-card); border: 1px solid var(--border-default);
  border-radius: 0 0 var(--radius-lg) var(--radius-lg);
}
.article-header h1 { font-family: "Noto Sans SC", sans-serif; font-size: 30px; font-weight: 800; color: var(--text-primary); line-height: 1.35; margin: 0 0 14px; }

/* 元信息：固定顺序 作者 · 日期 · 阅读 · 点赞 · 收藏，用分隔点而不是空格堆叠 */
.meta-row {
  display: flex; align-items: center; flex-wrap: wrap; gap: 6px;
  font-size: 13px; color: var(--text-muted); margin-bottom: 14px;
  font-variant-numeric: tabular-nums;
}
.meta-row .dot { color: var(--text-dim); }
.meta-row .views, .meta-row .likes, .meta-row .collects {
  display: inline-flex; align-items: center; gap: 3px;
}
.dot { color: var(--text-dim); }
.tags-row { display: flex; flex-wrap: wrap; gap: 8px; }

.article-body-wrapper {
  max-width: 800px; margin: 20px auto;
}

.article-body {
  padding: 28px 28px;
  background: var(--bg-card);
  border: 1px solid var(--border-default);
  border-radius: var(--radius-md);
  font-size: 16px;
  line-height: 1.8;
  color: var(--text-secondary);
  box-shadow: var(--shadow-sm);
  overflow-wrap: anywhere;
}

/* 互动操作条：独立一行 + 上分隔线，与正文/评论区明确分区 */
.action-bar {
  max-width: 800px; margin: 20px auto 28px;
  display: flex; align-items: center; gap: 8px; flex-wrap: wrap;
  padding: 16px 24px;
  background: var(--bg-card);
  border: 1px solid var(--border-default);
  border-radius: var(--radius-md);
}

.action-btn {
  display: inline-flex; align-items: center; gap: 6px;
  height: 36px; padding: 0 16px;
  border-radius: var(--radius-md);
  border: 1px solid var(--border-default);
  background: var(--bg-card);
  font-size: 14px; color: var(--text-secondary);
  font-family: inherit;
  cursor: pointer;
  transition: border-color .12s, background .12s, color .12s;
  font-variant-numeric: tabular-nums;
}

.action-btn:hover { border-color: var(--border-hover); background: var(--bg-hover); }

.action-btn:focus-visible {
  outline: 2px solid var(--accent-soft);
  outline-offset: 2px;
}

/* 「复制文章」推到最右，不再单独浮在正文上方 */
.action-bar .action-btn:last-child { margin-left: auto; }

/* 激活态：底色 + 深字，天然满足对比度，不靠颜色单一维度区分 */
.interact-btn.liked {
  background: var(--red-bg);
  border-color: color-mix(in srgb, var(--state-error) 30%, transparent);
  color: var(--state-error);
}

.interact-btn.collected {
  background: var(--amber-bg);
  border-color: color-mix(in srgb, var(--state-warning) 30%, transparent);
  color: var(--state-warning);
}

.icon { display: inline-flex; align-items: center; }

.cta-section { max-width: 800px; margin: 0 auto 24px; padding: 0 24px; }
.cta-content {
  background: var(--bg-surface);
  border: 1px solid var(--border-default);
  border-radius: var(--radius-md); padding: 32px; text-align: center; color: var(--text-primary);
}
.cta-content h3 { font-family: "Noto Sans SC", sans-serif; font-size: 20px; font-weight: 700; margin: 0 0 8px; color: var(--text-primary); }

/* 匹配信息行：说明这次面试和当前面经的关系 */
.cta-match {
  font-size: 13px; color: var(--text-muted); margin: 0 0 20px; line-height: 1.7;
}
.cta-match strong { color: var(--text-primary); font-weight: 700; }

.practice-options { display: flex; align-items: center; justify-content: center; gap: 10px; flex-wrap: wrap; }
.practice-label { font-size: 14px; color: var(--text-secondary); font-weight: 600; }
.practice-select {
  height: 40px; padding: 0 12px; border-radius: var(--radius-md);
  background: var(--bg-card); color: var(--text-primary);
  border: 1px solid var(--border-default); font-size: 14px;
  cursor: pointer;
}
.practice-select:focus { outline: none; border-color: var(--border-focus); box-shadow: 0 0 0 2px var(--accent-soft); }
.cta-btn {
  display: inline-block; height: 40px; padding: 0 24px; border-radius: var(--radius-md);
  background: var(--accent-primary); color: var(--on-accent);
  font-size: 14px; font-weight: 700; text-decoration: none; border: none; cursor: pointer;
  transition: background .12s;
}
.cta-btn:hover { background: var(--accent-dark); box-shadow: var(--shadow-sm); }
.cta-btn:disabled { opacity: 0.6; cursor: not-allowed; }

/* 相关面经：标题行带计数 */
.related-section { max-width: 800px; margin: 0 auto; padding: 0 24px; }
.related-head {
  display: flex; align-items: baseline; justify-content: space-between;
  gap: 12px; margin: 0 0 16px;
}
.related-head h2 { font-family: "Noto Sans SC", sans-serif; font-size: 18px; font-weight: 700; color: var(--text-primary); margin: 0; }
.related-count { font-size: 13px; color: var(--text-muted); font-variant-numeric: tabular-nums; }

.related-list { display: flex; flex-direction: column; gap: 12px; }
.related-card {
  background: var(--bg-card); border: 1px solid var(--border-default);
  border-radius: var(--radius-md); padding: 16px; cursor: pointer;
  transition: border-color .12s, box-shadow .12s;
}
.related-card:hover { border-color: var(--border-hover); box-shadow: var(--shadow-sm); }
.related-card:focus-within { border-color: var(--border-focus); }
.related-card h4 { font-size: 15px; font-weight: 600; color: var(--text-primary); margin: 0 0 8px; line-height: 1.45; }

.related-link { color: inherit; text-decoration: none; }
.related-link:hover { color: var(--accent-primary); text-decoration: underline; text-underline-offset: 3px; }

.related-tags { display: flex; gap: 8px; margin-bottom: 8px; }
.related-stats { display: flex; gap: 16px; font-size: 12px; color: var(--text-muted); font-variant-numeric: tabular-nums; }
.related-stats span { display: inline-flex; align-items: center; gap: 3px; }

.comment-section { max-width: 800px; margin: 0 auto 24px; padding: 0 24px; }
.comment-section-head {
  display: flex; align-items: center; justify-content: space-between;
  padding-bottom: 12px; margin-bottom: 16px;
  border-bottom: 1px solid var(--border-default);
}
.comment-title { font-family: "Noto Sans SC", sans-serif; font-size: 18px; font-weight: 700; color: var(--text-primary); margin: 0; }

.comment-input-box {
  background: var(--bg-card); border: 1px solid var(--border-default);
  border-radius: var(--radius-md); padding: 16px; margin-bottom: 20px;
}
.comment-input-box textarea {
  width: 100%; border: 1px solid var(--border-default); border-radius: var(--radius-md);
  padding: 10px 12px; font-size: 14px; resize: vertical; box-sizing: border-box;
  background: var(--bg-input); color: var(--text-primary); font-family: inherit;
}
.comment-input-box textarea::placeholder { color: var(--text-muted); }
.comment-input-box textarea:focus { outline: none; border-color: var(--border-focus); box-shadow: 0 0 0 2px var(--accent-soft); }
.comment-input-actions { display: flex; justify-content: space-between; align-items: center; margin-top: 8px; }
.char-count { font-size: 12px; color: var(--text-muted); font-variant-numeric: tabular-nums; }
/* 接近上限时变橙，满额变红，避免「只是变灰」这类信息丢失 */
.char-count.near-limit { color: var(--state-warning); font-weight: 600; }

.comment-empty { text-align: center; color: var(--text-muted); padding: 32px 0; font-size: 14px; }
.comment-item {
  background: var(--bg-card); border: 1px solid var(--border-default);
  border-radius: var(--radius-md); padding: 16px; margin-bottom: 12px;
}
.reply-item { margin-left: 40px; margin-bottom: 8px; background: var(--bg-surface); }
.comment-header { display: flex; align-items: center; gap: 8px; margin-bottom: 8px; }

.comment-avatar-img {
  width: 32px; height: 32px; border-radius: 50%; object-fit: cover; flex-shrink: 0; display: block;
}
.comment-avatar-img.small { width: 26px; height: 26px; }

.comment-avatar {
  width: 32px; height: 32px; border-radius: 50%;
  background: var(--tag-purple-bg); color: var(--accent-purple);
  display: flex; align-items: center; justify-content: center;
  font-size: 14px; font-weight: 600; flex-shrink: 0;
}
.comment-avatar.small { width: 26px; height: 26px; font-size: 12px; }
.comment-name { font-size: 14px; font-weight: 600; color: var(--text-primary); }

/* 楼层号 + 回复对象：补上社区常见互动信息 */
.comment-floor {
  font-size: 12px; color: var(--text-muted);
  background: var(--bg-hover); border-radius: var(--radius-sm);
  padding: 1px 6px; font-variant-numeric: tabular-nums;
}
.reply-to { font-size: 12px; color: var(--accent-cyan); }

.comment-time { font-size: 12px; color: var(--text-muted); margin-left: auto; font-variant-numeric: tabular-nums; }
.comment-delete { font-size: 12px; color: var(--state-error); background: none; border: none; cursor: pointer; padding: 2px 6px; border-radius: var(--radius-sm); }
.comment-delete:hover { background: var(--red-bg); }
.comment-body { font-size: 14px; color: var(--text-secondary); line-height: 1.65; margin-bottom: 8px; }
.comment-footer { display: flex; gap: 16px; }
.reply-btn {
  font-size: 12px; color: var(--text-muted); background: none; border: none;
  cursor: pointer; padding: 2px 6px; border-radius: var(--radius-sm); font-family: inherit;
}
.reply-btn:hover { color: var(--accent-primary); background: var(--bg-hover); }
.reply-input-box { margin: 8px 0 8px 40px; display: flex; gap: 8px; align-items: flex-start; }
.reply-input-box textarea {
  flex: 1; border: 1px solid var(--border-default); border-radius: var(--radius-md);
  padding: 8px 10px; font-size: 13px; resize: none;
  background: var(--bg-input); color: var(--text-primary); font-family: inherit;
}
.reply-input-box textarea:focus { outline: none; border-color: var(--border-focus); }
.reply-input-box .btn-primary { flex-shrink: 0; margin-top: 2px; }
.comment-load-more { text-align: center; padding: 12px 0; }

.btn-sm {
  padding: 6px 16px; font-size: 13px; border-radius: var(--radius-sm);
  border: 1px solid var(--border-default); background: var(--bg-card);
  color: var(--text-secondary); cursor: pointer; font-family: inherit;
}
.btn-sm:hover { border-color: var(--border-hover); background: var(--bg-hover); }
.btn-primary { background: var(--accent-primary); color: var(--on-accent); border: none; }
.btn-primary:hover:not(:disabled) { background: var(--accent-dark); box-shadow: var(--shadow-sm); }
.btn-primary:disabled { opacity: 0.5; cursor: not-allowed; }

/* 空态容器 */
.empty-wrap { max-width: 800px; margin: 40px auto; padding: 0 24px; }

@media (max-width: 768px) {
  .article-header { padding: 24px 16px 20px; border-radius: 0; }
  .article-header h1 { font-size: 22px; }
  .article-body { margin: 12px; padding: 16px; font-size: 15px; }
  .action-bar { margin: 12px; padding: 12px 16px; }
  .action-bar .action-btn:last-child { margin-left: 0; }
  .cta-section, .related-section, .comment-section { padding: 0 16px; }
  .cta-content { padding: 24px 16px; }
  .reply-item { margin-left: 16px; }
  .empty-wrap { padding: 0 16px; }
}
.article-body :deep(h1) { font-size: 22px; font-weight: 700; color: var(--text-primary); margin: 24px 0 12px; }
.article-body :deep(h2) { font-size: 20px; font-weight: 700; color: var(--text-primary); margin: 20px 0 10px; }
.article-body :deep(h3) { font-size: 17px; font-weight: 700; color: var(--text-primary); margin: 16px 0 8px; }
.article-body :deep(p) { margin: 0 0 12px; }
.article-body :deep(ul) { padding-left: 20px; margin: 8px 0 12px; }
.article-body :deep(li) { margin-bottom: 6px; }
.article-body :deep(blockquote) {
  margin: 16px 0;
  padding: 14px 16px;
  border-left: 4px solid var(--accent-primary);
  background: color-mix(in srgb, var(--bg-hover) 80%, white 20%);
  color: var(--text-primary);
  border-radius: 0 12px 12px 0;
}
.article-body :deep(code) {
  background: color-mix(in srgb, var(--bg-hover) 82%, white 18%);
  padding: 2px 6px;
  border-radius: 6px;
  font-size: 13px;
  font-family: 'Courier New', monospace;
  color: var(--accent-light);
}
.article-body :deep(pre) {
  background: var(--bg-base);
  color: #f3f4f6;
  padding: 16px;
  border-radius: 8px;
  overflow-x: auto;
  margin: 16px 0;
  border: 1px solid rgba(128, 128, 128, 0.2);
}
.article-body :deep(pre code) { background: none; padding: 0; color: inherit; }
.article-body :deep(svg) { display: none !important; }
.article-body :deep(img) { max-width: 100%; height: auto; border-radius: 8px; margin: 8px 0; }
.article-body :deep(table) { width: 100%; border-collapse: collapse; margin: 12px 0; font-size: 14px; }
.article-body :deep(th), .article-body :deep(td) { border: 1px solid var(--border-default); padding: 8px 12px; text-align: left; }
.article-body :deep(th) { background: color-mix(in srgb, var(--bg-hover) 78%, white 22%); font-weight: 600; color: var(--text-primary); }
.article-body :deep(strong) { font-weight: 700; color: var(--text-primary); }
.article-body :deep(a) { color: var(--accent-primary); text-decoration: none; }
.article-body :deep(a:hover) { text-decoration: underline; }
.article-body :deep(*) {
  max-width: 100%;
}

</style>
