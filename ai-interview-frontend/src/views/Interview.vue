<template>
  <div class="interview-page">
    <!-- 真实加载状态：不展示虚构百分比 -->
    <div v-if="preparing" class="prepare-overlay" role="status" aria-live="polite">
      <div class="prepare-card">
        <span class="prepare-spinner" aria-hidden="true"></span>
        <p class="prepare-eyebrow">本场面试</p>
        <h2>正在载入面试内容</h2>
        <p class="prepare-copy">正在读取本场问题与对话记录，请稍候。</p>
      </div>
    </div>

    <div v-else-if="loadError" class="prepare-overlay">
      <div class="prepare-card" role="alert">
        <h2>暂时无法载入面试</h2>
        <p class="prepare-copy">请检查网络连接后重试。已提交的回答不会丢失。</p>
        <button type="button" class="btn-primary" @click="initializeInterview">重新加载</button>
        <router-link to="/dashboard" class="load-back">返回工作台</router-link>
      </div>
    </div>

    <!-- 顶部状态栏 -->
    <div class="interview-header" v-if="!preparing && !loadError">
      <div class="interviewer-identity">
        <img :src="interviewerAvatar" class="interviewer-avatar" alt="本场 AI 面试官" @error="handleInterviewerAvatarError" />
        <span><strong>AI 面试官</strong><small>{{ finished ? '面试已结束' : '本场面试中' }}</small></span>
      </div>
      <span class="progress">第 {{ currentIndex + 1 }} / {{ totalQuestions }} 题</span>
      <div class="header-right">
        <span class="elapsed" :title="elapsedTitle">{{ finished ? '已结束' : `已用 ${elapsedText}` }}</span>
        <details class="header-menu" :open="menuOpen">
          <summary aria-label="更多面试操作" @click.prevent="menuOpen = !menuOpen">
            <BaseIcon name="more-horizontal" :size="18" />
          </summary>
          <div class="header-menu-panel">
            <button type="button" class="header-menu-item" @click="requestExit">退出面试</button>
          </div>
        </details>
      </div>
    </div>

    <!-- 进度条：可视化第 N / 共 N 题，避免只靠一行文字 -->
    <div v-if="!preparing && !loadError" class="progress-track" role="progressbar"
      :aria-valuemin="1" :aria-valuemax="totalQuestions" :aria-valuenow="currentIndex + 1"
      :aria-valuetext="`第 ${currentIndex + 1} 题，共 ${totalQuestions} 题`">
      <span class="progress-fill" :style="{ width: progressPercent + '%' }"></span>
    </div>

    <!-- 当前题目摘要：长回答滚出视口后仍能回看题干 -->
    <div v-if="!preparing && !loadError && currentQuestionText" class="question-peek" :title="currentQuestionText">
      <span class="question-peek-tag">第 {{ currentIndex + 1 }} 题</span>
      <span class="question-peek-text">{{ currentQuestionText }}</span>
    </div>

    <details v-if="!preparing && !loadError && gapAnalysisStatus !== 'not_requested' && gapAnalysisStatus !== 'disabled'" class="gap-panel">
      <summary>岗位要求 / 准备差距</summary>
      <div v-if="gapAnalysisStatus === 'failed'" class="gap-fallback">
        岗位分析暂时不可用，本场已使用通用岗位题目继续面试。
      </div>
      <div v-else-if="gapAnalysis" class="gap-content">
        <div class="gap-score">岗位匹配度 <strong>{{ gapAnalysis.overall_match_score || 0 }}</strong><span>/100</span></div>
        <div v-if="gapAnalysis.required_skills?.length" class="gap-section">
          <h4>必备技能</h4>
          <div class="gap-tags">
            <span v-for="skill in gapAnalysis.required_skills" :key="`required-${skill.name}`" :class="['gap-tag', `status-${skill.resume_status}`]">
              {{ skill.name }} · {{ skillStatus(skill.resume_status) }}
            </span>
          </div>
        </div>
        <div v-if="gapAnalysis.resume_gaps?.length" class="gap-section">
          <h4>优先准备</h4>
          <ul class="gap-list">
            <li v-for="gap in gapAnalysis.resume_gaps.slice(0, 4)" :key="`${gap.skill}-${gap.reason}`">
              <strong>{{ gap.skill }}</strong><span>{{ gap.practice_action || gap.reason }}</span>
            </li>
          </ul>
        </div>
      </div>
    </details>

    <!-- 聊天区域 -->
    <div class="chat-area" ref="chatArea" v-if="!preparing && !loadError">
      <template v-for="(msg, i) in messages" :key="msg.key ?? i">
        <div :class="['message', msg.role]">
          <!-- AI 头像 -->
          <div v-if="msg.role === 'interviewer'" class="avatar-col">
            <img :src="interviewerAvatar" class="interviewer-avatar" alt="AI 面试官" @error="handleInterviewerAvatarError" />
          </div>
          <!-- 角色标签：让「谁在说」不依赖左右位置与颜色 -->
          <div class="bubble-wrap">
            <span class="role-tag">{{ msg.role === 'candidate' ? '我的回答' : (msg.role === 'interviewer' ? 'AI 面试官' : '提示') }}</span>
            <div class="bubble">
              <div v-if="msg.role === 'candidate' && isLongAnswer(msg)" :class="['bubble-content', { 'is-collapsed': !expandedMessages.has(msgKey(msg, i)) }]" v-html="renderContent(msg.content)"></div>
              <div v-else class="bubble-content" v-html="renderContent(msg.content)"></div>
              <button
                v-if="msg.role === 'candidate' && isLongAnswer(msg)"
                type="button"
                class="bubble-expand"
                @click="toggleExpand(msgKey(msg, i))"
              >{{ expandedMessages.has(msgKey(msg, i)) ? '收起回答' : `展开全文（约 ${answerCharCount(msg.content)} 字）` }}</button>
            </div>
          </div>
          <!-- 用户头像 -->
          <div v-if="msg.role === 'candidate'" class="avatar-col">
            <img v-if="userAvatar && !avatarError" :src="userAvatar" class="user-avatar" alt="me" @error="avatarError = true" />
            <div v-else class="user-avatar-placeholder">{{ userInitial }}</div>
          </div>
        </div>

        <!-- 面试官评语：跟随在对应回答之后单独成条（评语存于候选人消息的 feedback 字段） -->
        <div v-if="msg.role === 'candidate' && (msg.feedback || evaluationStatus(msg))" class="message interviewer feedback-message">
          <div class="avatar-col">
            <img :src="interviewerAvatar" class="interviewer-avatar" alt="AI 面试官" @error="handleInterviewerAvatarError" />
          </div>
          <div class="bubble feedback-bubble">
            <div v-if="msg.feedback" class="bubble-content" v-html="renderContent(msg.feedback)"></div>
            <div v-if="evaluationStatus(msg)" :class="['evaluation-status', `evaluation-status-${evaluationStatus(msg)}`]">
              <span v-if="evaluationStatus(msg) === 'pending'" class="status-dot pending-dot"></span>
              <span v-else-if="evaluationStatus(msg) === 'sending'" class="status-dot sending-dot"></span>
              <span v-else-if="evaluationStatus(msg) === 'unconfirmed'" class="status-dot unconfirmed-dot"></span>
              <span v-else class="status-dot failed-dot"></span>
              {{ evaluationStatusLabel(msg) }}
            </div>
            <div v-if="hasScore(msg.score)" class="bubble-score">
              <span class="bubble-score-label">本题得分</span>
              <strong class="bubble-score-value">{{ formatScore(msg.score) }} / 10</strong>
              <span :class="['bubble-score-tier', `tier-${scoreTier(msg.score).tone}`]">{{ scoreTier(msg.score).label }}</span>
            </div>
            <p v-if="hasScore(msg.score)" class="bubble-score-basis">依据：回答结构与技术正确性、项目证据和表达清晰度</p>
            <button
              v-if="canRetryEvaluation(msg)"
              class="retry-evaluation-btn"
              :disabled="isRetryingEvaluation(msg)"
              @click="retryMessageEvaluation(msg)"
            >
              {{ isRetryingEvaluation(msg) ? '提交中...' : '重新评估' }}
            </button>
            <p v-if="evaluationRetryError(msg)" class="evaluation-retry-error">{{ evaluationRetryError(msg) }}</p>
            <details v-if="hasScore(msg.score) && msg.evaluation?.dimension_scores?.length" class="evaluation-details">
              <summary>查看评分依据</summary>
              <div v-for="dimension in msg.evaluation.dimension_scores" :key="dimension.key" class="evaluation-dimension">
                <div class="evaluation-dimension-header">
                  <span>{{ dimension.name || dimension.key }}</span>
                  <strong>{{ dimension.score }}/{{ dimension.max_score || 10 }}</strong>
                </div>
                <p v-if="dimension.evidence?.length" class="evaluation-label">回答原句</p>
                <blockquote v-for="evidence in dimension.evidence" :key="`${dimension.key}-${evidence.start}-${evidence.end}`">
                  “{{ evidence.quote }}”
                </blockquote>
                <p v-if="dimension.missing_evidence?.length" class="evaluation-label">未覆盖证据</p>
                <ul v-if="dimension.missing_evidence?.length">
                  <li v-for="missing in dimension.missing_evidence" :key="missing.criterion_key">{{ missing.description }}</li>
                </ul>
                <p v-if="dimension.improvement_actions?.length" class="evaluation-label">改进建议</p>
                <ul v-if="dimension.improvement_actions?.length">
                  <li v-for="action in dimension.improvement_actions" :key="action">{{ action }}</li>
                </ul>
              </div>
            </details>
          </div>
        </div>
      </template>

      <!-- 流式输出 -->
      <div v-if="streamingText" class="message interviewer">
        <div class="avatar-col">
          <img :src="interviewerAvatar" class="interviewer-avatar" alt="AI 面试官" @error="handleInterviewerAvatarError" />
        </div>
        <div class="bubble">
          <div class="bubble-content streaming-content" v-html="renderContent(streamingText)"></div>
          <span class="cursor-blink">▊</span>
        </div>
      </div>

      <!-- AI 思考中 -->
      <div v-if="thinking && !streamingText" class="message interviewer">
        <div class="avatar-col">
          <img :src="interviewerAvatar" class="interviewer-avatar" alt="AI 面试官" @error="handleInterviewerAvatarError" />
        </div>
        <div class="bubble thinking-bubble">
          <span class="dot-animation">{{ recoveringSubmission ? '连接已中断，正在确认评估结果' : submissionAccepted ? 'AI 思考中' : '正在提交答案，等待服务器确认' }}<span class="dots"></span></span>
        </div>
      </div>
    </div>

    <!-- 输入区域 -->
    <div class="input-area" v-if="!preparing && !loadError && !finished">
      <div class="answer-composer">
        <textarea ref="answerInput" v-model="answer" :placeholder="answerPlaceholder" @keydown.ctrl.enter.prevent="handleSubmit" @keydown.meta.enter.prevent="handleSubmit" :disabled="answerInputDisabled" rows="3"></textarea>
        <div class="composer-footer">
          <span>Enter 换行 · Ctrl / ⌘ + Enter 发送</span>
          <button class="btn-primary" @click="handleSubmit" :disabled="!answer.trim() || thinking || currentAnswerPending">{{ submitButtonLabel }}</button>
        </div>
      </div>
    </div>

    <!-- 面试结束 -->
    <div class="input-area finished" v-if="!preparing && !loadError && finished">
      <p><BaseIcon name="check" :size="18" /> 面试结束！</p>
      <!-- 报告已改为后台生成：status=completed 只代表问答结束，报告可能还在路上。
           这里等 report_status 就绪再放行，避免用户点进一个空白报告页；
           等待期间也允许先进报告页（那边同样会轮询并给出重试入口）。 -->
      <template v-if="reportReady">
        <router-link :to="`/interview/${interviewId}/report`" class="btn-primary" style="display:inline-block;padding:10px 24px;color:white;border-radius:8px">
          查看评估报告
        </router-link>
      </template>
      <template v-else>
        <p class="report-pending">
          <span class="poll-spinner"></span>
          {{ reportFailed ? '报告生成遇到问题' : '正在生成评估报告' }}<span v-if="!reportFailed" class="dots"></span>
        </p>
        <p class="report-hint">
          {{ reportFailed ? '可以重新生成，或稍后到报告页重试' : '通常需要几十秒，可以先去报告页等待' }}
        </p>
        <div class="report-actions">
          <button v-if="reportFailed" class="btn-primary" @click="retryReport">重新生成报告</button>
          <router-link :to="`/interview/${interviewId}/report`" class="btn-ghost">
            去报告页
          </router-link>
        </div>
      </template>
    </div>

    <ConfirmDialog
      :open="exitConfirmOpen"
      title="退出本场面试？"
      message="已提交的回答与评分会保留，之后可从面试记录继续本场。进度按当前题继续。"
      confirm-text="退出面试"
      cancel-text="继续作答"
      @confirm="confirmExit"
      @cancel="exitConfirmOpen = false"
    />
  </div>
