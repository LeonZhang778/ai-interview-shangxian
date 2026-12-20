<template>
  <div class="container">
    <nav class="report-back"><router-link :to="historyLink">← 面试记录</router-link><router-link to="/analysis">复盘总览</router-link></nav>
    <div v-if="loading" class="loading">加载报告中...</div>

    <div v-else-if="loadError" class="report-pending" role="alert">
      <p class="status-title">暂时无法载入报告</p>
      <p class="status-hint">请检查网络连接后重试。</p>
      <button type="button" class="btn-generate" @click="initializeReport">重新加载</button>
    </div>

    <!-- 报告已改为后台生成：未就绪时给出明确状态与重试入口。
         以前这里是 `v-else-if="report"`，而 report 被赋成 {}（空对象为真值），
         于是报告还没生成完也会渲染出一个「什么都没有」的空报告页 —— 看起来像丢数据。 -->
    <div v-else-if="reportStatus !== 'ready'" class="report-pending">
      <template v-if="reportStatus === 'failed' || pollTimedOut">
        <p class="status-title">
          {{ reportStatus === 'failed' ? '报告生成失败' : '报告生成时间较长' }}
        </p>
        <p class="status-hint">
          {{
            reportStatus === 'failed'
              ? '多半是生成时服务抖动了一下，重新生成通常就能拿到。'
              : '可能是任务排队或服务繁忙，可以重新生成一次。'
          }}
        </p>
        <button class="btn-generate" :disabled="regenerating" @click="handleRegenerate">
          {{ regenerating ? '正在重新生成...' : '重新生成报告' }}
        </button>
      </template>
      <template v-else>
        <p class="status-title">
          <span class="poll-spinner"></span>
          报告生成中<span class="dots"></span>
        </p>
        <p class="status-hint">面试刚结束，正在为你撰写评估报告，通常需要几十秒。</p>
        <p class="status-hint">这个页面会自动刷新，不用一直等着。</p>
      </template>
    </div>

    <main v-else-if="report" class="report-page">
      <header class="report-hero card">
        <div class="report-hero-top">
          <div class="score-circle">
            <template v-if="hasScore(data.overall_score)">
              <span class="score-num">{{ formatScore(data.overall_score) }}</span>
              <span class="score-label">/10</span>
            </template>
            <span v-else class="score-pending-label">未评分</span>
          </div>
          <div class="score-info">
            <p class="report-section-kicker">面试报告 · {{ formatDateTime(data.created_at) }}</p>
            <h2>{{ data.target_position || '本场面试' }}</h2>
            <div v-if="hasScore(data.overall_score)" class="hero-state-row">
              <span class="hero-state hero-state--success">
                <BaseIcon name="check" :size="13" />已完成
              </span>
              <span class="hero-tier" :class="`tier-${scoreTier(data.overall_score).tone}`">
                {{ scoreTier(data.overall_score).label }}
              </span>
            </div>
            <p class="hire-rec" v-if="report.hire_recommendation && report.hire_recommendation !== '待定'">{{ report.hire_recommendation }}</p>
          </div>
          <button v-if="report.question_scores?.length" class="report-primary-action" @click="showQuestions">查看逐题复盘 ↓</button>
        </div>
        <p v-if="!hasScore(data.overall_score)" class="report-state-note">本场暂无综合分，不计入复盘均分。已生成的反馈仍可查看。</p>
        <p v-if="report.summary" class="report-summary-copy">{{ report.summary }}</p>

        <section v-if="report.voice_summary" class="voice-summary" aria-label="语音互动概览">
          <strong>语音复盘 · {{ report.voice_summary.questions }} 题</strong>
          <span>追问 {{ report.voice_summary.probes }} 次</span>
          <span v-if="report.voice_summary.probes">已补答 {{ report.voice_summary.answered }} 次</span>
          <span>提示 {{ report.voice_summary.hints }} 次</span>
          <small>主答和补答合并评分。分享报告不附带对话时间线，但可能包含回答原文和评分引用。</small>
        </section>

        <section v-if="orderedDimensions.length" class="report-snapshot" aria-label="能力概览">
          <div class="snapshot-heading">
            <span>能力维度</span>
            <small>单项满分 10 分</small>
          </div>
          <div v-for="dimension in orderedDimensions" :key="dimension.key" class="snapshot-dimension">
            <div class="snapshot-label">
              <span>{{ dimension.label }}</span>
              <strong v-if="hasScore(dimension.score)">{{ formatScore(dimension.score) }} / 10</strong>
              <strong v-else class="snapshot-pending">评估中</strong>
            </div>
            <div v-if="hasScore(dimension.score)" class="snapshot-track"><span :style="{ width: `${Math.max(0, Math.min(100, Number(dimension.score) * 10))}%` }"></span></div>
          </div>
        </section>
      </header>

      <section class="report-next-step" v-if="report.suggestions?.length || report.weaknesses?.length">
        <div class="next-step-copy">
          <p class="report-section-kicker">建议从这里开始</p>
          <h3>{{ report.suggestions?.[0] || report.weaknesses?.[0] }}</h3>
        </div>
        <router-link to="/learning-notes/edit?type=mistake" class="report-practice-link">记录错题 <span aria-hidden="true">→</span></router-link>
      </section>

      <div class="card gap-report-card" v-if="report.skill_coverage?.length || data.gap_analysis?.resume_gaps?.length">
        <div class="gap-report-heading">
          <div>
            <h3 style="margin-bottom:4px;color:var(--accent-light)">岗位匹配与准备差距</h3>
            <p class="gap-report-hint">结合岗位要求、简历证据和本场面试表现</p>
          </div>
          <span v-if="data.gap_analysis?.overall_match_score" class="match-score">{{ data.gap_analysis.overall_match_score }}/100</span>
        </div>
        <div v-if="report.skill_coverage?.length" class="coverage-list">
          <div v-for="item in report.skill_coverage" :key="`${item.requirement_type}-${item.skill}`" class="coverage-item">
            <div class="coverage-label">
              <span>{{ item.skill }}</span>
              <span :class="['coverage-status', `status-${item.resume_status}`]">{{ coverageStatus(item.resume_status) }}</span>
            </div>
            <div class="coverage-bar"><div class="coverage-fill" :style="{ width: `${coveragePercent(item)}%` }"></div></div>
            <p v-if="item.recommendation" class="coverage-recommendation">{{ item.recommendation }}</p>
          </div>
        </div>
        <ul v-if="data.gap_analysis?.resume_gaps?.length" class="gap-report-list">
          <li v-for="gap in data.gap_analysis.resume_gaps.slice(0, 5)" :key="`${gap.skill}-${gap.reason}`">
            <strong>{{ gap.skill }}</strong><span>{{ gap.practice_action || gap.reason }}</span>
          </li>
        </ul>
      </div>

      <div class="two-col report-strengths" v-if="report.strengths?.length || report.weaknesses?.length">
        <div class="card" v-if="report.strengths?.length">
          <h3 class="report-strength-title strength-title">做得好的地方</h3>
          <ul><li v-for="(item, i) in report.strengths" :key="i">{{ item }}</li></ul>
          <router-link to="/learning-notes" class="strength-foot-link">去学习笔记整理这些亮点 <BaseIcon name="arrow-right" :size="13" /></router-link>
        </div>
        <div class="card" v-if="report.weaknesses?.length">
          <h3 class="report-strength-title weakness-title">值得加强</h3>
          <ul><li v-for="(item, i) in report.weaknesses" :key="i">{{ item }}</li></ul>
          <router-link to="/mistakes" class="strength-foot-link">查看我的错题 <BaseIcon name="arrow-right" :size="13" /></router-link>
        </div>
      </div>

      <!-- 逐题复盘：移到「值得加强」之后、「更多练习建议」之前，默认展开；标题带分数摘要与分数点 -->
      <details ref="questions" class="card report-details report-details--questions" v-if="report.question_scores?.length" open>
        <summary>
          <span class="details-title">逐题复盘（{{ report.question_scores.length }} 题）</span>
          <span v-if="questionSummaryText" class="details-meta">{{ questionSummaryText }}</span>
          <span class="details-dots" aria-hidden="true">
            <span
              v-for="(q, i) in report.question_scores"
              :key="i"
              :class="['details-dot', `details-dot--${questionDotTone(q)}`]"
              :title="`Q${i + 1} ${hasScore(q.score) ? formatScore(q.score) + ' 分' : evaluationScoreStatus(q.evaluation)}`"
            ></span>
          </span>
          <BaseIcon name="chevron-down" :size="16" class="details-chevron" />
        </summary>
        <p class="details-hint">展开原答，对照每道题的反馈和评分依据。</p>
        <div class="report-detail-content">
          <div v-for="(q, i) in report.question_scores" :key="i" class="q-score-item">
            <div class="q-score-header">
              <span class="q-index">Q{{ i + 1 }}</span><span class="q-text">{{ q.question }}</span>
              <span v-if="hasScore(q.score)" class="q-score" :style="{ color: q.score >= 7 ? 'var(--state-success)' : q.score >= 5 ? 'var(--state-warning)' : 'var(--state-error)' }">
                {{ formatScore(q.score) }}<small> / 10</small>
                <em :class="`tier-${scoreTier(q.score).tone}`">{{ scoreTier(q.score).label }}</em>
              </span>
              <span v-else class="q-score q-score-pending">{{ evaluationScoreStatus(q.evaluation) }}</span>
            </div>
            <div v-if="hasScore(q.score)" class="q-bar"><div class="q-bar-fill" :style="{ width: (q.score * 10) + '%', background: q.score >= 7 ? 'var(--state-success)' : q.score >= 5 ? 'var(--state-warning)' : 'var(--state-error)' }"></div></div>
            <VoiceReview v-if="q.source_status === 'validated' && q.voice_review?.turns?.length" :review="q.voice_review" />
            <details v-else-if="q.source_status === 'validated' && q.answer" class="report-evaluation-details original-answer">
              <summary>查看我的原答</summary>
              <p>{{ q.answer }}</p>
            </details>
            <p v-else class="q-feedback">暂无可核对的原答</p>
            <p v-if="q.feedback" class="q-feedback">{{ q.feedback }}</p>
            <details v-if="q.evaluation?.dimension_scores?.length" class="report-evaluation-details">
              <summary>查看评分依据</summary>
              <div v-for="dimension in q.evaluation.dimension_scores" :key="`${i}-${dimension.key}`" class="report-evaluation-dimension">
                <div class="coverage-label"><span>{{ dimension.name || dimension.key }}</span><strong>{{ dimension.score }}/{{ dimension.max_score || 10 }}</strong></div>
                <blockquote v-for="evidence in dimension.evidence" :key="`${i}-${dimension.key}-${evidence.start}`">“{{ evidence.quote }}”</blockquote>
                <p v-if="dimension.missing_evidence?.length" class="coverage-recommendation">未覆盖：{{ dimension.missing_evidence.map(item => item.description).join('；') }}</p>
                <p v-if="dimension.improvement_actions?.length" class="coverage-recommendation">建议：{{ dimension.improvement_actions.join('；') }}</p>
              </div>
            </details>
          </div>
        </div>
      </details>

      <div class="card report-suggestions" v-if="report.suggestions?.length > 1">
        <h3 class="report-card-title">更多练习建议</h3>
        <ul><li v-for="(item, i) in report.suggestions.slice(1)" :key="i">{{ item }}</li></ul>
      </div>

      <!-- 保存与分享：4 个同权重实心按钮收敛为「1 主操作 + 1 个分享/保存菜单」 -->
      <section class="report-tools">
        <div class="report-tools-heading">
          <p class="report-section-kicker">带走这份报告</p>
          <h2>保存与分享</h2>
          <p class="report-tools-hint">导出 Word、生成分享链接或二维码、保存到学习笔记，都收在下面的菜单里。</p>
        </div>
        <div class="report-tools-bar">
          <button type="button" class="tools-trigger" :aria-expanded="toolsOpen" aria-controls="report-tools-panel" @click="toolsOpen = !toolsOpen">
            <BaseIcon name="share" :size="16" /> 分享 / 保存 / 导出
            <BaseIcon name="chevron-down" :size="15" :class="['tools-trigger-chevron', { open: toolsOpen }]" />
          </button>

        </div>

        <div id="report-tools-panel" v-show="toolsOpen" class="report-tools-grid">
          <!-- 分享链接 -->
          <div class="card share-link-panel">
            <h3 class="report-card-title"><BaseIcon name="link" :size="16" /> 分享报告</h3>
            <p class="report-panel-description">生成链接，让朋友或导师查看你的面试表现</p>
            <div v-if="isShared && shareToken" class="share-link-box">
              <div class="share-link-url">
                <input :value="shareUrl" readonly class="share-input" aria-label="分享链接" />
                <button @click="copyShareLink" class="btn-copy" :class="{ copied: copyStatus === 'done' }">
                  {{ copyStatus === 'done' ? '已复制' : '复制' }}
                </button>
              </div>
              <button @click="handleUnshare" class="btn-unshare">取消分享</button>
            </div>
            <button v-else @click="handleShareLink" class="btn-generate" :disabled="shareLinkStatus === 'loading'">
              {{ shareLinkStatus === 'loading' ? '生成中...' : '生成分享链接' }}
            </button>
          </div>

          <!-- 二维码 -->
          <div class="card qr-panel">
            <h3 class="report-card-title"><BaseIcon name="grid" :size="16" /> 二维码分享</h3>
            <p class="report-panel-description">生成一张二维码，手机扫码即可查看这份报告</p>
            <button @click.stop="handleShowQRCode" class="btn-generate" :disabled="shareStatus === 'generating'">
              {{ shareStatus === 'generating' ? '生成中...' : '生成二维码分享' }}
            </button>
          </div>

          <!-- 保存到学习笔记 -->
          <div class="card save-note-panel">
            <h3 class="report-card-title"><BaseIcon name="file-text" :size="16" /> 保存到学习笔记</h3>
            <p class="report-panel-description">生成复盘笔记草稿，含逐题记录、错题标记和 AI 改进建议</p>
            <button @click="handleSaveToNote" class="btn-generate" :disabled="noteStatus === 'loading'">
              {{ noteStatus === 'loading' ? '生成中...' : '生成学习笔记' }}
            </button>
            <p v-if="noteMessage" :class="['note-msg', noteMessageType]">{{ noteMessage }}</p>
          </div>

          <!-- 导出 Word -->
          <div class="card export-panel">
            <h3 class="report-card-title"><BaseIcon name="download" :size="16" /> 导出 Word</h3>
            <p class="report-panel-description">下载可离线阅读、可继续编辑的报告文档</p>
            <button @click.stop="handleExportDocx" class="btn-generate" :disabled="exportStatus === 'loading'">
              {{ exportStatus === 'loading' ? '导出中...' : '导出 Word' }}
            </button>
          </div>
        </div>
        <p v-if="exportMessage" :class="['note-msg', exportMessageType, 'tools-export-msg']">{{ exportMessage }}</p>
      </section>

      <!-- 相关笔记推荐：紧凑两行 + 日期 + 与薄弱点关联；无匹配也给出下一步 -->
      <div class="card recommend-note-panel">
        <div class="recommend-head">
          <div>
            <h3 class="report-card-title">相关笔记推荐</h3>
            <p class="report-panel-description">
              <template v-if="recommendNotes.length">根据本次薄弱点，推荐你已沉淀过的相关笔记</template>
              <template v-else>暂无匹配的相关笔记，可以把这份报告保存成学习笔记</template>
            </p>
          </div>
          <router-link to="/learning-notes" class="recommend-all">全部笔记 <BaseIcon name="arrow-right" :size="13" /></router-link>
        </div>
        <div v-if="recommendNotes.length" class="recommend-note-list">
          <button
            v-for="note in recommendNotes"
            :key="note.id"
            type="button"
            class="recommend-note-item"
            @click="router.push(`/learning-notes/${note.id}`)"
          >
            <span class="recommend-note-main">
              <strong>{{ note.title }}</strong>
              <small>{{ note.tags || typeLabel(note.note_type) }}<template v-if="note.created_at"> · {{ formatDate(note.created_at) }}</template></small>
            </span>

            <span class="recommend-note-open">查看笔记 <BaseIcon name="arrow-right" :size="12" /></span>
          </button>
        </div>
        <div v-else class="recommend-empty">
          <p>本次薄弱点：<strong>{{ weakestDimension ? weakestDimension.label : '暂无维度数据' }}</strong>。还没有对应笔记。</p>
          <button type="button" class="recommend-empty-cta" @click="handleSaveToNote" :disabled="noteStatus === 'loading'">
            {{ noteStatus === 'loading' ? '生成中...' : '生成学习笔记' }}
          </button>
        </div>
      </div>

      <!-- 页脚：只保留导航，不再放第二个主按钮 -->
      <footer class="report-footer-actions">
        <router-link :to="historyLink" class="btn-secondary">返回面试记录</router-link>
        <router-link to="/analysis" class="btn-secondary">复盘总览</router-link>
      </footer>

      <!-- 二维码分享弹窗 -->
      <Teleport to="body">
        <div v-if="qrCodeDataUrl" class="preview-overlay" @click.self="closeQRCode">
          <div class="preview-modal qrcode-modal">
            <div class="preview-header">
              <span>扫码查看报告</span>
      <button class="preview-close" aria-label="关闭二维码" @click="closeQRCode"><BaseIcon name="x" :size="16" /></button>
            </div>
            <div class="preview-body">
              <img :src="qrCodeDataUrl" class="qrcode-img" alt="报告分享二维码" />
            </div>
            <div class="preview-footer">
              <a :href="qrCodeDataUrl" download="interview-report-qrcode.png" class="btn-primary" style="display:block;padding:10px 20px;color:white;border-radius:8px;text-decoration:none;font-size:14px;text-align:center">下载二维码</a>
            </div>
          </div>
        </div>
      </Teleport>
    </main>

    <div v-else class="card" style="text-align:center;padding:60px;max-width:500px;margin:60px auto;color:var(--text-muted)">
      <p>报告加载失败</p>
      <router-link to="/dashboard" style="margin-top:12px;display:inline-block">返回首页</router-link>
    </div>
  </div>
