<template>
  <div class="shared-report-page">
    <div class="container">
      <div v-if="loading" class="loading">
        <div class="loading-spinner"></div>
        <span>加载报告中…</span>
      </div>

      <template v-else-if="report">
        <!-- 头部提示 -->
        <div class="share-banner">
          <BaseIcon name="link" :size="15" />
          <span>这是来自 <strong>智面 AI</strong> 的面试报告分享</span>
        </div>

        <!-- 总分 -->
        <section class="card score-card">
          <div class="score-circle" :class="`is-${overall.state}`">
            <template v-if="overall.state === 'ready'">
              <span class="score-num">{{ overall.value }}</span>
              <span class="score-total">/10</span>
            </template>
            <span v-else class="score-status">{{ overall.label }}</span>
          </div>
          <div class="score-info">
            <h1 class="report-title">面试评估报告</h1>
            <p class="position" v-if="data.target_position">{{ data.target_position }}</p>
            <p class="hire-rec" v-if="report.hire_recommendation">{{ report.hire_recommendation }}</p>
          </div>
        </section>

        <!-- 总结 -->
        <section class="card" v-if="report.summary">
          <h2 class="card-title">总体评价</h2>
          <p class="card-body-text">{{ report.summary }}</p>
        </section>

        <!-- 维度评分 -->
        <section class="card" v-if="dimensionEntries.length">
          <h2 class="card-title">结构化维度评分</h2>
          <div v-for="entry in dimensionEntries" :key="entry.key" class="dimension-row">
            <div class="dimension-head">
              <span>{{ dimensionLabel(entry.key) }}</span>
              <strong :class="`is-${entry.state.state}`">
                {{ entry.state.state === 'ready' ? `${entry.state.value}/10` : entry.state.label }}
              </strong>
            </div>
            <div v-if="entry.state.state === 'ready'" class="bar">
              <div class="bar-fill" :style="{ width: `${clampScore(entry.state.value)}%` }"></div>
            </div>
          </div>
        </section>

        <!-- 优势 & 不足 -->
        <div class="two-col" v-if="report.strengths?.length || report.weaknesses?.length">
          <section class="card" v-if="report.strengths?.length">
            <h2 class="card-title title-success">优势</h2>
            <ul class="bullet-list">
              <li v-for="(s, i) in report.strengths" :key="i">{{ s }}</li>
            </ul>
          </section>
          <section class="card" v-if="report.weaknesses?.length">
            <h2 class="card-title title-error">不足</h2>
            <ul class="bullet-list">
              <li v-for="(w, i) in report.weaknesses" :key="i">{{ w }}</li>
            </ul>
          </section>
        </div>

        <!-- 建议 -->
        <section class="card" v-if="report.suggestions?.length">
          <h2 class="card-title">改进建议</h2>
          <ul class="bullet-list">
            <li v-for="(s, i) in report.suggestions" :key="i">{{ s }}</li>
          </ul>
        </section>

        <!-- 各题得分 -->
        <section class="card" v-if="report.question_scores?.length">
          <h2 class="card-title"><BaseIcon name="chart" :size="15" /> 各题得分</h2>
          <div v-for="(q, i) in report.question_scores" :key="i" class="q-item">
            <div class="q-head">
              <span class="q-index">Q{{ i + 1 }}</span>
              <span class="q-text">{{ q.question }}</span>
              <span v-if="questionState(q).state === 'ready'" class="q-score" :class="`level-${level(q.score)}`">
                {{ q.score }}
              </span>
              <span v-else class="q-pending" :class="`is-${questionState(q).state}`">
                {{ questionState(q).label }}
              </span>
            </div>
            <div v-if="questionState(q).state === 'ready'" class="bar q-bar">
              <div class="bar-fill" :class="`level-${level(q.score)}`" :style="{ width: clampScore(q.score) + '%' }"></div>
            </div>
          </div>
        </section>

        <!-- CTA -->
        <section class="card cta-card">
          <h2 class="card-title"><BaseIcon name="target" :size="15" /> 也想试试 AI 模拟面试？</h2>
          <p class="cta-text">上传简历，AI 为你量身定制面试题，实时评估你的表现</p>
          <router-link to="/register" class="btn-cta">免费开始面试</router-link>
        </section>
      </template>

      <!-- 链接失效 -->
      <div v-else class="card invalid-card">
        <BaseIcon name="link" :size="40" class="invalid-icon" />
        <p class="invalid-title">分享链接无效或已失效</p>
        <p class="invalid-hint">该分享可能已被取消，或链接不正确</p>
        <router-link to="/" class="btn-cta">前往智面 AI</router-link>
      </div>
    </div>
  </div>
</template>

<script setup>
import { computed, ref, onMounted } from 'vue'
import { useRoute } from 'vue-router'
import { getSharedReport } from '../api/interview'
import BaseIcon from '../components/BaseIcon.vue'