</template>

<script setup>
import { ref, computed, onMounted, onUnmounted, nextTick, watch } from 'vue'
import { useRoute, useRouter } from 'vue-router'
import { useAuthStore } from '../stores/auth'
import { submitAnswerStream, getMessages, regenerateReport, retryEvaluation } from '../api/interview'
import { escapeHtml } from '../utils/html'
import BaseIcon from '../components/BaseIcon.vue'
import ConfirmDialog from '../components/ConfirmDialog.vue'
import { defaultInterviewerAvatar, getInterviewerAvatar, saveInterviewerAvatar } from '../utils/interviewerAvatar'
import { hasScore as scoreExists, formatScore, scoreTier } from '../utils/score'

const route = useRoute()
const router = useRouter()
const interviewId = route.params.id
const authStore = useAuthStore()

const messages = ref([])
const answer = ref('')
const thinking = ref(false)
const finished = ref(false)
const currentIndex = ref(0)
const totalQuestions = ref(5)
const chatArea = ref(null)
const answerInput = ref(null)
const streamingText = ref('')
const recoveringSubmission = ref(false)
const submissionAccepted = ref(false)

// 报告就绪状态。后端把报告生成搬到了后台，所以「面试结束」与「报告可读」不再同时发生：
//   reportReady=false 时展示“生成中”，并轮询 /messages 上的 report_status。
// 默认 true 是为了让「进行中的面试」不受影响（那些面试根本不会走到结束态）。
const reportReady = ref(true)
const reportFailed = ref(false)
const gapAnalysisStatus = ref('not_requested')
const gapAnalysis = ref(null)
const retryingMessageIds = ref(new Set())
const evaluationRetryErrors = ref(new Map())
const evaluationRetryRequestedAt = ref(new Map())
const retryEligibilityVersion = ref(0)