</template>

<script setup>
import { hasScore, formatScore, scoreTier } from '../utils/score'
import { formatDate, formatDateTime } from '../utils/format'
import QRCode from 'qrcode'
import { ref, onMounted, onUnmounted, computed } from 'vue'
import { useRoute, useRouter } from 'vue-router'
import { getReport, shareInterview, unshareInterview, exportReportDocx, regenerateReport } from '../api/interview'
import { generateFromInterview, recommendForInterview } from '../api/learningNote'
import BaseIcon from '../components/BaseIcon.vue'
import VoiceReview from '../components/VoiceReview.vue'

const route = useRoute()
const router = useRouter()
const interviewId = route.params.id
const data = ref(null)
const report = ref(null)
const loading = ref(true)
const loadError = ref(false)
const qrCodeDataUrl = ref(null)
const shareStatus = ref('idle')
const shareLinkStatus = ref('idle')
const shareToken = ref(null)
const isShared = ref(false)
const copyStatus = ref('idle')
const noteStatus = ref('idle')
const noteMessage = ref('')
const noteMessageType = ref('')
const exportStatus = ref('idle')
const exportMessage = ref('')
const exportMessageType = ref('')
const recommendNotes = ref([])

function coverageStatus(status) {
  return { matched: '简历已覆盖', partial: '证据不完整', missing: '简历未发现', unknown: '待确认' }[status] || '待确认'
}