const route = useRoute()
const shareToken = route.params.token
const data = ref(null)
const report = ref(null)
const loading = ref(true)

const DIMENSION_LABELS = {
  technical_accuracy: '技术准确性',
  reasoning: '分析与推理',
  evidence: '项目证据',
  communication: '表达与结构'
}

function dimensionLabel(key) {
  return DIMENSION_LABELS[key] || key
}

function clampScore(score) {
  return Math.max(0, Math.min(100, score * 10))
}

function level(score) {
  if (score >= 7) return 'good'
  if (score >= 5) return 'warn'
  return 'bad'
}

/**
 * 统一的状态机 —— 取代原先 hasScore / evaluationScoreStatus / overallScoreStatus 三套并行判断。
 * 返回 { state: 'ready' | 'pending' | 'failed', value }，
 * 只有 ready 才渲染分数，避免出现「0 分」和「评估中」互相矛盾。
 */
function scoreState(score, evaluation) {
  const numeric = typeof score === 'number' && Number.isFinite(score)
  if (numeric) return { state: 'ready', value: score }
  if (evaluation?.status === 'failed') return { state: 'failed', label: '评估失败' }
  return { state: 'pending', label: '评估中' }
}

function questionState(q) {
  return scoreState(q?.score, q?.evaluation)
}

// 总分：任一题目评估失败 → 部分失败；全部无分 → 评估中
const overall = computed(() => {
  const base = scoreState(data.value?.overall_score)
  if (base.state === 'ready') return base
  const questions = report.value?.question_scores || []
  const failed = questions.some(q => q?.evaluation?.status === 'failed')
  if (failed) return { state: 'failed', label: '部分评估失败' }
  return { state: 'pending', label: '评估中' }
})

const dimensionEntries = computed(() => {
  const dims = report.value?.dimension_scores || {}
  return Object.keys(dims).map(key => ({
    key,
    state: scoreState(dims[key])
  }))
})

onMounted(async () => {
  try {
    const res = await getSharedReport(shareToken)
    data.value = res
    report.value = res.report || {}
  } catch (e) {
    console.error(e)
  } finally {
    loading.value = false
  }
})
</script>

<style scoped>
/* ============================================================
   公开分享报告 —— 暖纸色板，单一状态机驱动所有「评估中/失败」
   ============================================================ */
.shared-report-page {
  min-height: 100vh;
  background: var(--bg);
  color: var(--text-primary);
  padding: 8px 0 1px;
}

.container {
  max-width: var(--container-reading);
  margin: 0 auto;
  padding: 24px 20px 72px;
}