const REPORT_POLL_INTERVAL_MS = 3000
// 最多轮询约 2 分钟。超时不报错也不硬等，直接放行到报告页 —— 那边同样有轮询与重试，
// 比让用户卡在这个页面干等更合理。
const REPORT_POLL_MAX_TICKS = 40
const EVALUATION_RETRY_AFTER_MS = 60 * 60 * 1000
const INITIAL_EVALUATION_RECOVERY_AFTER_MS = 5 * 60 * 1000
let reportPollTimer = null
let reportPollTicks = 0
let evaluationPollTimer = null
let evaluationPollInFlight = false
let evaluationPollDelayMs = REPORT_POLL_INTERVAL_MS
let messagePollInFlight = false
let submissionRecoveryTimer = null
let submissionRecoveryCancelled = false
let submissionAbortController = null
const retryEligibilityTimers = new Map()

function stopReportPolling() {
  if (reportPollTimer) {
    clearInterval(reportPollTimer)
    reportPollTimer = null
  }
}

function applyReportStatus(status) {
  if (status) {
    reportFailed.value = status === 'failed'
    reportReady.value = status === 'ready'
  }
  if (reportReady.value) stopReportPolling()
}

function hasScore(score) {
  return score !== null && score !== undefined
}

// ---- 进度条 / 计时 / 当前题目摘要 / 长回答折叠 / 退出确认 ----
const interviewStartedAt = ref(Date.now())
const nowTick = ref(Date.now())
let clockTimer = null
const menuOpen = ref(false)
const exitConfirmOpen = ref(false)
const expandedMessages = ref(new Set())

const progressPercent = computed(() => {
  const total = Math.max(1, Number(totalQuestions.value) || 1)
  const done = Math.min(total, Math.max(1, currentIndex.value + 1))
  return Math.round((done / total) * 100)
})

const elapsedText = computed(() => {
  const seconds = Math.max(0, Math.floor((nowTick.value - interviewStartedAt.value) / 1000))
  const mm = String(Math.floor(seconds / 60)).padStart(2, '0')
  const ss = String(seconds % 60).padStart(2, '0')
  return `${mm}:${ss}`
})
const elapsedTitle = computed(() => '本场面试已用时长（刷新页面会重新计时）')

// 当前题目 = 与 currentIndex 对应的面试官消息
const currentQuestionText = computed(() => {
  const idx = currentIndex.value
  const question = messages.value.find(msg => msg.role === 'interviewer' && msg.question_index === idx)
  if (!question) return ''
  return String(question.content || '').replace(/\s+/g, ' ').trim()
})

function msgKey(msg, index) {
  return msg.key ?? msg.id ?? `idx-${index}`
}
function answerCharCount(text) {
  return String(text || '').replace(/\s+/g, '').length
}
function isLongAnswer(msg) {
  if (!msg || msg.role !== 'candidate') return false
  return answerCharCount(msg.content) > 180
}
function toggleExpand(key) {
  const next = new Set(expandedMessages.value)
  if (next.has(key)) next.delete(key)
  else next.add(key)
  expandedMessages.value = next
}

function closeMenuOnBodyClick(event) {
  if (!event.target.closest?.('.header-menu')) menuOpen.value = false
}

const currentAnswerPending = computed(() => messages.value.some(msg =>
  msg.role === 'candidate' && msg.question_index === currentIndex.value &&
  !hasScore(msg.score) && msg.evaluation?.status === 'pending' &&
  msg.evaluation?.stage === 'initial_evaluation'
))
const currentUnconfirmedDraft = computed(() => messages.value.find(msg =>
  msg.role === 'candidate' && msg.question_index === currentIndex.value &&
  msg.submission_state === 'unconfirmed'
) || null)
const answerInputDisabled = computed(() =>
  thinking.value || currentAnswerPending.value || !!currentUnconfirmedDraft.value
)
const answerPlaceholder = computed(() => currentUnconfirmedDraft.value
  ? '提交状态未确认；请使用下方按钮安全重试'
  : thinking.value && !submissionAccepted.value
    ? '正在提交，等待服务器确认…'
    : currentAnswerPending.value ? '回答已保存，AI 正在评估…' : '写下你的回答…')
const submitButtonLabel = computed(() => currentUnconfirmedDraft.value
  ? '安全重试提交'
  : thinking.value
    ? (submissionAccepted.value ? '评估中…' : '提交中…')
    : currentAnswerPending.value ? '评估中…' : '发送回答')

function evaluationStatus(msg) {
  if (hasScore(msg?.score)) return null
  const status = msg?.evaluation?.status
  return ['sending', 'pending', 'failed', 'unconfirmed'].includes(status) ? status : null
}

function evaluationStatusLabel(msg) {
  const status = evaluationStatus(msg)
  if (status === 'sending') return '正在提交，等待服务器确认'
  if (status === 'failed') return '评估失败，可重新评估已保存的回答'
  if (status === 'unconfirmed') return '提交未确认，原文已保留；安全重试不会重复保存'
  return '回答已保存，AI 评估中'
}

function isRetryingEvaluation(msg) {
  return msg?.id != null && retryingMessageIds.value.has(msg.id)
}

function evaluationRetryError(msg) {
  return msg?.id != null ? evaluationRetryErrors.value.get(msg.id) || '' : ''
}

function evaluationRetryTimestamp(msg) {
  if (msg?.id != null) {
    const localTimestamp = evaluationRetryRequestedAt.value.get(msg.id)
    if (localTimestamp) return localTimestamp
  }
  return msg?.evaluation?.retry_requested_at
    || msg?.evaluation?.manual_retry_at
    || msg?.evaluation?.last_retry_at
    || msg?.created_at
}

function retryEvaluationDelay(msg) {
  return msg?.evaluation?.stage === 'initial_evaluation'
    ? INITIAL_EVALUATION_RECOVERY_AFTER_MS
    : EVALUATION_RETRY_AFTER_MS
}

function canRetryEvaluation(msg) {
  // 读取该 ref 让待评估消息在超过等待时限后自动刷新按钮状态。
  retryEligibilityVersion.value
  const status = evaluationStatus(msg)
  if (msg?.id == null || !status || isRetryingEvaluation(msg)) return false
  if (status === 'failed') return true

  const timestamp = Date.parse(evaluationRetryTimestamp(msg) || '')
  return Number.isFinite(timestamp) && Date.now() - timestamp >= retryEvaluationDelay(msg)
}

function hasPendingEvaluations() {
  return messages.value.some(msg => evaluationStatus(msg) === 'pending')
}

function syncMessagePolling() {
  if (finished.value && !reportReady.value) startReportPolling()
  if (hasPendingEvaluations()) startEvaluationPolling()
  else stopEvaluationPolling()
}

function skillStatus(status) {
  return { matched: '已覆盖', partial: '部分覆盖', missing: '未发现证据', unknown: '待确认' }[status] || '待确认'
}

function startReportPolling() {
  if (reportPollTimer || reportReady.value) return
  reportPollTicks = 0
  reportPollTimer = setInterval(async () => {
    if (messagePollInFlight || thinking.value || streamingText.value) return

    reportPollTicks += 1
    if (reportPollTicks > REPORT_POLL_MAX_TICKS) {
      stopReportPolling()
      // 与原有报告轮询保持一致：超时后允许用户进入报告页，报告页会继续自愈。
      if (!reportReady.value) reportReady.value = true
      return
    }

    messagePollInFlight = true
    try {
      const data = await getMessages(interviewId)
      // 请求返回时如果用户已经开始提交答案，不要用轮询结果覆盖流式/乐观消息。
      if (thinking.value || streamingText.value) return
      applyReportStatus(data.report_status)
    } catch (e) {
      console.error('轮询报告状态失败:', e)
    } finally {
      messagePollInFlight = false
    }
  }, REPORT_POLL_INTERVAL_MS)
}