const historyLink = computed(() => ({
  path: '/analysis/history', query: { days: route.query.days, position: route.query.position },
}))
const questions = ref(null)
const toolsOpen = ref(false)
const orderedDimensions = computed(() => Object.entries(report.value?.dimension_scores || {})
  .map(([key, score]) => ({ key, label: dimensionLabel(key), score })))
const weakestDimension = computed(() => orderedDimensions.value.filter(d => hasScore(d.score))
  .sort((a, b) => a.score - b.score)[0])
const questionSummaryText = computed(() => {
  const items = report.value?.question_scores || []
  return `已评分 ${items.filter(q => hasScore(q.score)).length} 题`
})
function questionDotTone(q) {
  return scoreTier(q.score).tone
}
function showQuestions() {
  questions.value.open = true
  questions.value.scrollIntoView({ block: 'start' })
}

function evaluationScoreStatus(evaluation) {
  return evaluation?.status === 'failed' ? '评估失败' : '评估中'
}

function dimensionLabel(key) {
  return {
    technical_accuracy: '技术准确性',
    reasoning: '分析与推理',
    evidence: '项目证据',
    communication: '表达与结构'
  }[key] || key
}

function coveragePercent(item) {
  if (typeof item.interview_score === 'number') return Math.max(8, Math.min(100, item.interview_score * 10))
  return { matched: 72, partial: 45, missing: 18, unknown: 30 }[item.resume_status] || 30
}