.loading {
  text-align: center;
  padding: 96px 20px;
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

/* 卡片统一节奏 */
.card {
  background: var(--bg-card);
  border: 1px solid var(--border-default);
  border-radius: var(--radius-lg);
  padding: 22px 24px;
  margin-top: 14px;
}
.card:first-of-type { margin-top: 0; }

.card-title {
  display: flex;
  align-items: center;
  gap: 6px;
  font-size: 15px;
  font-weight: 600;
  color: var(--text-primary);
  margin: 0 0 12px;
}
.title-success { color: var(--state-success); }
.title-error { color: var(--state-error); }
.card-body-text {
  font-size: 14px;
  line-height: 1.8;
  color: var(--text-secondary);
  margin: 0;
}

/* 分享提示条 */
.share-banner {
  display: flex;
  align-items: center;
  justify-content: center;
  gap: 8px;
  padding: 10px 18px;
  margin-bottom: 14px;
  background: var(--bg-surface);
  border: 1px solid var(--border-default);
  border-radius: var(--radius-md);
  font-size: 13px;
  color: var(--text-secondary);
}
.share-banner strong { color: var(--text-primary); font-weight: 600; }

/* 总分 */
.score-card {
  display: flex;
  align-items: center;
  gap: 24px;
}
.score-circle {
  width: 92px;
  height: 92px;
  border-radius: 50%;
  display: flex;
  align-items: center;
  justify-content: center;
  flex-shrink: 0;
  gap: 2px;
  background: var(--accent-primary);
  color: var(--on-accent);
}
/* 非就绪状态用中性底，不用强调色冒充分数 */
.score-circle.is-pending,
.score-circle.is-failed {
  background: var(--bg-surface);
  border: 1px dashed var(--border-hover);
  color: var(--text-muted);
}
.score-num {
  font-family: "Noto Serif SC", "Songti SC", "STSong", serif;
  font-size: 32px;
  font-weight: 600;
  line-height: 1;
  letter-spacing: -0.02em;
}
/* 对齐到数字基线的视觉位置，而不是整组基线下坠 */
.score-total {
  font-size: 12px;
  opacity: 0.78;
  align-self: flex-end;
  margin-bottom: 20px;
  line-height: 1;
}
.score-status {
  font-size: 12px;
  font-weight: 600;
  text-align: center;
  padding: 0 8px;
  line-height: 1.35;
}

.score-info { min-width: 0; }
.report-title {
  font-family: "Noto Serif SC", "Songti SC", "STSong", serif;
  font-size: 21px;
  font-weight: 600;
  margin: 0 0 4px;
  color: var(--text-primary);
}
.position {
  font-size: 14px;
  color: var(--text-secondary);
  margin: 0 0 4px;
}
.hire-rec {
  font-size: 13px;
  color: var(--text-muted);
  margin: 0;
  line-height: 1.6;
}

/* 维度 */
.dimension-row { margin-top: 14px; }
.dimension-row:first-of-type { margin-top: 0; }
.dimension-head {
  display: flex;
  justify-content: space-between;
  gap: 12px;
  font-size: 13px;
  color: var(--text-secondary);
}
.dimension-head strong { color: var(--text-primary); font-weight: 600; }
.dimension-head strong.is-pending,
.dimension-head strong.is-failed { color: var(--text-dim); font-weight: 500; }

.bar {
  height: 7px;
  margin-top: 7px;
  border-radius: var(--radius-pill);
  background: var(--bg-hover);
  overflow: hidden;
}
.bar-fill {
  height: 100%;
  border-radius: var(--radius-pill);
  background: var(--accent-primary);
  transition: width 0.5s ease;
}
.bar-fill.level-good { background: var(--state-success); }
.bar-fill.level-warn { background: var(--state-warning); }
.bar-fill.level-bad { background: var(--state-error); }

/* 两栏 */
.two-col {
  display: grid;
  grid-template-columns: 1fr 1fr;
  gap: 14px;
  margin-top: 14px;
}
.two-col .card { margin-top: 0; }

.bullet-list { list-style: none; padding: 0; margin: 0; }
.bullet-list li {
  position: relative;
  font-size: 14px;
  line-height: 1.75;
  padding-left: 15px;
  color: var(--text-secondary);
}
.bullet-list li + li { margin-top: 6px; }
.bullet-list li::before {
  content: '';
  position: absolute;
  left: 0;
  top: 0.72em;
  width: 5px;
  height: 1px;
  background: var(--border-hover);
}

/* 各题 */
.q-item + .q-item { margin-top: 16px; }
.q-head {
  display: flex;
  align-items: center;
  gap: 10px;
  font-size: 14px;
}
.q-index {
  flex: none;
  padding: 2px 8px;
  border-radius: var(--radius-sm);
  background: var(--bg-surface);
  border: 1px solid var(--border-default);
  font-size: 11px;
  font-weight: 700;
  color: var(--text-secondary);
  letter-spacing: 0.02em;
}
.q-text {
  flex: 1;
  min-width: 0;
  overflow: hidden;
  text-overflow: ellipsis;
  white-space: nowrap;
  color: var(--text-secondary);
}
.q-score {
  flex: none;
  font-weight: 700;
  font-size: 16px;
  font-variant-numeric: tabular-nums;
}
.q-score.level-good { color: var(--state-success); }
.q-score.level-warn { color: var(--state-warning); }
.q-score.level-bad { color: var(--state-error); }

.q-pending {
  flex: none;
  font-size: 12px;
  font-weight: 500;
  color: var(--text-dim);
}
.q-pending.is-failed { color: var(--state-error); }
.q-bar { margin-top: 7px; }

/* CTA */
.cta-card {
  text-align: center;
  margin-top: 24px;
  background: var(--bg-surface);
}
.cta-card .card-title { justify-content: center; }
.cta-text {
  font-size: 14px;
  color: var(--text-secondary);
  margin: 0 0 18px;
}
.btn-cta {
  display: inline-flex;
  align-items: center;
  justify-content: center;
  min-height: 42px;
  padding: 0 28px;
  border-radius: var(--radius-pill);
  background: var(--accent-primary);
  color: var(--on-accent);
  font-size: 14px;
  font-weight: 600;
  text-decoration: none;
  transition: background 0.15s, transform 0.15s, box-shadow 0.15s;
}
.btn-cta:hover {
  background: var(--accent-dark);
  transform: translateY(-1px);
  box-shadow: 0 4px 16px var(--accent-glow);
}

/* 失效 */
.invalid-card {
  text-align: center;
  padding: 56px 24px;
  display: flex;
  flex-direction: column;
  align-items: center;
  gap: 6px;
  margin-top: 40px;
}
.invalid-icon { color: var(--text-dim); margin-bottom: 8px; }
.invalid-title { font-size: 16px; font-weight: 600; color: var(--text-primary); margin: 0; }
.invalid-hint { font-size: 13px; color: var(--text-dim); margin: 0 0 20px; }

@media (max-width: 560px) {
  .two-col { grid-template-columns: 1fr; }
  .score-card { gap: 18px; }
  .container { padding: 16px 16px 56px; }
}

@media (prefers-reduced-motion: reduce) {
  .bar-fill { transition: none; }
  .btn-cta:hover { transform: none; }
}
</style>