function stopEvaluationPolling() {
  if (evaluationPollTimer) {
    clearTimeout(evaluationPollTimer)
    evaluationPollTimer = null
  }
  evaluationPollDelayMs = REPORT_POLL_INTERVAL_MS
}

function startEvaluationPolling() {
  if (evaluationPollTimer || !hasPendingEvaluations()) return

  const poll = async () => {
    evaluationPollTimer = null
    if (!hasPendingEvaluations()) return

    if (evaluationPollInFlight || messagePollInFlight || thinking.value || streamingText.value) {
      evaluationPollTimer = setTimeout(poll, evaluationPollDelayMs)
      return
    }

    evaluationPollInFlight = true
    messagePollInFlight = true
    try {
      const data = await getMessages(interviewId)
      // A submit may have started while this request was in flight; keep the live
      // stream and optimistic messages authoritative until it settles.
      if (!thinking.value && !streamingText.value) {
        applyMessagesData(data, { scroll: false, syncPolling: false })
        applyReportStatus(data.report_status)
      }
    } catch (e) {
      console.error('轮询评估状态失败:', e)
    } finally {
      evaluationPollInFlight = false
      messagePollInFlight = false
    }

    if (hasPendingEvaluations()) {
      evaluationPollDelayMs = Math.min(evaluationPollDelayMs * 2, 60 * 1000)
      evaluationPollTimer = setTimeout(poll, evaluationPollDelayMs)
    }
  }

  evaluationPollTimer = setTimeout(poll, evaluationPollDelayMs)
}

function scheduleRetryEligibility(msg) {
  if (msg?.id == null) return
  const currentTimer = retryEligibilityTimers.get(msg.id)
  if (evaluationStatus(msg) !== 'pending') {
    if (currentTimer) clearTimeout(currentTimer)
    retryEligibilityTimers.delete(msg.id)
    return
  }
  if (currentTimer) return

  const timestamp = Date.parse(evaluationRetryTimestamp(msg) || '')
  if (!Number.isFinite(timestamp)) return
  const delay = timestamp + retryEvaluationDelay(msg) - Date.now()
  if (delay <= 0) {
    retryEligibilityVersion.value += 1
    return
  }

  const timer = setTimeout(() => {
    retryEligibilityTimers.delete(msg.id)
    retryEligibilityVersion.value += 1
  }, delay)
  retryEligibilityTimers.set(msg.id, timer)
}

function syncRetryEligibilityTimers() {
  const messageIds = new Set(messages.value.map(msg => msg.id).filter(id => id != null))
  for (const [messageId, timer] of retryEligibilityTimers) {
    if (!messageIds.has(messageId)) {
      clearTimeout(timer)
      retryEligibilityTimers.delete(messageId)
    }
  }
  messages.value.forEach(scheduleRetryEligibility)
}

async function retryReport() {
  try {
    await regenerateReport(interviewId)
    reportFailed.value = false
    reportReady.value = false
    startReportPolling()
  } catch (e) {
    messages.value.push({ role: 'interviewer', content: '重新生成报告失败：' + e.message })
    scrollToBottom()
  }
}

async function retryMessageEvaluation(msg) {
  if (!canRetryEvaluation(msg)) return

  const messageId = msg.id
  const nextRetryingIds = new Set(retryingMessageIds.value)
  nextRetryingIds.add(messageId)
  retryingMessageIds.value = nextRetryingIds

  const nextErrors = new Map(evaluationRetryErrors.value)
  nextErrors.delete(messageId)
  evaluationRetryErrors.value = nextErrors

  try {
    await retryEvaluation(interviewId, messageId)
    const requestedAt = new Date().toISOString()
    const nextRequestedAt = new Map(evaluationRetryRequestedAt.value)
    nextRequestedAt.set(messageId, requestedAt)
    evaluationRetryRequestedAt.value = nextRequestedAt

    // 先乐观切换为 pending，随后由消息轮询以数据库结果为准刷新分数/失败状态。
    msg.evaluation = { ...(msg.evaluation || {}), status: 'pending', retry_requested_at: requestedAt }
    scheduleRetryEligibility(msg)
    syncMessagePolling()
  } catch (e) {
    const failedErrors = new Map(evaluationRetryErrors.value)
    failedErrors.set(messageId, `重新评估失败：${e.message || '请稍后再试'}`)
    evaluationRetryErrors.value = failedErrors
  } finally {
    const remainingIds = new Set(retryingMessageIds.value)
    remainingIds.delete(messageId)
    retryingMessageIds.value = remainingIds
  }
}

// 头像由简历题目生成流程分配，并按本场面试 ID 持久化。
const interviewerAvatar = ref(getInterviewerAvatar(interviewId))
function handleInterviewerAvatarError() {
  if (interviewerAvatar.value === defaultInterviewerAvatar) return
  interviewerAvatar.value = defaultInterviewerAvatar
  saveInterviewerAvatar(interviewId, defaultInterviewerAvatar)
}
const preparing = ref(true)
const loadError = ref(false)

// 用户头像
const userAvatar = computed(() => authStore.userAvatar || '')
const avatarError = ref(false)
const userInitial = computed(() => {
  const name = authStore.userName || ''
  return name.charAt(0).toUpperCase() || 'U'
})

// 注意：本函数的返回值会交给 v-html 渲染。AI 输出受用户回答/简历内容影响、
// 且会落库后再次渲染，因此必须「先转义、再拼 <br>」，否则模型输出里的
// <script>/<img onerror> 会被当作 HTML 执行（自伤型 XSS，且被 token 存于
// localStorage 放大）。顺序不可颠倒，否则 <br> 自己也会被转义掉。
function renderContent(text) {
  if (!text) return ''
  // 实时过滤AI返回的JSON评分数据，避免流式输出时闪现（在原始文本上匹配，转义后就匹配不到了）
  const cleaned = text.split('__EVALUATION_JSON__')[0]
    .replace(/```json\s*\{[\s\S]*?\}\s*```/g, '')
    .replace(/\{[^{}]*"score"\s*:\s*[\d.]+[^{}]*\}/g, '')
    .trim()
  return escapeHtml(cleaned).replace(/\n/g, '<br>')
}

function scrollToBottom() {
  nextTick(() => {
    if (chatArea.value) chatArea.value.scrollTop = chatArea.value.scrollHeight
  })
}

function submissionDraftKey(questionIndex) {
  const userScope = authStore.userId || authStore.userEmail || 'anonymous'
  return `interview-answer-draft:${userScope}:${interviewId}:${questionIndex}`
}

function saveSubmissionDraft(questionIndex, content) {
  try {
    sessionStorage.setItem(submissionDraftKey(questionIndex), JSON.stringify({ content, question_index: questionIndex }))
  } catch (e) {
    console.warn('暂存未确认的面试回答失败:', e)
  }
}

function clearSubmissionDraft(questionIndex) {
  try { sessionStorage.removeItem(submissionDraftKey(questionIndex)) } catch (_) {}
}