// 报告就绪状态：报告已改为后台生成，进到本页时可能还在生成中。
// 未就绪时不再渲染空报告，而是显示状态并轮询，直到 ready 或 failed。
const reportStatus = ref('ready')
const regenerating = ref(false)
const pollTimedOut = ref(false)

const REPORT_POLL_INTERVAL_MS = 3000
// 约 2 分钟。超时后仍留在“生成中”界面但给出人工重试入口 ——
// 后端对重新生成有节流，重复请求不会造成任务风暴。
const REPORT_POLL_MAX_TICKS = 40
let reportPollTimer = null
let reportPollTicks = 0

function stopReportPolling() {
  if (reportPollTimer) {
    clearInterval(reportPollTimer)
    reportPollTimer = null
  }
}

function startReportPolling() {
  if (reportPollTimer) return
  reportPollTicks = 0
  pollTimedOut.value = false
  reportPollTimer = setInterval(async () => {
    reportPollTicks += 1
    if (reportPollTicks > REPORT_POLL_MAX_TICKS) {
      stopReportPolling()
      pollTimedOut.value = true
      return
    }
    try {
      const res = await getReport(interviewId)
      data.value = res
      reportStatus.value = res.report_status || 'ready'
      if (reportStatus.value === 'ready') {
        report.value = res.report || {}
        stopReportPolling()
        await loadRecommendNotes()
      }
    } catch (e) {
      console.error('轮询报告状态失败:', e)
    }
  }, REPORT_POLL_INTERVAL_MS)
}

async function handleRegenerate() {
  if (regenerating.value) return
  regenerating.value = true
  try {
    await regenerateReport(interviewId)
    reportStatus.value = 'pending'
    startReportPolling()
  } catch (e) {
    console.error('重新生成报告失败:', e)
    exportMessage.value = '重新生成失败：' + (e.message || '请稍后再试')
    exportMessageType.value = 'error'
  } finally {
    regenerating.value = false
  }
}

async function loadReport() {
  const res = await getReport(interviewId)
  data.value = res
  reportStatus.value = res.report_status || 'ready'
  if (reportStatus.value === 'ready') {
    report.value = res.report || {}
    await loadRecommendNotes()
    // 如果已有分享token
    if (res.share_token) {
      shareToken.value = res.share_token
      isShared.value = true
    }
  } else {
    report.value = null
    startReportPolling()
  }
}

const shareUrl = computed(() => {
  if (!shareToken.value) return ''
  return `${window.location.origin}/shared/${shareToken.value}`
})

async function initializeReport() {
  loading.value = true
  loadError.value = false
  try {
    await loadReport()
  } catch (e) {
    console.error(e)
    loadError.value = true
  } finally {
    loading.value = false
  }
}

onMounted(initializeReport)

onUnmounted(stopReportPolling)

function typeLabel(type) {
  const map = { review: '复盘', mistake: '错题', experience: '面经', material: '资料', note: '笔记' }
  return map[type] || '笔记'
}

async function loadRecommendNotes() {
  const keywords = [
    ...(report.value?.weaknesses || []),
    ...(report.value?.suggestions || []),
  ].slice(0, 8)
  if (!keywords.length) return
  try {
    const res = await recommendForInterview(keywords, 5)
    recommendNotes.value = res.items || []
  } catch (e) {
    console.error('加载相关笔记推荐失败', e)
  }
}

async function handleShowQRCode() {
  if (shareStatus.value === 'generating') return
  shareStatus.value = 'generating'
  try {
    let token = shareToken.value
    // 二维码分享需要公开 token 才能让对方扫码访问；没有就先创建。
    // 注意：这里不写回 shareToken/isShared —— 「分享链接」面板有独立的显式开关，
    // 用户没点那边就不该被这边的操作隐式改成「已分享」。
    if (!token) {
      const res = await shareInterview(interviewId)
      token = res.share_token
    }

    qrCodeDataUrl.value = await QRCode.toDataURL(`${window.location.origin}/shared/${token}`, {
      width: 480,
      margin: 2,
      errorCorrectionLevel: 'H',
      color: { dark: '#141414', light: '#ffffff' }
    })
    shareStatus.value = 'idle'
  } catch (e) {
    console.error(e)
    shareStatus.value = 'idle'
  }
}

function closeQRCode() {
  qrCodeDataUrl.value = null
}

async function handleShareLink() {
  if (shareLinkStatus.value === 'loading') return
  shareLinkStatus.value = 'loading'
  try {
    const res = await shareInterview(interviewId)
    shareToken.value = res.share_token
    isShared.value = true
    shareLinkStatus.value = 'done'
  } catch (e) {
    console.error(e)
    shareLinkStatus.value = 'idle'
  }
}

async function handleUnshare() {
  try {
    await unshareInterview(interviewId)
    shareToken.value = null
    isShared.value = false
  } catch (e) {
    console.error(e)
  }
}

async function copyShareLink() {
  if (!shareUrl.value) return
  try {
    await navigator.clipboard.writeText(shareUrl.value)
    copyStatus.value = 'done'
    setTimeout(() => { copyStatus.value = 'idle' }, 2000)
  } catch {
    // Fallback
    const input = document.createElement('input')
    input.value = shareUrl.value
    document.body.appendChild(input)
    input.select()
    document.execCommand('copy')
    document.body.removeChild(input)
    copyStatus.value = 'done'
    setTimeout(() => { copyStatus.value = 'idle' }, 2000)
  }
}

async function handleSaveToNote() {
  if (noteStatus.value === 'loading') return
  noteStatus.value = 'loading'
  noteMessage.value = ''
  try {
    const res = await generateFromInterview({
      interview_id: interviewId,
      note_type: 'review',
    })
    noteMessage.value = res.message || '学习笔记草稿已生成'
    noteMessageType.value = 'success'
    // 若返回笔记 id，3 秒后跳转或保留查看链接
    if (res.id) {
      setTimeout(() => {
        router.push(`/learning-notes/${res.id}`)
      }, 1500)
    }
  } catch (e) {
    noteMessage.value = e.response?.data?.detail || '生成失败，请重试'
    noteMessageType.value = 'error'
  } finally {
    noteStatus.value = 'idle'
  }
}

async function handleExportDocx() {
  if (exportStatus.value === 'loading') return
  exportStatus.value = 'loading'
  exportMessage.value = ''
  try {
    await exportReportDocx(interviewId)
    exportMessage.value = 'Word 报告已开始下载'
    exportMessageType.value = 'success'
  } catch (e) {
    exportMessage.value = e.message || '导出失败，请稍后重试'
    exportMessageType.value = 'error'
  } finally {
    exportStatus.value = 'idle'
  }
}
</script>

<style scoped>
.loading {
  text-align: center;
  padding: 80px;
  color: var(--text-muted);
}