function reconcileSubmissionDraft(data) {
  // 清除已被服务端确认的历史暂存：例如答案已经推进到下一题，但原 SSE 确认事件丢失。
  for (const savedMessage of messages.value) {
    if (savedMessage.role !== 'candidate' || savedMessage.question_index == null) continue
    let savedDraft
    try {
      savedDraft = JSON.parse(sessionStorage.getItem(submissionDraftKey(savedMessage.question_index)) || 'null')
    } catch (_) {
      savedDraft = null
    }
    if (savedDraft?.content === savedMessage.content) {
      clearSubmissionDraft(savedMessage.question_index)
    }
  }

  const questionIndex = Number.isInteger(data.current_question_index)
    ? data.current_question_index
    : currentIndex.value
  let draft
  try {
    draft = JSON.parse(sessionStorage.getItem(submissionDraftKey(questionIndex)) || 'null')
  } catch (_) {
    draft = null
  }
  if (!draft?.content) return

  const savedAnswer = messages.value.find(msg =>
    msg.role === 'candidate' && msg.question_index === questionIndex && msg.content === draft.content
  )
  if (savedAnswer) {
    clearSubmissionDraft(questionIndex)
    return
  }

  const unconfirmed = messages.value.find(msg =>
    msg.role === 'candidate' && msg.question_index === questionIndex && msg.submission_state === 'unconfirmed'
  )
  if (!unconfirmed) {
    messages.value.push({
      role: 'candidate', content: draft.content, question_index: questionIndex,
      submission_state: 'unconfirmed', evaluation: { status: 'unconfirmed' }
    })
  }
  if (!answer.value) answer.value = draft.content
}

function applyMessagesData(data, { scroll = true, syncPolling = true } = {}) {
  const msgList = Array.isArray(data) ? data : (data.items || [])
  // key 优先用后端消息 id（稳定），本地新推的消息用临时 key，避免重排时内容跳动
  messages.value = msgList.map(m => ({
    key: m.id != null ? `db-${m.id}` : undefined,
    id: m.id,
    role: m.role, content: m.content, score: m.score, feedback: m.feedback,
    evaluation: m.evaluation || {}, question_index: m.question_index, created_at: m.created_at
  }))
  syncRetryEligibilityTimers()
  if (data.total_questions) totalQuestions.value = data.total_questions
  if (data.status === 'completed') {
    currentIndex.value = Math.max(0, totalQuestions.value - 1)
  } else if (Number.isInteger(data.current_question_index)) {
    currentIndex.value = Math.min(
      Math.max(0, data.current_question_index),
      Math.max(0, totalQuestions.value - 1)
    )
  } else {
    const indices = msgList.map(m => m.question_index).filter(i => i != null)
    if (indices.length) currentIndex.value = Math.min(Math.max(...indices), totalQuestions.value - 1)
  }
  gapAnalysisStatus.value = data.gap_analysis_status || 'not_requested'
  gapAnalysis.value = data.gap_analysis || null
  // 以后端状态为准恢复“面试已结束”态：
  // 覆盖三种会丢失 done 事件的场景——① 最后一题的 SSE 流被中途掐断；
  // ② 用户在结束后刷新页面；③ 结束后从历史记录重新进入。
  if (data.status === 'completed') finished.value = true
  // 报告就绪标记：报告已改为后台生成，「状态已完成」不再等于「报告可读」。
  // 顺序不能反 —— 启动轮询的前置条件是已经进入结束态。
  applyReportStatus(data.report_status)
  reconcileSubmissionDraft(data)
  if (syncPolling) syncMessagePolling()
  if (scroll) scrollToBottom()
}

async function loadMessages() {
  const data = await getMessages(interviewId)
  if (data.mode === 'voice') return router.replace(`/interview/${interviewId}/live`)
  applyMessagesData(data)
}

async function recoverInterruptedSubmission(questionIndex) {
  recoveringSubmission.value = true
  let delayMs = 1000
  const recoveryStartedAt = Date.now()

  try {
    while (!submissionRecoveryCancelled && Date.now() - recoveryStartedAt < 30000) {
      await new Promise(resolve => {
        submissionRecoveryTimer = setTimeout(() => {
          submissionRecoveryTimer = null
          resolve()
        }, delayMs)
      })
      if (submissionRecoveryCancelled) return

      try {
        const data = await getMessages(interviewId)
        if (submissionRecoveryCancelled) return
        const items = Array.isArray(data) ? data : (data.items || [])
        const submittedAnswer = items.find(message =>
          message.role === 'candidate' && message.question_index === questionIndex
        )

        // 图会在评估结束或降级为 pending 后写入回答；在出现可查询记录前继续等，
        // 不重发 POST，避免重新触发一次模型调用。
        if (!submittedAnswer) {
          delayMs = Math.min(delayMs * 2, 8000)
          continue
        }

        submissionAccepted.value = true
        applyMessagesData(data)
        clearSubmissionDraft(questionIndex)
        // pending 状态交给既有消息轮询继续跟踪，completed/failed 则已是终态。
        return
      } catch (e) {
        console.error('恢复中断的评估状态失败:', e)
        if ([401, 403].includes(e?.response?.status)) return
        delayMs = Math.min(delayMs * 2, 8000)
      }
    }
    if (!submissionRecoveryCancelled) {
      try { await loadMessages() } catch (e) { console.error('提交状态核对失败:', e) }
    }
  } finally {
    if (submissionRecoveryTimer) {
      clearTimeout(submissionRecoveryTimer)
      submissionRecoveryTimer = null
    }
    recoveringSubmission.value = false
  }
}

async function initializeInterview() {
  preparing.value = true
  loadError.value = false
  try {
    await loadMessages()
  } catch (e) {
    console.error('加载消息失败:', e)
    loadError.value = true
  } finally {
    preparing.value = false
  }
  nextTick(scrollToBottom)
}

onMounted(() => {
  initializeInterview()
  refreshNow()
  clockTimer = setInterval(refreshNow, 1000)
  document.addEventListener('click', closeMenuOnBodyClick)
  window.addEventListener('beforeunload', handleBeforeUnload)
})

function refreshNow() {
  nowTick.value = Date.now()
}

watch(answer, () => nextTick(() => {
  const input = answerInput.value
  if (!input) return
  input.style.height = 'auto'
  input.style.height = `${Math.min(input.scrollHeight, 220)}px`
}))

function requestExit() {
  menuOpen.value = false
  exitConfirmOpen.value = true
}

function confirmExit() {
  exitConfirmOpen.value = false
  router.push('/dashboard')
}

function handleBeforeUnload(event) {
  if (finished.value || preparing.value || loadError.value) return
  event.preventDefault()
  event.returnValue = ''
}

// 离开页面必须停掉轮询，否则定时器会在组件销毁后继续发请求
onUnmounted(stopReportPolling)
onUnmounted(() => {
  if (clockTimer) clearInterval(clockTimer)
  clockTimer = null
  document.removeEventListener('click', closeMenuOnBodyClick)
  window.removeEventListener('beforeunload', handleBeforeUnload)
  submissionRecoveryCancelled = true
  submissionAbortController?.abort()
  if (submissionRecoveryTimer) clearTimeout(submissionRecoveryTimer)
  submissionRecoveryTimer = null
  stopEvaluationPolling()
  for (const timer of retryEligibilityTimers.values()) clearTimeout(timer)
  retryEligibilityTimers.clear()
})