/* 报告生成中 / 生成失败：把状态说清楚，并给一个明确的动作 */
.report-pending {
  max-width: 480px;
  margin: 90px auto;
  text-align: center;
  display: flex;
  flex-direction: column;
  align-items: center;
  gap: 10px;
}
.status-title {
  display: flex;
  align-items: center;
  justify-content: center;
  gap: 8px;
  font-size: 17px;
  font-weight: 600;
  color: var(--text-primary);
  margin: 0;
}
.status-hint { font-size: 13px; color: var(--text-muted); margin: 0; line-height: 1.7; }
.poll-spinner {
  width: 14px;
  height: 14px;
  border-radius: 50%;
  flex-shrink: 0;
  border: 2px solid var(--border-default);
  border-top-color: var(--accent-primary);
  animation: poll-spin .8s linear infinite;
}
@keyframes poll-spin { to { transform: rotate(360deg); } }
.dots::after { content: ''; animation: poll-dots 1.5s steps(4, end) infinite; }
@keyframes poll-dots {
  0% { content: ''; }
  25% { content: '.'; }
  50% { content: '..'; }
  75% { content: '...'; }
}
.score-card {
  display: flex;
  align-items: center;
  gap: 24px;
}
.score-circle {
  width: 90px;
  height: 90px;
  border-radius: 50%;
  background: var(--accent-primary);
  display: flex;
  align-items: center;
  justify-content: center;
  flex-shrink: 0;
  box-shadow: var(--shadow-sm);
}
.score-num {
  font-size: 32px;
  font-weight: 700;
  color: white;
}
.score-pending-label { color: white; font-size: 13px; font-weight: 600; white-space: nowrap; }
.score-label {
  font-size: 14px;
  color: rgba(255,255,255,0.7);
}
.score-info h2 {
  font-family: "Noto Sans SC", sans-serif;
  font-size: 20px;
  margin-bottom: 4px;
  color: var(--text-primary);
}
.hire-rec {
  font-size: 14px;
  color: var(--text-muted);
  margin-top: 4px;
}
.gap-report-heading { display:flex; align-items:flex-start; justify-content:space-between; gap:12px; }
.gap-report-hint { margin:0; color:var(--text-muted); font-size:12px; }
.match-score { flex-shrink:0; color:var(--accent-light); font-size:18px; font-weight:700; }
.coverage-list { display:flex; flex-direction:column; gap:14px; margin-top:16px; }
.coverage-label { display:flex; justify-content:space-between; gap:10px; font-size:13px; color:var(--text-secondary); }
.coverage-status { font-size:12px; color:var(--text-muted); }
.coverage-status.status-matched { color:var(--state-success); }
.coverage-status.status-partial { color:var(--state-warning); }
.coverage-status.status-missing { color:var(--state-error); }
.coverage-bar { height:7px; margin-top:6px; border-radius:4px; background:var(--bg-hover); overflow:hidden; }
.coverage-fill { height:100%; border-radius:inherit; background:var(--accent-primary); transition:width .4s ease; }
.coverage-recommendation { margin:5px 0 0; color:var(--text-muted); font-size:12px; line-height:1.6; }
.report-dimension-row { margin-top:14px; }
.report-evaluation-details { margin-top:8px; padding-top:8px; border-top:1px solid var(--border-default); font-size:12px; }
.report-evaluation-details summary { cursor:pointer; color:var(--accent-light); }
.report-evaluation-dimension { margin-top:10px; padding-top:8px; border-top:1px solid var(--border-default); }
.report-evaluation-dimension blockquote { margin:5px 0; padding:5px 8px; border-left:2px solid var(--accent-primary); color:var(--text-secondary); line-height:1.6; }
.gap-report-list { list-style:none; padding:0; margin:16px 0 0; }
.gap-report-list li { display:flex; gap:8px; font-size:13px; line-height:1.7; padding-top:7px; color:var(--text-secondary); }
.gap-report-list li strong { flex:0 0 auto; color:var(--text-primary); }
.two-col {
  display: grid;
  grid-template-columns: 1fr 1fr;
  gap: 16px;
}
ul {
  list-style: none;
  padding: 0;
}
ul li {
  font-size: 14px;
  line-height: 1.8;
  padding-left: 16px;
  position: relative;
  color: var(--text-secondary);
}
ul li::before {
  content: '•';
  position: absolute;
  left: 0;
  color: var(--text-muted);
}
.q-score-item {
  margin-bottom: 14px;
}
.q-score-header {
  display: flex;
  align-items: center;
  gap: 10px;
  margin-bottom: 6px;
  font-size: 14px;
  color: var(--text-primary);
}
.q-index {
  background: rgba(128, 128, 128,0.1);
  padding: 2px 8px;
  border-radius: 4px;
  font-weight: 600;
  font-size: 12px;
  color: var(--accent-purple);
}
.q-text {
  flex: 1;
  overflow: hidden;
  text-overflow: ellipsis;
  white-space: nowrap;
  color: var(--text-secondary);
}
.q-score {
  font-weight: 700;
  font-size: 16px;
  color: var(--text-primary);
}
.q-score-pending { color: var(--text-muted); font-size: 12px; font-weight: 500; }
.q-bar {
  height: 6px;
  background: var(--bg-hover);
  border-radius: 3px;
  overflow: hidden;
}
.q-bar-fill {
  height: 100%;
  border-radius: 3px;
  transition: width 0.5s ease;
}

.btn-share {
  background: var(--accent-primary); color: var(--on-accent);
  border: none;
  font-size: 14px;
  font-weight: 600;
  cursor: pointer;
  transition: all 0.3s;
}
.btn-share:hover {
  transform: translateY(-1px);
  box-shadow: var(--shadow-sm);
}
.btn-export-docx {
  background: var(--accent-primary); color: var(--on-accent);
  border: none;
  font-size: 14px;
  font-weight: 600;
  cursor: pointer;
  transition: all 0.3s;
}
.btn-export-docx:hover {
  transform: translateY(-1px);
  box-shadow: var(--shadow-sm);
}
.btn-export-docx:disabled {
  opacity: 0.6;
  cursor: not-allowed;
  transform: none;
}

/* Share link panel */
.share-link-panel {
  background: rgba(128, 128, 128, 0.08);
  border: 1px solid rgba(128, 128, 128, 0.2);
}
.share-link-box {
  display: flex;
  flex-direction: column;
  gap: 10px;
}
.share-link-url {
  display: flex;
  gap: 8px;
}
.share-input {
  flex: 1;
  padding: 10px 14px;
  background: rgba(0, 0, 0, 0.3);
  border: 1px solid rgba(255, 255, 255, 0.1);
  border-radius: 8px;
  color: var(--text-primary);
  font-size: 13px;
  outline: none;
}
.btn-copy {
  padding: 10px 18px;
  background: rgba(128, 128, 128, 0.3);
  border: 1px solid rgba(128, 128, 128, 0.5);
  border-radius: 8px;
  color: var(--accent-light);
  font-size: 13px;
  font-weight: 600;
  cursor: pointer;
  transition: all 0.2s;
  white-space: nowrap;
}
.btn-copy:hover {
  background: rgba(128, 128, 128, 0.5);
}
.btn-copy.copied {
  background: rgba(128, 128, 128, 0.3);
  border-color: rgba(128, 128, 128, 0.5);
  color: var(--text-secondary);
}
.btn-unshare {
  align-self: flex-end;
  padding: 6px 14px;
  background: transparent;
  border: 1px solid rgba(128, 128, 128, 0.3);
  border-radius: 6px;
  color: var(--text-secondary);
  font-size: 12px;
  cursor: pointer;
  transition: all 0.2s;
}
.btn-unshare:hover {
  background: rgba(128, 128, 128, 0.1);
}
.btn-generate {
  padding: 12px 24px;
  background: var(--accent-primary);
  border: none;
  border-radius: 8px;
  color: var(--on-accent);
  font-size: 14px;
  font-weight: 600;
  cursor: pointer;
  transition: all 0.3s;
}
.btn-generate:hover {
  transform: translateY(-1px);
  box-shadow: var(--shadow-sm);
}
.btn-generate:disabled {
  opacity: 0.6;
  cursor: not-allowed;
  transform: none;
}