// 收尾：以数据库为准刷新会话，并推进题号。
// 抽成独立函数，供 onDone 正常回调与“流被掐断后的自愈”两条路径复用。
//
// 注意：评语（feedback）由后端持久化在候选人消息的 feedback 字段，
// 模板会将其渲染为独立的“面试官评语”气泡。因此这里不再把流式文本 push 成
// interviewer 消息——否则 loadMessages() 之后会与 DB 版本重复，且刷新即丢。
// 流式文本仅用于流式过程中的实时展示，落库以 DB 为唯一事实来源。
async function applyDone(data, rawStreamText, myAnswer) {
  streamingText.value = ''

  // 以 DB 为准刷新（含评语、下一题、分数）
  try {
    await loadMessages()
  } catch (e) {
    console.error('刷新消息失败:', e)
  }

  // 容错：若 DB 尚未返回刚落库的候选人回答（极端时序），本地补一条，
  // 保证用户能看到自己的回答；评语仍以后续刷新为准。
  const hasSavedAnswer = messages.value.some(m =>
    m.role === 'candidate' &&
    m.content === myAnswer &&
    m.question_index === data.question_index
  )
  if (!hasSavedAnswer) {
    messages.value.push({
      role: 'candidate',
      content: myAnswer,
      score: data.score,
      feedback: data.feedback || '',
        evaluation: data.evaluation || {},
      question_index: data.question_index
    })
  }

  if (data.is_finished) {
    finished.value = true
    // 报告可能仍在后台生成：结束态下若尚未就绪，启动轮询等它（正常情况下
    // 上面的 loadMessages 已经启动了，这里只是兜住极端时序）。
    if (!reportReady.value) startReportPolling()
  } else if (data.next_question) {
    currentIndex.value = data.question_index + 1
    const hasNextQuestion = messages.value.some(m =>
      m.role === 'interviewer' &&
      m.content === data.next_question &&
      m.question_index === data.question_index + 1
    )
    if (!hasNextQuestion) {
      messages.value.push({ role: 'interviewer', content: data.next_question, question_index: data.question_index + 1 })
    }
  }
  scrollToBottom()
}