/* 保存到学习笔记 */
.save-note-panel {
  margin-top: 16px;
}
.note-msg {
  margin-top: 12px;
  font-size: 13px;
  font-weight: 500;
}
.note-msg.success { color: var(--state-success); }
.note-msg.error { color: var(--state-error); }
.recommend-note-list {
  display: grid;
  gap: 10px;
}
.recommend-note-item {
  display: grid;
  gap: 4px;
  width: 100%;
  padding: 12px;
  border: 1px solid rgba(255,255,255,0.08);
  border-radius: 8px;
  background: rgba(255,255,255,0.04);
  color: var(--text-secondary);
  text-align: left;
  cursor: pointer;
  transition: all 0.2s;
}
.recommend-note-item:hover {
  border-color: rgba(128, 128, 128,0.35);
  background: rgba(128, 128, 128,0.08);
}
.recommend-note-item span,
.recommend-note-item small {
  min-width: 0;
  overflow: hidden;
  text-overflow: ellipsis;
  white-space: nowrap;
}
.recommend-note-item span {
  color: var(--text-primary);
  font-size: 14px;
  font-weight: 600;
}
.recommend-note-item small {
  color: var(--text-muted);
  font-size: 12px;
}

/* 截图预览弹窗 */
.preview-overlay {
  position: fixed;
  inset: 0;
  padding: 24px;
  background: rgba(10, 10, 10, .82);
  backdrop-filter: none;
  display: flex;
  align-items: flex-start;
  justify-content: center;
  overflow-y: auto;
  z-index: 9999;
}
.preview-modal {
  background: var(--bg-surface);
  border: 1px solid var(--border-default);
  border-radius: 8px;
  max-width: 560px;
  width: min(560px, 100%);
  max-height: calc(100vh - 48px);
  overflow: auto;
  margin: auto 0;
  min-width: 0;
  box-shadow: var(--shadow-sm);
}
.preview-header {
  display: flex;
  align-items: center;
  justify-content: space-between;
  padding: 18px 22px;
  font-size: 17px;
  font-weight: 700;
  color: var(--text-primary);
  border-bottom: 1px solid var(--border-default);
}
.preview-close {
  width: 32px;
  height: 32px;
  border-radius: 50%;
  background: var(--bg-hover);
  border: 0;
  font-size: 22px;
  color: var(--text-muted);
  cursor: pointer;
}
.preview-close:hover { color: var(--text-primary); background: var(--border-default); }
.preview-body { padding: 22px; display: flex; justify-content: center; background: var(--bg-input); min-width: 0; overflow: auto; }
/* 二维码弹窗：只展示一个二维码，不做整页卡片截图（原先是 html2canvas 渲染 420px 卡片）。 */
.qrcode-modal { max-width: 400px; width: min(400px, 100%); }
.qrcode-img {
  display: block;
  width: min(260px, 100%);
  height: auto;
  aspect-ratio: 1;
  object-fit: contain;
  max-width: 100%;
  max-height: min(60vh, 320px);
  padding: 12px;
  background: #ffffff;
  border-radius: 8px;
  box-shadow: var(--shadow-sm);
}
.preview-footer { display: flex; gap: 12px; padding: 18px 22px; border-top: 1px solid var(--border-default); justify-content: stretch; }
.preview-footer > * { flex: 1; text-align: center; }
@media (max-width: 520px) {
  .two-col { grid-template-columns: 1fr; }
  .preview-overlay { padding: 12px; }
  .preview-footer { flex-direction: column; }
}


/* Editorial report layout: clear verdict, one next step, evidence on demand. */
.report-page { width:min(100% - 32px, 920px); margin:0 auto 56px; }
.report-page .card { margin-top:14px; padding:22px 24px; }
.report-page .report-hero { margin:0; padding:26px 30px; border-radius:18px; background:linear-gradient(135deg,var(--bg-surface) 0%,color-mix(in srgb,var(--accent-primary) 7%,var(--bg-surface)) 100%); }
.report-hero-top { display:flex; align-items:center; gap:18px; }
.report-hero .score-circle { width:76px; height:76px; border-radius:18px; }
.report-hero .score-num { font-size:28px; }
.report-hero .score-info { flex:1; min-width:0; }
.report-hero .score-info h2 { margin:0; font-size:23px; letter-spacing:-.03em; }
.report-hero .report-section-kicker { margin:0 0 5px; }
.report-hero .hire-rec { margin:5px 0 0; }
.report-primary-action { display:inline-flex; align-items:center; gap:10px; padding:12px 16px; border-radius:10px; color: var(--on-accent); background:var(--accent-primary); text-decoration:none; font-size:13px; font-weight:700; white-space:nowrap; transition:transform .18s,box-shadow .18s; }
.report-primary-action:hover { transform:translateY(-1px); box-shadow:var(--shadow-sm); }
.report-primary-action span,.report-practice-link span { font-size:17px; }
.voice-summary { display:flex; flex-wrap:wrap; align-items:baseline; gap:6px 18px; margin-top:16px; font-size:14px; color:var(--text-secondary); }
.voice-summary strong { color:var(--text-primary); }
.voice-summary small { flex-basis:100%; color:var(--text-muted); line-height:1.6; }
.report-summary-copy { margin:20px 0 0; padding-top:18px; border-top:1px solid var(--border-default); color:var(--text-secondary); font-size:14px; line-height:1.85; }
.report-snapshot { display:grid; grid-template-columns:repeat(auto-fit,minmax(150px,1fr)); gap:14px 22px; margin-top:20px; }
.snapshot-label { display:flex; justify-content:space-between; gap:8px; color:var(--text-secondary); font-size:12px; }
.snapshot-label strong { color:var(--text-primary); font-variant-numeric:tabular-nums; }
.snapshot-track { height:5px; margin-top:7px; border-radius:99px; overflow:hidden; background:var(--bg-hover); }
.snapshot-track span { display:block; height:100%; border-radius:inherit; background:var(--accent-primary); }
.report-section-kicker { margin:0 0 7px; color:var(--accent-primary); font-size:11px; font-weight:700; letter-spacing:.06em; }
.report-next-step { display:flex; align-items:center; justify-content:space-between; gap:24px; margin-top:14px; padding:20px 22px; border:1px solid color-mix(in srgb,var(--accent-primary) 22%,var(--border-default)); border-left:3px solid var(--accent-primary); border-radius:14px; background:color-mix(in srgb,var(--accent-primary) 5%,var(--bg-surface)); }
.report-next-step h3 { margin:0; color:var(--text-primary); font-size:15px; line-height:1.7; }
.next-step-copy { min-width:0; }
.report-practice-link { display:inline-flex; align-items:center; gap:8px; flex:none; padding:10px 13px; border-radius:9px; color:var(--accent-primary); background:var(--bg-surface); font-size:13px; font-weight:700; text-decoration:none; }
.report-strengths { margin-top:14px; align-items:start; }
.report-strengths .card { margin:0; height:auto; padding:22px 24px; }
.report-strength-title { margin:0 0 10px; font-size:17px; line-height:1.45; }
.strength-title { color:var(--green); }
.weakness-title { color:var(--red); }
.report-page .report-strengths ul,.report-page > .card ul { margin:10px 0 0; }
.report-page .report-strengths li + li,.report-page > .card:not(.gap-report-card) li + li { margin-top:6px; }
.report-card-title { margin:0 0 10px; color:var(--accent-light); font-size:17px; line-height:1.45; }
.report-panel-description { margin:0 0 16px; color:var(--text-muted); font-size:14px; line-height:1.7; }
.report-suggestions,.recommend-note-panel { padding:22px 24px; }
.report-details { padding:16px 18px; border-radius:13px; }
.report-details > summary { cursor:pointer; color:var(--text-primary); font-size:14px; font-weight:650; list-style:none; }
.report-details > summary::-webkit-details-marker { display:none; }
.report-detail-content { margin-top:14px; }
.report-detail-content h3 { margin:0 0 10px; color:var(--text-primary); font-size:14px; }
.q-score-item { padding:12px 0; border-top:1px solid var(--border-default); }
.q-score-header { align-items:flex-start; }
.q-text { white-space:normal; overflow:visible; text-overflow:clip; line-height:1.65; }
.report-tools { margin-top:30px; }
.report-tools-heading { margin:0 0 12px; }
.report-tools-heading h2 { margin:0; color:var(--text-primary); font-size:19px; }
.report-tools-grid { display:grid; grid-template-columns:repeat(2,minmax(0,1fr)); gap:14px; }
.report-tools-grid .card { display:flex; flex-direction:column; align-items:flex-start; margin:0; padding:22px 24px; border:1px solid var(--border-default); border-radius:14px; background:var(--bg-card); }
.report-tools-grid h3 { display:flex; align-items:center; gap:9px; }
.report-tools-grid .btn-generate { margin-top:auto; }
.recommend-note-panel .report-panel-description { margin-bottom:14px; }
.report-footer-actions { display:flex; flex-wrap:wrap; align-items:center; justify-content:center; gap:10px; margin:22px 0 0; padding-top:18px; border-top:1px solid var(--border-default); }
.report-footer-actions .btn-export-docx,.report-footer-actions .btn-share,.report-footer-actions .btn-secondary { min-height:42px; padding:10px 16px; border-radius:9px; margin:0; }
.report-footer-actions .note-msg { flex-basis:100%; }
@media(max-width:640px) {
  .report-page { width:calc(100% - 24px); margin:0 auto 36px; }
  .report-page .card,.report-strengths .card,.report-tools-grid .card,.report-suggestions,.recommend-note-panel { padding:18px; }
  .report-page .report-hero { padding:18px; border-radius:14px; }
  .report-hero-top { flex-wrap:wrap; gap:12px; }
  .report-hero .score-circle { width:60px; height:60px; border-radius:15px; }
  .report-hero .score-num { font-size:23px; }
  .report-hero .score-info h2 { font-size:19px; }
  .report-primary-action { width:100%; justify-content:center; }
  .report-snapshot { grid-template-columns:repeat(2,minmax(0,1fr)); gap:12px; }
  .report-next-step { align-items:flex-start; flex-direction:column; gap:12px; padding:16px; }
  .report-practice-link { align-self:flex-start; }
  .report-strengths { grid-template-columns:1fr; }
  .report-tools-grid { grid-template-columns:1fr; }
  .report-footer-actions > * { flex:1 1 calc(50% - 10px); text-align:center; }
}

.snapshot-heading { grid-column:1/-1; display:flex; align-items:center; gap:12px; font-weight:600; }
.snapshot-heading small { font-weight:400; color:var(--text-secondary); }
.report-back { width:min(100% - 32px,920px); margin:0 auto; display:flex; gap:20px; padding:18px 0; font-size:14px; }
.report-back a, .strength-foot-link { color:var(--accent-light); }
.report-page { overflow-wrap:anywhere; }
.report-page > *, .q-text, .score-info { min-width:0; }
.report-details { scroll-margin-top:110px; }
.original-answer summary { font-size:14px; padding:6px 0; }
.original-answer p { white-space:pre-wrap; font-size:14px; line-height:1.8; padding:14px; background:var(--bg-hover); border-radius:10px; }
.tools-trigger, .report-primary-action { cursor:pointer; border:0; }
.tools-trigger { display:inline-flex; align-items:center; gap:10px; background:var(--accent-tint); color:var(--accent-light); padding:12px; border-radius:10px; }
.details-meta, .details-hint, .report-tools-hint { color:var(--text-secondary); font-size:13px; line-height:1.8; margin:8px 0; }
.details-meta { margin-left:10px; }
.report-details > summary::after { content:none; }
.details-chevron { float:right; }
.report-details[open] .details-chevron { transform:rotate(180deg); }
.details-dot { display:inline-block; width:6px; height:6px; margin-left:5px; background:var(--text-muted); border-radius:50%; }
.details-dot--success { background:var(--state-success); }
.details-dot--warning, .details-dot--danger { background:var(--state-warning); }
.q-score em, .hero-tier { font-size:12px; margin-left:8px; font-style:normal; }
.hero-state-row { display:flex; align-items:center; font-size:13px; color:var(--text-secondary); }
.hero-state { display:inline-flex; align-items:center; gap:4px; }
@media(max-width:640px) { .details-dots {display:none} .q-score-header {flex-wrap:wrap} }
</style>