async function handleSubmit() {
  if (!answer.value.trim() || thinking.value) return
  const myAnswer = answer.value.trim()
  const submissionQuestionIndex = currentIndex.value
  submissionRecoveryCancelled = false
  const abortController = new AbortController()
  submissionAbortController = abortController
  let serverAccepted = false
  submissionAccepted.value = false
  saveSubmissionDraft(submissionQuestionIndex, myAnswer)
  answer.value = ''
  messages.value = messages.value.filter(msg => !(
    msg.role === 'candidate' && msg.question_index === submissionQuestionIndex &&
    msg.submission_state === 'unconfirmed' && msg.content === myAnswer
  ))
  messages.value.push({ role: 'candidate', content: myAnswer, question_index: submissionQuestionIndex, evaluation: { status: 'sending' }, submission_state: 'sending' })
  scrollToBottom()
  thinking.value = true
  streamingText.value = ''
  let rawStreamText = ''  // 保存原始完整文本用于最终提取
  let doneHandled = false  // 是否已收到并处理终态事件

  try {
    const result = await submitAnswerStream(interviewId, myAnswer,
      (chunk) => {
        rawStreamText += chunk
        // 实时过滤：去掉已完成的JSON块和正在构建中的JSON片段（以```json或裸{开头的尾部）
        let display = rawStreamText
          .replace(/```json\s*\{[\s\S]*?\}\s*```/g, '')
          .replace(/\{[^{}]*"score"\s*:\s*[\d.]+[^{}]*\}/g, '')
        // 过滤尾部不完整的JSON片段（```json...未闭合 或 {"sco...未闭合）
        display = display.replace(/```json[\s\S]*$/g, '')
        display = display.replace(/\{[^}]*$/g, function(match) {
          // 只过滤看起来像JSON评分的不完整片段
          return /["']?score/.test(match) || /^\{\s*$/.test(match) ? '' : match
        })
        streamingText.value = display.trim()
        scrollToBottom()
      },
      async (data) => {
        doneHandled = true
        await applyDone(data, rawStreamText, myAnswer)
        rawStreamText = ''
      },
      abortController.signal,
      async (accepted) => {
        serverAccepted = true
        submissionAccepted.value = true
        clearSubmissionDraft(submissionQuestionIndex)
        const candidate = messages.value.find(msg =>
          msg.role === 'candidate' && msg.question_index === submissionQuestionIndex && msg.content === myAnswer
        )
        if (candidate) {
          candidate.id = accepted.message_id
          candidate.key = `db-${accepted.message_id}`
          candidate.evaluation = accepted.evaluation || { status: 'pending', stage: 'initial_evaluation' }
          candidate.submission_state = 'accepted'
        }
        syncMessagePolling()
      }
    )

    // 自愈：流已结束但没收到 done（连接被中断 / 后端异常）。
    // 此时后端大概率已把评语和下一题写库，直接重新拉取消息并恢复输入态，
    // 避免界面永久停在“光标闪烁”的思考态。
    if (!doneHandled) {
      if (result?.error) {
        messages.value.push({ role: 'interviewer', content: result.error.message })
      }
      if (!result?.settled && !result?.error) {
        await recoverInterruptedSubmission(submissionQuestionIndex)
      } else {
        try {
          await loadMessages()
          if (serverAccepted) clearSubmissionDraft(submissionQuestionIndex)
        } catch (e) {
          console.error('自愈刷新消息失败:', e)
        }
      }
      streamingText.value = ''
    }
  } catch (e) {
    streamingText.value = ''
    if (e?.streamInterrupted) {
      await recoverInterruptedSubmission(submissionQuestionIndex)
    } else {
      messages.value.push({ role: 'interviewer', content: '出错了：' + e.message })
      scrollToBottom()
      // 出错也尝试拉一次，把后端已落库的内容同步回来
      try {
        await loadMessages()
        if (serverAccepted) clearSubmissionDraft(submissionQuestionIndex)
      } catch (err) {
        console.error('出错后刷新消息失败:', err)
      }
    }
  } finally {
    if (submissionAbortController === abortController) submissionAbortController = null
    thinking.value = false
    submissionAccepted.value = false
  }
}
</script>

<style scoped>
.interview-page { display: flex; flex-direction: column; height: 100vh; max-width: 800px; margin: 0 auto; color: var(--text-primary); }

/* 准备动画 */
.prepare-overlay {
  position: fixed; inset: 0; background: var(--bg-base);
  display: flex; align-items: center; justify-content: center; z-index: 200;
}
.prepare-card { text-align: center; padding: 40px; }
.ai-face-large { animation: faceFloat 2s ease-in-out infinite; }
@keyframes faceFloat {
  0%, 100% { transform: translateY(0); }
  50% { transform: translateY(-8px); }
}
.prepare-progress {
  width: 280px; height: 4px; background: var(--border-default); border-radius: 2px;
  margin: 16px auto 0; overflow: hidden;
}
.prepare-bar {
  height: 100%; background: var(--accent-primary);
  border-radius: 2px; transition: width 0.3s ease;
}

/* 顶部 */
.interview-header {
  display: flex; align-items: center; justify-content: space-between;
  padding: 12px 20px; background: var(--bg-surface); border-bottom: 1px solid var(--border-default);
  font-size: 14px; font-weight: 600;
}
.progress { color: var(--text-muted); font-weight: 400; }

.gap-panel {
  margin: 10px 16px 0;
  border: 1px solid var(--border-default);
  border-radius: 8px;
  background: var(--bg-card);
  color: var(--text-secondary);
}
.gap-panel summary { cursor:pointer; padding:10px 12px; font-size:13px; font-weight:600; color:var(--text-primary); }
.gap-content { padding:0 12px 12px; }
.gap-score { font-size:12px; color:var(--text-muted); margin-bottom:8px; }
.gap-score strong { color:var(--accent-primary); font-size:17px; margin-left:6px; }
.gap-score span { margin-left:2px; }
.gap-section { margin-top:10px; }
.gap-section h4 { font-size:12px; color:var(--text-muted); margin-bottom:6px; }
.gap-tags { display:flex; flex-wrap:wrap; gap:6px; }
.gap-tag { padding:4px 7px; border-radius:5px; font-size:12px; border:1px solid var(--border-default); }
.status-matched { color:var(--state-success); }
.status-partial { color:var(--state-warning); }
.status-missing { color:var(--state-error); }
.gap-list { list-style:none; padding:0; margin:0; }
.gap-list li { display:flex; gap:8px; font-size:12px; line-height:1.6; margin-top:5px; }
.gap-list li strong { flex:0 0 auto; color:var(--text-primary); }
.gap-list li span { min-width:0; }
.gap-fallback { padding:0 12px 12px; color:var(--text-muted); font-size:12px; }

/* 聊天 */
.chat-area { flex: 1; overflow-y: auto; padding: 20px; display: flex; flex-direction: column; gap: 16px; }
.message { display: flex; align-items: flex-start; gap: 10px; }
.message.interviewer { justify-content: flex-start; }
.message.candidate { justify-content: flex-end; }

/* 头像 */
.avatar-col { flex-shrink: 0; margin-top: 2px; }
.user-avatar { width: 36px; height: 36px; border-radius: 50%; object-fit: cover; }
.user-avatar-placeholder {
  width: 36px; height: 36px; border-radius: 50%;
  background: var(--bg-hover); border: 1px solid var(--border-default);
  color: var(--text-secondary); display: flex; align-items: center; justify-content: center;
  font-size: 14px; font-weight: 600;
}

/* 气泡 */
.bubble { max-width: 70%; padding: 12px 16px; border-radius: 8px; font-size: 14px; line-height: 1.6; }

/* AI 气泡：左侧，轻边框 */
.interviewer .bubble {
  background: var(--bg-card);
  border: 1px solid var(--border-default);
  border-bottom-left-radius: 4px;
  color: var(--text-primary);
}

/* 用户气泡：右侧，深色但不用强调色，不 AI 感 */
.candidate .bubble {
  background: var(--bg-hover);
  border: 1px solid var(--border-hover);
  border-bottom-right-radius: 4px;
  color: var(--text-primary);
}

.thinking-bubble { color: var(--text-muted); font-style: italic; }
.dot-animation .dots::after { content: ''; animation: dots 1.5s steps(4, end) infinite; }
@keyframes dots {
  0% { content: ''; } 25% { content: '.'; } 50% { content: '..'; } 75% { content: '...'; } 100% { content: ''; }
}
.streaming-content { display: inline; }
.cursor-blink { display: inline; animation: blink 0.8s step-end infinite; color: var(--accent-primary); font-size: 14px; }
@keyframes blink { 0%, 100% { opacity: 1; } 50% { opacity: 0; } }
.bubble-score { display: flex; align-items: baseline; gap: 8px; margin-top: 10px; padding-top: 10px; border-top: 1px solid var(--border-default); font-size: 13px; }
.bubble-score-label { color: var(--text-muted); font-size: 12px; }
.bubble-score-value { color: var(--text-primary); font-size: 16px; font-weight: 700; font-variant-numeric: tabular-nums; }
.bubble-score-tier { padding: 1px 7px; border-radius: 999px; font-size: 11px; font-weight: 600; }
.bubble-score-tier.tier-success { background: var(--green-bg); color: var(--state-success); }
.bubble-score-tier.tier-warning { background: var(--amber-bg); color: var(--state-warning); }
.bubble-score-tier.tier-danger { background: var(--red-bg); color: var(--state-error); }
.bubble-score-basis { margin: 6px 0 0; color: var(--text-muted); font-size: 11px; line-height: 1.6; }
.evaluation-status { display: flex; align-items: center; gap: 7px; margin-top: 8px; font-size: 12px; }
.evaluation-status-pending { color: var(--text-muted); }
.evaluation-status-unconfirmed { color: var(--state-warning); }
.unconfirmed-dot { background: var(--state-warning); }
.evaluation-status-sending { color: var(--text-muted); }
.sending-dot { background: var(--accent-primary); animation: pending-pulse 1.5s ease-in-out infinite; }
.evaluation-status-failed { color: var(--state-error); }
.status-dot { width: 7px; height: 7px; flex: 0 0 7px; border-radius: 50%; }
.pending-dot { background: var(--state-warning); animation: pending-pulse 1.5s ease-in-out infinite; }
.failed-dot { background: var(--state-error); }
@keyframes pending-pulse { 50% { opacity: 0.4; } }
.retry-evaluation-btn {
  margin-top: 8px; padding: 5px 10px; border: 1px solid var(--border-default);
  border-radius: 6px; background: transparent; color: var(--text-secondary);
  font: inherit; font-size: 12px; cursor: pointer;
}
.retry-evaluation-btn:hover:not(:disabled) { color: var(--text-primary); border-color: var(--border-hover); }
.retry-evaluation-btn:focus-visible { outline: 2px solid var(--accent-primary); outline-offset: 2px; }
.retry-evaluation-btn:disabled { opacity: 0.6; cursor: wait; }
.evaluation-retry-error { margin-top: 6px; color: var(--state-error); font-size: 12px; }

/* 评语气泡：金色左边框 */
.feedback-message .feedback-bubble {
  border-left: 3px solid var(--accent-primary);
  background: var(--bg-card);
}
.evaluation-details { margin-top:10px; border-top:1px solid var(--border-default); padding-top:8px; font-size:12px; }
.evaluation-details summary { cursor:pointer; color:var(--accent-primary); }
.evaluation-dimension { margin-top:10px; padding-top:8px; border-top:1px solid var(--border-default); }
.evaluation-dimension-header { display:flex; justify-content:space-between; gap:8px; color:var(--text-secondary); }
.evaluation-dimension-header strong { color:var(--text-primary); }
.evaluation-label { margin:7px 0 4px; color:var(--text-muted); font-size:11px; }
.evaluation-details blockquote { margin:4px 0; padding:5px 8px; border-left:2px solid var(--accent-primary); color:var(--text-secondary); line-height:1.5; }
.evaluation-details ul { margin:3px 0 0; padding-left:18px; color:var(--text-muted); }
.evaluation-details li { line-height:1.5; }

/* 输入 */
.input-area { padding: 16px 20px; background: var(--bg-surface); border-top: 1px solid var(--border-default); display: flex; gap: 12px; align-items: flex-end; }
.input-area textarea { flex: 1; resize: none; font-family: inherit; }
.input-area.finished { flex-direction: column; justify-content: center; align-items: center; padding: 24px; gap: 14px; }
.input-area.finished > p { font-size: 18px; font-weight: 600; }

.report-pending { display: flex; align-items: center; gap: 8px; font-size: 15px !important; color: var(--text-secondary); }
.report-hint { font-size: 13px !important; font-weight: 400 !important; color: var(--text-secondary); opacity: 0.75; }
.report-actions { display: flex; gap: 12px; align-items: center; }
.btn-ghost {
  padding: 10px 20px; border-radius: 8px; font-size: 14px;
  color: var(--text-secondary); background: transparent;
  border: 1px solid var(--border-default); text-decoration: none;
  transition: color .15s, border-color .15s;
}
.btn-ghost:hover { color: var(--text-primary); border-color: var(--border-hover); }
.poll-spinner {
  width: 14px; height: 14px; border-radius: 50%; flex-shrink: 0;
  border: 2px solid var(--border-default); border-top-color: var(--accent-primary);
  animation: poll-spin .8s linear infinite;
}
@keyframes poll-spin { to { transform: rotate(360deg); } }

/* Refined interview workspace */
.interview-page { width: min(100%, 820px); height: calc(100dvh - 58px); min-height: 420px; background: var(--bg-base); }
.prepare-overlay { background: var(--bg-base); }
.prepare-card { width: min(100% - 32px, 360px); padding: 34px 28px; border: 1px solid var(--border-default); border-radius: 16px; background: var(--bg-card); }
.prepare-card .btn-primary { margin-top: 18px; }
.load-back { display: inline-block; margin: 12px 0 0 12px; color: var(--text-secondary); }
.prepare-spinner { display: inline-block; width: 22px; height: 22px; border: 2px solid var(--border-default); border-top-color: var(--accent-primary); border-radius: 50%; animation: poll-spin .8s linear infinite; }
.prepare-eyebrow { margin: 18px 0 6px; color: var(--text-muted); font-size: 12px; }.prepare-card h2 { margin: 0; font-size: 20px; }.prepare-copy { margin: 10px 0 0; color: var(--text-secondary); font-size: 14px; line-height: 1.6; }
.interview-header { position: relative; z-index: 2; display: grid; grid-template-columns: 1fr auto 1fr; align-items: center; gap: 14px; background: var(--bg-card); }
.header-right { display: flex; align-items: center; justify-content: flex-end; gap: 8px; }
.elapsed { color: var(--text-muted); font-size: 12px; font-variant-numeric: tabular-nums; white-space: nowrap; }
.header-menu { position: relative; }
.header-menu summary { display: flex; align-items: center; justify-content: center; width: 34px; height: 34px; border-radius: 8px; color: var(--text-secondary); cursor: pointer; list-style: none; }
.header-menu summary::-webkit-details-marker { display: none; }
.header-menu summary:hover { background: var(--bg-hover); color: var(--text-primary); }
.header-menu-panel { position: absolute; right: 0; top: calc(100% + 6px); z-index: 30; min-width: 128px; padding: 6px; border: 1px solid var(--border-default); border-radius: 10px; background: var(--bg-card); box-shadow: var(--shadow-lg); }
.header-menu-item { width: 100%; padding: 8px 10px; border: 0; border-radius: 7px; background: transparent; color: var(--state-error); font: inherit; font-size: 13px; text-align: left; cursor: pointer; }
.header-menu-item:hover { background: var(--red-bg); }
.progress-track { position: relative; height: 3px; background: var(--border-default); flex-shrink: 0; }
.progress-fill { display: block; height: 100%; background: var(--accent-primary); transition: width .35s ease; }
.question-peek { display: flex; align-items: center; gap: 8px; padding: 7px 20px; border-bottom: 1px solid var(--border-default); background: var(--bg-surface); font-size: 12px; color: var(--text-secondary); flex-shrink: 0; }
.question-peek-tag { flex: 0 0 auto; padding: 1px 7px; border-radius: 999px; background: var(--accent-tint); color: var(--accent-primary); font-size: 11px; font-weight: 600; }
.question-peek-text { min-width: 0; overflow: hidden; text-overflow: ellipsis; white-space: nowrap; }
.bubble-wrap { display: flex; flex-direction: column; gap: 4px; max-width: min(76%, 620px); min-width: 0; }
.message.candidate .bubble-wrap { align-items: flex-end; }
.role-tag { font-size: 11px; font-weight: 600; color: var(--text-muted); letter-spacing: .02em; }
.message.candidate .role-tag { color: var(--text-muted); }
.bubble-wrap .bubble { max-width: 100%; }
.bubble-content.is-collapsed { display: -webkit-box; -webkit-line-clamp: 4; -webkit-box-orient: vertical; overflow: hidden; }
.bubble-expand { display: inline-block; margin-top: 8px; padding: 0; border: 0; background: transparent; color: var(--accent-primary); font: inherit; font-size: 12px; font-weight: 600; cursor: pointer; }
.bubble-expand:hover { color: var(--accent-dark); }
.interviewer-identity { display:flex; align-items:center; gap:10px; }.interviewer-identity span { display:grid; gap:2px; }.interviewer-identity strong { font-size:13px; }.interviewer-identity small { color:var(--text-muted); font-size:11px; font-weight:400; }
.interviewer-avatar { width:38px; height:38px; flex:0 0 38px; border:1px solid var(--border-default); border-radius:50%; object-fit:cover; background:var(--bg-hover); }
.exit-interview { justify-self:end; padding:7px 11px; border:1px solid var(--border-default); border-radius:8px; background:transparent; color:var(--text-secondary); font:inherit; font-size:12px; }.exit-interview:hover { color:var(--text-primary); border-color:var(--border-hover); }
.chat-area { min-height:0; padding:24px clamp(16px,4vw,34px); gap:18px; }.message .interviewer-avatar { width:34px; height:34px; flex-basis:34px; }
.bubble { max-width:min(76%,620px); padding:13px 16px; border-radius:13px; line-height:1.75; overflow-wrap:anywhere; }.interviewer .bubble { border-top-left-radius:4px; }.candidate .bubble { border-top-right-radius:4px; }
.input-area { display:block; position:sticky; bottom:0; z-index:3; padding:12px 20px max(12px,env(safe-area-inset-bottom)); background:color-mix(in srgb,var(--bg-card) 96%,transparent); }
.answer-composer { width:min(100%,760px); margin:auto; padding:8px 10px 8px 14px; border:1px solid var(--border-hover); border-radius:13px; background:var(--bg-card); box-shadow:var(--shadow-sm); }
.input-area textarea { display:block; width:100%; min-height:72px; max-height:220px; padding:8px 2px; resize:none; border:0; outline:0; background:transparent; color:var(--text-primary); line-height:1.65; overflow-y:auto; }.input-area textarea:focus { outline:0; }
.composer-footer { display:flex; align-items:center; justify-content:space-between; gap:12px; padding-top:8px; border-top:1px solid var(--border-default); }.composer-footer>span { color:var(--text-muted); font-size:11px; }.composer-footer .btn-primary { min-height:36px; padding:0 16px; border-radius:8px; box-shadow:none; }
@keyframes poll-spin { to { transform:rotate(360deg); } }
@media(max-width:700px) { .interview-page { width:100%; height:calc(100dvh - 58px); min-height:360px; }.interview-header { grid-template-columns:1fr auto; gap:8px; padding:10px 14px; }.progress { grid-column:1; grid-row:2; padding-left:48px; }.exit-interview { grid-column:2; grid-row:1 / span 2; }.chat-area { padding:18px 14px; gap:14px; }.bubble { max-width:84%; padding:11px 13px; }.input-area { padding:10px 12px max(10px,env(safe-area-inset-bottom)); }.answer-composer { padding:7px 8px 8px 12px; }.input-area textarea { min-height:64px; }.composer-footer>span { max-width:55%; line-height:1.4; } }
@media(prefers-reduced-motion:reduce) { .prepare-spinner,.poll-spinner { animation-duration:.01ms; animation-iteration-count:1; } }
</style>
