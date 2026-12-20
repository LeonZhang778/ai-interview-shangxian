<template>
  <main class="resume-page">
    <div class="resume-shell" :class="{ 'resume-shell--compact': step !== 1 }">
      <header v-if="step === 1" class="resume-heading">
        <div class="resume-eyebrow"><span class="resume-eyebrow-mark">知</span> AI 模拟面试 <span class="resume-eyebrow-divider">/</span> 简历驱动</div>
        <h1>让每一次练习，<span>更接近目标</span>。</h1>
        <p>上传一份简历，设定你的目标岗位。接下来，就把面试交给 AI。</p>
      </header>

      <section class="resume-card" :class="{ 'resume-card--form': step === 1 }">
        <!-- Step 1: 上传简历与设定目标岗位 -->
        <div v-if="step === 1" class="resume-form-layout">
          <section class="resume-form-section resume-upload-section" aria-labelledby="resume-upload-heading">
            <div class="section-heading">
              <span class="section-step">01</span>
              <div>
                <h2 id="resume-upload-heading">上传简历</h2>
                <p>让 AI 了解你的经历与专长</p>
              </div>
            </div>

            <input
              id="resume-file-input"
              ref="fileInput"
              class="resume-file-input"
              type="file"
              accept=".pdf,.docx,.txt,.md,.text"
              aria-describedby="resume-file-hint"
              @change="onFileChange"
            />
            <div
              class="upload-area"
              :class="{ 'upload-area--dragging': isDragging, 'upload-area--has-file': file }"
              @dragenter.prevent="isDragging = true"
              @dragover.prevent="isDragging = true"
              @dragleave.prevent="isDragging = false"
              @drop.prevent="onDrop"
            >
              <template v-if="!file">
                <div class="upload-icon"><BaseIcon name="upload" :size="22" /></div>
                <p class="upload-title">拖拽文件到此处，或 <label class="upload-browse" for="resume-file-input">点击上传</label></p>
                <p class="upload-caption">支持 PDF、DOCX、TXT、MD 格式</p>
                <p class="upload-limit">单个文件最大 30 MB</p>
              </template>
              <div v-else class="selected-file">
                <span class="selected-file-icon"><BaseIcon name="file-text" :size="20" /></span>
                <span class="selected-file-details">
                  <span class="selected-file-name">{{ file.name }}</span>
                  <span class="selected-file-caption">文件已就绪，可以开始解析</span>
                </span>
                <label class="change-file-button" for="resume-file-input">更换</label>
                <button class="remove-file-button" type="button" aria-label="移除简历" @click="removeFile">
                  <BaseIcon name="x" :size="16" />
                </button>
              </div>
            </div>
            <p id="resume-file-hint" class="file-hint"><BaseIcon name="info" :size="14" /> 上传后开始解析，并据此匹配本场面试题</p>

            <!-- 左栏补内容：评审指出左栏底部约 175px 空白，用「简历检查清单」填实 -->
            <div class="resume-checklist" aria-label="简历检查清单">
              <p class="checklist-title">上传前检查 3 件事</p>
              <ul>
                <li><BaseIcon name="check-circle" :size="14" /> 工作/实习经历写清职责与量化结果</li>
                <li><BaseIcon name="check-circle" :size="14" /> 技能与目标岗位要求逐条对应</li>
                <li><BaseIcon name="check-circle" :size="14" /> 项目只留能展开讲 3 分钟的部分</li>
              </ul>
            </div>
          </section>

          <section class="resume-form-section position-section" aria-labelledby="position-heading">
            <div class="section-heading">
              <span class="section-step">02</span>
              <div>
                <h2 id="position-heading">设定面试方向</h2>
                <p>岗位越具体，面试准备越有针对性</p>
              </div>
            </div>

            <div class="form-group">
              <label for="target-position">目标岗位 <span class="required-mark">*</span></label>
              <input
                id="target-position"
                ref="positionInput"
                v-model="targetPosition"
                placeholder="例如：Python 后端开发工程师"
                :class="{ 'input-error': showPositionError }"
                :aria-invalid="showPositionError"
                :aria-describedby="showPositionError ? 'resume-upload-error' : undefined"
                @input="showPositionError = false"
              />
            </div>

            <div class="form-group job-description-group">
              <div class="label-row">
                <label for="job-description">岗位描述 <span class="optional-label">可选</span></label>
                <span class="label-note">添加 JD，匹配更精准</span>
              </div>
              <textarea
                id="job-description"
                v-model="jobDescription"
                rows="5"
                maxlength="20000"
                placeholder="粘贴招聘信息中的岗位职责、必备技能和任职要求…"
              ></textarea>
              <div class="field-hint">
                <span>让 AI 根据真实岗位要求分析准备差距</span>
                <span class="character-count">{{ jobDescription.length.toLocaleString() }} / 20,000</span>
              </div>
            </div>

            <div class="resume-form-footer">
              <div class="interview-note"><span class="interview-note-mark"><BaseIcon name="target" :size="15" /></span><span>基于简历与岗位，定制专属面试题</span></div>
              <p v-if="error" id="resume-upload-error" class="error" role="alert">{{ error }}</p>
              <button v-if="resumeId && error" class="retry-current" type="button" :disabled="uploading" @click="retryCurrentResume">重新解析刚才这份简历</button>
              <!-- 两态明确：不可用时仍可点击，点击后校验并告知原因，而不是无声的浅色禁用态 -->
              <p v-if="!file || !targetPosition.trim()" class="submit-hint" role="status">
                <BaseIcon name="info" :size="13" />
                {{ !file ? '请先选择或拖入一份简历文件' : '请先填写目标岗位' }}
              </p>
              <button class="btn-primary resume-submit" :class="{ 'resume-submit--ready': uploadReady }" @click="handleUpload" :disabled="uploading">
                <BaseIcon v-if="!uploading" name="arrow-right" :size="17" />
                <span>{{ uploadButtonLabel }}</span>
              </button>
            </div>
          </section>
        </div>

        <section v-if="step === 1" class="resume-history" aria-labelledby="resume-history-heading">
          <div class="history-heading">
            <div>
              <p class="history-eyebrow">继续上次准备</p>
              <h2 id="resume-history-heading">我的简历</h2>
              <p>仅展示当前账号上传的简历，可直接使用已解析完成的资料开始面试。</p>
            </div>
            <button class="history-refresh" type="button" :disabled="historyLoading" @click="loadResumeHistory">
              {{ historyLoading ? '正在同步…' : '刷新列表' }}
            </button>
          </div>
          <p v-if="historyError" class="history-error" role="alert">{{ historyError }}</p>
          <div v-if="historyLoading && !resumeHistory.length" class="history-empty">正在读取你的简历…</div>
          <div v-else-if="!resumeHistory.length && !historyError" class="history-empty">还没有历史简历，上传后会显示在这里。</div>
          <div v-else class="history-list">
            <article v-for="group in resumeGroups" :key="group.key" class="history-item">
              <div class="history-file-icon"><BaseIcon name="file-text" :size="16" /></div>
              <div class="history-info">
                <strong :title="group.file_name">{{ group.file_name || `简历 #${group.resume_id}` }}</strong>
                <span>
                  {{ group.target_position || '未填写目标岗位' }} · {{ formatResumeDate(group.created_at) }}
                  <template v-if="group.total > 1"> · 共 {{ group.total }} 次上传，{{ group.failedCount }} 次失败</template>
                </span>
                <span v-if="group.status === 'failed'" class="history-reason">
                  解析失败：常见原因是扫描件/加密 PDF 无法读取文本，请重新上传可复制文字的版本。
                </span>
              </div>
              <span :class="['history-status', `history-status--${group.status}`]">
                <BaseIcon :name="statusIcon(group.status)" :size="12" />{{ resumeStatusLabel(group.status) }}
              </span>
              <button v-if="group.status === 'completed' || group.status === 'parsing' || group.status === 'pending'" class="history-use" type="button" :disabled="uploading" @click="useExistingResume(group)">
                {{ group.status === 'completed' ? '用这份简历开始面试' : '查看解析进度' }}
              </button>
              <button v-else-if="group.status === 'failed'" class="history-retry" type="button" :disabled="uploading || retryingResumeId === group.resume_id" @click="retryExistingResume(group)">
                {{ retryingResumeId === group.resume_id ? '正在重试…' : '重新解析' }}
              </button>
              <button class="history-delete" type="button" :disabled="uploading || deletingResumeKey === group.key" @click="removeResumeGroup(group)">
                {{ deletingResumeKey === group.key ? '删除中…' : '删除' }}
              </button>
            </article>
          </div>
          <div v-if="resumeHistory.length" class="history-foot">
            <button v-if="failedResumeGroups.length > 1" class="history-retry-all" type="button" :disabled="uploading" @click="retryAllFailed">
              全部重试失败的 {{ failedResumeGroups.length }} 份
            </button>
          </div>
        </section>

      <!-- Step 1.5: 解析动画 -->
      <div v-if="step === 'parsing'" class="parsing-stage">
        <div class="parsing-icon"><BaseIcon name="search" :size="32" /></div>
        <h3>{{ parsingTitle }}</h3>
        <div class="progress-bar-wrapper">
          <div class="progress-bar" :style="{ width: progress + '%' }"></div>
        </div>
        <p class="progress-text">{{ progress }}%</p>
        <div class="tips-area">
          <transition name="tip-fade" mode="out-in">
            <p class="tip-text" :key="currentTip"><BaseIcon name="lightbulb" :size="14" /> {{ currentTip }}</p>
          </transition>
        </div>
      </div>

      <!-- Step 2: 解析结果 + 简历分析 + 面试配置 -->
      <div v-if="step === 2">
        <div class="parsed-info card" style="margin-bottom:20px">
          <h3 style="margin-bottom:12px;color:var(--green)">简历解析完成</h3>
          <div v-if="parsedContent">
            <p v-if="parsedContent.name"><strong>姓名：</strong>{{ parsedContent.name }}</p>
            <p v-if="parsedContent.education"><strong>学历：</strong>{{ parsedContent.education }}</p>
            <p v-if="parsedContent.skills?.length"><strong>技能：</strong>{{ parsedContent.skills.join('、') }}</p>
            <p v-if="parsedContent.summary"><strong>概述：</strong>{{ parsedContent.summary }}</p>
          </div>
        </div>

        <!-- 简历分析报告 -->
        <div v-if="analysis" class="card analysis-card" style="margin-bottom:20px">
          <h3 style="margin-bottom:14px;color:var(--accent-light)">简历分析报告</h3>
          <div class="analysis-score" v-if="analysis.overall_score">
            <div class="score-badge" :style="{ background: scoreColor(analysis.overall_score) }">
              {{ analysis.overall_score }}
            </div>
            <span class="score-text">简历综合评分</span>
          </div>
          <p v-if="analysis.summary" class="analysis-summary">{{ analysis.summary }}</p>
          <div class="analysis-section" v-if="analysis.keyword_match?.length">
            <h4><BaseIcon name="target" :size="14" /> 匹配技能</h4>
            <div class="tag-list">
              <span v-for="k in analysis.keyword_match" :key="k" class="tag tag-green">{{ k }}</span>
            </div>
          </div>
          <div class="analysis-section" v-if="analysis.missing_keywords?.length">
            <h4><BaseIcon name="alert-triangle" :size="14" /> 缺少技能</h4>
            <div class="tag-list">
              <span v-for="k in analysis.missing_keywords" :key="k" class="tag tag-red">{{ k }}</span>
            </div>
          </div>
          <div class="analysis-two-col">
            <div v-if="analysis.strengths?.length">
              <h4 style="color:var(--green);margin-bottom:8px">优势</h4>
              <ul><li v-for="(s, i) in analysis.strengths" :key="i">{{ s }}</li></ul>
            </div>
            <div v-if="analysis.weaknesses?.length">
              <h4 style="color:var(--red);margin-bottom:8px">不足</h4>
              <ul><li v-for="(w, i) in analysis.weaknesses" :key="i">{{ w }}</li></ul>
            </div>
          </div>
          <div class="analysis-section" v-if="analysis.suggestions?.length">
            <h4><BaseIcon name="lightbulb" :size="14" /> 改进建议</h4>
            <ul><li v-for="(s, i) in analysis.suggestions" :key="i">{{ s }}</li></ul>
          </div>
        </div>

        <div class="form-group">
          <label>面试难度</label>
          <select v-model="difficulty">
            <option value="easy">简单 - 基础知识</option>
            <option value="medium">中等 - 技术深度</option>
            <option value="hard">困难 - 系统设计</option>
          </select>
        </div>
        <div class="form-group">
          <label>题目数量</label>
          <select v-model.number="totalQuestions">
            <option :value="3">3 题（快速模式）</option>
            <option :value="5">5 题（标准模式）</option>
            <option :value="8">8 题（深度模式）</option>
          </select>
        </div>
        <p v-if="error" class="error">{{ error }}</p>
        <button class="btn-primary" style="width:100%" @click="lobby.open()" :disabled="starting">
          {{ starting ? '生成面试题中...' : '开始面试' }}
        </button>
      </div>

      <!-- Step 3: 面试准备动画 -->
      <div v-if="step === 'starting'" class="parsing-stage">
        <div class="ai-face-anim">
          <img
            v-if="startingAvatar"
            :src="startingAvatar"
            class="starting-interviewer-avatar"
            alt="本场 AI 面试官"
            @error="handleStartingAvatarError"
          />
        </div>
        <h3>{{ startingTitle }}</h3>
        <div class="progress-bar-wrapper">
          <div class="progress-bar" :style="{ width: startProgress + '%' }"></div>
        </div>
        <p class="progress-text">{{ startProgress }}%</p>
        <div class="tips-area">
          <transition name="tip-fade" mode="out-in">
            <p class="tip-text" :key="startTip"><BaseIcon name="lightbulb" :size="14" /> {{ startTip }}</p>
          </transition>
        </div>
      </div>
      </section>
    </div>
    <VoiceLobby ref="lobby" @start="handleStart" />
  </main>
</template>

<script setup>
import { ref, computed, onMounted, onUnmounted } from 'vue'
import { useRouter } from 'vue-router'
import { uploadResume, getResume, getResumes, retryResumeParse, deleteResume } from '../api/resume'
import { startInterview } from '../api/interview'
import VoiceLobby from '../components/VoiceLobby.vue'
import { allowVoiceEntry } from '../utils/voiceDevices'
import BaseIcon from '../components/BaseIcon.vue'
import { formatDate } from '../utils/format'
import { assignInterviewerAvatar, chooseInterviewerAvatar, defaultInterviewerAvatar, saveInterviewerAvatar } from '../utils/interviewerAvatar'

const router = useRouter()
const lobby = ref(null)
const step = ref(1)
const file = ref(null)
const isDragging = ref(false)
const targetPosition = ref('')
const jobDescription = ref('')
const positionInput = ref(null)
const showPositionError = ref(false)
const difficulty = ref('medium')
const totalQuestions = ref(5)
const uploading = ref(false)
const starting = ref(false)
const startingAvatar = ref('')
const startingInterviewId = ref(null)
const error = ref('')
const resumeId = ref(null)
const parsedContent = ref(null)
const analysis = ref(null)
const resumeHistory = ref([])
const historyLoading = ref(false)
const historyError = ref('')
const retryingResumeId = ref(null)
const deletingResumeKey = ref('')

const uploadReady = computed(() => !!file.value && !!targetPosition.value.trim())
const uploadButtonLabel = computed(() => {
  if (uploading.value) return '上传中...'
  return file.value ? '用这份简历开始面试' : '上传并开始面试'
})

// 同名简历合并成一行：截图里 4 行 agent.pdf（3 失败）是同一文件的重复上传，
// 合并后显示「共 N 次上传，M 次失败」，状态取该组里最新一条。
const resumeGroups = computed(() => {
  const groups = new Map()
  for (const resume of resumeHistory.value) {
    const key = `${resume.file_name || `resume-${resume.resume_id}`}::${resume.target_position || ''}`
    if (!groups.has(key)) {
      groups.set(key, {
        key,
        resume_id: resume.resume_id,
        file_name: resume.file_name,
        target_position: resume.target_position,
        created_at: resume.created_at,
        status: resume.status,
        total: 0,
        failedCount: 0,
        all: [],
      })
    }
    const group = groups.get(key)
    group.total += 1
    if (resume.status === 'failed') group.failedCount += 1
    group.all.push(resume)
    // resumeHistory 按时间倒序：第一条即最新
    if (group.all.length === 1) {
      group.resume_id = resume.resume_id
      group.status = resume.status
      group.created_at = resume.created_at
    }
  }
  return [...groups.values()]
})

const failedResumeGroups = computed(() => resumeGroups.value.filter(g => g.status === 'failed'))

function statusIcon(status) {
  return {
    completed: 'check-circle',
    failed: 'x-circle',
    pending: 'clock',
    parsing: 'clock',
  }[status] || 'info'
}

async function retryAllFailed() {
  if (uploading.value) return
  for (const group of failedResumeGroups.value) {
    await retryExistingResume(group)
  }
}

// 解析动画相关
const progress = ref(0)
const parsingTitle = ref('正在上传简历...')
const currentTip = ref('')
let tipTimer = null
let progressTimer = null

const tips = [
  '面试前深呼吸，保持自信和冷静',
  '回答问题时用 STAR 法则：情境、任务、行动、结果',
  '不会的问题坦诚说不会，展示学习意愿比硬编更好',
  '准备好自我介绍，控制在1-2分钟',
  '技术面试中，思路比答案更重要',
  '项目经验要突出你的贡献和技术选型理由',
  '遇到算法题先理清思路再写代码',
  '面试官问"还有什么问题"时，准备2-3个有深度的问题',
  '简历上写的每个技术点都要能展开讲',
  '注意沟通表达，逻辑清晰比语速快更重要',
  '了解目标公司的业务和技术栈，展示你的诚意',
  '手撕代码时先写伪代码，再逐步实现',
  '系统设计题从需求分析开始，逐步细化',
  '准备几个你在项目中解决的难题案例',
  '面试结束后及时复盘，记录不足之处'
]

function startTipRotation() {
  currentTip.value = tips[Math.floor(Math.random() * tips.length)]
  tipTimer = setInterval(() => {
    let next
    do { next = tips[Math.floor(Math.random() * tips.length)] } while (next === currentTip.value)
    currentTip.value = next
  }, 3000)
}

function startProgressAnimation() {
  progress.value = 0
  const stages = [
    { target: 15, speed: 200, title: '正在上传简历...' },
    { target: 35, speed: 300, title: '正在提取文本内容...' },
    { target: 60, speed: 400, title: 'AI 正在解析简历...' },
    { target: 80, speed: 500, title: 'AI 正在分析简历质量...' },
    { target: 92, speed: 800, title: '即将完成...' }
  ]
  let stageIdx = 0

  function tick() {
    if (stageIdx >= stages.length) return
    const stage = stages[stageIdx]
    if (progress.value < stage.target) {
      progress.value++
      parsingTitle.value = stage.title
      progressTimer = setTimeout(tick, stage.speed)
    } else {
      stageIdx++
      tick()
    }
  }
  tick()
}

function stopAnimations() {
  if (tipTimer) { clearInterval(tipTimer); tipTimer = null }
  if (progressTimer) { clearTimeout(progressTimer); progressTimer = null }
}

onUnmounted(() => {
  stopAnimations()
  stopStartingAnimation()
})

async function loadResumeHistory() {
  historyLoading.value = true
  historyError.value = ''
  try {
    const data = await getResumes()
    resumeHistory.value = Array.isArray(data) ? data : []
  } catch (e) {
    historyError.value = e?.message || '简历历史读取失败，请稍后重试。'
  } finally {
    historyLoading.value = false
  }
}

onMounted(loadResumeHistory)

function formatResumeDate(value) {
  if (!value) return '时间未知'
  const date = new Date(value)
  return Number.isNaN(date.getTime()) ? '时间未知' : formatDate(value)
}

function resumeStatusLabel(status) {
  return ({ pending: '等待解析', parsing: '解析中', completed: '已完成', failed: '解析失败' })[status] || '状态未知'
}

function showParsedResume(detail) {
  parsedContent.value = detail.parsed_content
  analysis.value = detail.analysis
  targetPosition.value = detail.target_position || targetPosition.value
  progress.value = 100
  parsingTitle.value = '解析完成！'
  step.value = 2
}

async function waitForResumeParse(id) {
  for (let attempt = 0; attempt < 30; attempt++) {
    await new Promise(resolve => setTimeout(resolve, 2000))
    const detail = await getResume(id)
    if (detail.status === 'completed') {
      showParsedResume(detail)
      await loadResumeHistory()
      return
    }
    if (detail.status === 'failed') {
      await loadResumeHistory()
      throw new Error('简历解析失败。你可以重新解析本次简历，或检查文件后重新上传。')
    }
  }
  throw new Error('解析仍在进行，但等待时间较长。可稍后在“我的简历”中查看状态。')
}

async function useExistingResume(resume) {
  if (uploading.value) return
  error.value = ''
  uploading.value = true
  resumeId.value = resume.resume_id
  targetPosition.value = resume.target_position || targetPosition.value
  try {
    if (resume.status === 'parsing' || resume.status === 'pending') {
      step.value = 'parsing'
      startTipRotation()
      startProgressAnimation()
      await waitForResumeParse(resume.resume_id)
      stopAnimations()
      return
    }
    const detail = await getResume(resume.resume_id)
    if (detail.status !== 'completed') {
      await loadResumeHistory()
      throw new Error(detail.status === 'failed' ? '这份简历解析失败了，可从历史列表重新解析。' : '简历还未解析完成，请稍后再试。')
    }
    showParsedResume(detail)
  } catch (e) {
    stopAnimations()
    step.value = 1
    error.value = e?.message || '简历读取失败，请重试。'
  } finally {
    uploading.value = false
  }
}

async function retryExistingResume(resume) {
  if (uploading.value) return
  resumeId.value = resume.resume_id
  targetPosition.value = resume.target_position || targetPosition.value
  retryingResumeId.value = resume.resume_id
  uploading.value = true
  error.value = ''
  step.value = 'parsing'
  startTipRotation()
  startProgressAnimation()
  try {
    await retryResumeParse(resume.resume_id)
    await waitForResumeParse(resume.resume_id)
    stopAnimations()
  } catch (e) {
    stopAnimations()
    step.value = 1
    error.value = e?.message || '重新解析失败，请稍后再试。'
    await loadResumeHistory()
  } finally {
    uploading.value = false
    retryingResumeId.value = null
  }
}

async function removeResumeGroup(group) {
  const countText = group.total > 1 ? `这组历史中的 ${group.total} 份简历` : '这份简历'
  if (!window.confirm(`确定删除${countText}吗？删除后无法恢复，已生成的面试记录不会删除。`)) return
  deletingResumeKey.value = group.key
  try {
    const results = await Promise.allSettled(group.all.map(item => deleteResume(item.resume_id)))
    const deletedIds = new Set(group.all.filter((_, index) => results[index].status === 'fulfilled').map(item => item.resume_id))
    if (deletedIds.has(resumeId.value)) {
      resumeId.value = null
      parsedContent.value = null
      analysis.value = null
      file.value = null
    }
    await loadResumeHistory()
    const failed = results.find(result => result.status === 'rejected')
    if (failed) throw failed.reason
  } catch (e) {
    error.value = e?.message || '简历删除失败，请稍后重试。'
  } finally {
    deletingResumeKey.value = ''
  }
}

function retryCurrentResume() {
  const resume = resumeHistory.value.find(item => item.resume_id === resumeId.value)
  if (resume) return retryExistingResume(resume)
  return retryExistingResume({ resume_id: resumeId.value, target_position: targetPosition.value })
}

function selectFile(candidate) {
  if (!candidate) return

  if (!/\.(pdf|docx|txt|md|text)$/i.test(candidate.name)) {
    error.value = '文件格式不支持，请上传 PDF、DOCX、TXT 或 MD 文件'
    file.value = null
    return
  }
  if (candidate.size > 30 * 1024 * 1024) {
    error.value = '简历文件不能超过 30 MB，请更换文件后重试'
    file.value = null
    return
  }

  error.value = ''
  file.value = candidate
}

function onFileChange(e) {
  selectFile(e.target.files?.[0])
  // 同一个文件也可以再次选择。
  e.target.value = ''
}

function onDrop(e) {
  isDragging.value = false
  selectFile(e.dataTransfer.files?.[0])
}

function removeFile() {
  file.value = null
  error.value = ''
}

async function handleUpload() {
  error.value = ''
  // 两态明确：缺文件 / 缺岗位时点击给出明确原因，而不是无声禁用
  if (!file.value) {
    error.value = '请先选择或拖入一份简历文件（支持 PDF / DOCX / TXT / MD）'
    return
  }
  // 目标岗位必填：未填写时不发起请求，页内提示并聚焦输入框
  if (!targetPosition.value.trim()) {
    showPositionError.value = true
    error.value = '请先填写目标岗位，AI 会围绕该岗位生成面试题（例如：Python后端开发工程师）'
    positionInput.value?.focus()
    return
  }
  targetPosition.value = targetPosition.value.trim()
  uploading.value = true
  try {
    // 切换到解析动画
    step.value = 'parsing'
    startTipRotation()
    startProgressAnimation()

    const data = await uploadResume(file.value, targetPosition.value)
    resumeId.value = data.resume_id

    await waitForResumeParse(resumeId.value)
    await new Promise(r => setTimeout(r, 600))
    stopAnimations()
  } catch (e) {
    stopAnimations()
    error.value = e?.message || '简历解析失败，请重试。'
    step.value = 1
    await loadResumeHistory()
  } finally {
    uploading.value = false
  }
}

function scoreColor(score) {
  if (score >= 7) return '#A3A3A3'
  if (score >= 5) return '#A3A3A3'
  return '#A3A3A3'
}

// 面试准备动画
const startProgress = ref(0)
const startingTitle = ref('AI 面试即将开始，请做好准备')
const startTip = ref('')
let startTipTimer = null
let startProgressTimer = null

const startTips = [
  '深呼吸，保持冷静自信',
  '回答时尽量结合你的项目经验',
  '思路比答案更重要，先理清再作答',
  '不会的问题坦诚说不会，展示学习意愿',
  '自我介绍控制在1-2分钟',
  '注意条理清晰，分点作答效果更好'
]

function handleStartingAvatarError() {
  if (startingAvatar.value === defaultInterviewerAvatar) return
  startingAvatar.value = defaultInterviewerAvatar
  if (startingInterviewId.value != null) {
    saveInterviewerAvatar(startingInterviewId.value, defaultInterviewerAvatar)
  }
}

function startStartingAnimation() {
  startProgress.value = 0
  startTip.value = startTips[0]
  let tipIdx = 0
  startTipTimer = setInterval(() => {
    tipIdx = (tipIdx + 1) % startTips.length
    startTip.value = startTips[tipIdx]
  }, 2000)

  const stages = [
    { target: 30, speed: 150, title: 'AI 面试即将开始，请做好准备' },
    { target: 60, speed: 200, title: 'AI 正在生成面试题目...' },
    { target: 85, speed: 350, title: '正在根据你的简历定制题目...' },
    { target: 95, speed: 600, title: '即将开始...' }
  ]
  let stageIdx = 0

  function tick() {
    if (stageIdx >= stages.length) return
    const stage = stages[stageIdx]
    if (startProgress.value < stage.target) {
      startProgress.value++
      startingTitle.value = stage.title
      startProgressTimer = setTimeout(tick, stage.speed)
    } else {
      stageIdx++
      tick()
    }
  }
  tick()
}

function stopStartingAnimation() {
  if (startTipTimer) { clearInterval(startTipTimer); startTipTimer = null }
  if (startProgressTimer) { clearTimeout(startProgressTimer); startProgressTimer = null }
}

async function handleStart({ mode, ...voiceOptions }) {
  error.value = ''
  startingAvatar.value = chooseInterviewerAvatar()
  startingInterviewId.value = null
  starting.value = true
  step.value = 'starting'
  startStartingAnimation()

  try {
    const data = await startInterview({
      mode,
      realtime: mode === 'voice' && !!voiceOptions.realtime,
      resume_id: resumeId.value,
      target_position: targetPosition.value,
      job_description: jobDescription.value.trim() || null,
      difficulty: difficulty.value,
      total_questions: totalQuestions.value
    })
    startingInterviewId.value = data.interview_id
    startingAvatar.value = assignInterviewerAvatar(data.interview_id, startingAvatar.value)
    // 完成动画
    startProgress.value = 100
    startingTitle.value = '面试准备完成！'
    stopStartingAnimation()
    await new Promise(r => setTimeout(r, 800))
    if (!lobby.value) return
    if (mode === 'voice') allowVoiceEntry(data.interview_id, voiceOptions)
    router.push(`/interview/${data.interview_id}${mode === 'voice' ? '/live' : ''}`)
  } catch (e) {
    stopStartingAnimation()
    error.value = e.message
    step.value = 2
  } finally {
    starting.value = false
  }
}
</script>

<style scoped>
.resume-page {
  position: relative;
  isolation: isolate;
  min-height: calc(100vh - 76px);
  overflow: hidden;
  padding: clamp(36px, 6vw, 76px) 28px 88px;
  background:
    radial-gradient(ellipse at 12% 12%, color-mix(in srgb, var(--accent-primary) 7%, transparent), transparent 32%),
    linear-gradient(180deg, var(--bg-base), var(--bg));
}
.resume-page::after {
  position: absolute;
  z-index: -1;
  width: 280px;
  height: 280px;
  border: 1px solid color-mix(in srgb, var(--accent-primary) 8%, transparent);
  border-radius: 50%;
  content: "";
  pointer-events: none;
}
.resume-page::after { bottom: -225px; left: -205px; width: 350px; height: 350px; }
.resume-shell { width: min(100%, 1040px); margin: 0 auto; }
.resume-shell--compact { width: min(100%, 720px); }
.resume-heading { margin: 0 0 22px; animation: resume-rise-in .45s ease both; }
.resume-eyebrow { display: flex; align-items: center; gap: 10px; margin-bottom: 15px; color: var(--text-muted); font-size: 11px; font-weight: 650; letter-spacing: .11em; }
.resume-eyebrow-mark { display: grid; width: 25px; height: 25px; place-items: center; border: 1px solid color-mix(in srgb, var(--accent-primary) 24%, transparent); border-radius: 8px; background: var(--accent-soft); color: var(--accent-primary); font-size: 13px; letter-spacing: 0; }
.resume-eyebrow-divider { color: var(--border-hover); }
.resume-heading h1 { margin: 0; color: var(--text-primary); font-size: clamp(26px, 3vw, 34px); font-weight: 650; letter-spacing: -.04em; line-height: 1.35; }
.resume-heading h1 span { color: var(--accent-primary); }
.resume-heading > p { margin: 9px 0 0; color: var(--text-secondary); font-size: 14px; line-height: 1.8; }
.resume-card { overflow: hidden; border: 1px solid var(--border-default); border-radius: 18px; background: var(--bg-card); box-shadow: var(--shadow-md), 0 18px 58px -40px rgba(23, 53, 111, .25); }
.resume-card--form { animation: resume-rise-in .5s .06s ease both; }
.resume-card:not(.resume-card--form) { padding: 24px; }
@keyframes resume-rise-in { from { opacity: 0; transform: translateY(12px); } to { opacity: 1; transform: translateY(0); } }
.resume-form-layout { display: grid; grid-template-columns: minmax(0, 1fr) minmax(0, 1.12fr); align-items: stretch; }
.resume-form-section { min-width: 0; padding: 34px 32px 29px; display: flex; flex-direction: column; }
.resume-upload-section { border-right: 1px solid var(--border-default); background: color-mix(in srgb, var(--bg-surface) 42%, var(--bg-card)); }
.section-heading { display: flex; align-items: flex-start; gap: 13px; margin-bottom: 27px; }
.section-step { display: grid; flex: 0 0 auto; width: 34px; height: 34px; place-items: center; border: 1px solid color-mix(in srgb, var(--accent-primary) 18%, transparent); border-radius: 11px; background: var(--accent-soft); color: var(--accent-primary); font-size: 12px; font-weight: 700; letter-spacing: .02em; }
.section-heading h2 { margin: 1px 0 4px; color: var(--text-primary); font-size: 16px; font-weight: 680; letter-spacing: -.02em; }
.section-heading p { margin: 0; color: var(--text-muted); font-size: 12px; line-height: 1.6; }
.resume-file-input { position: absolute; overflow: hidden; width: 1px; height: 1px; padding: 0; clip: rect(0, 0, 0, 0); clip-path: inset(50%); white-space: nowrap; }
.upload-area { display: flex; min-height: 227px; flex-direction: column; align-items: center; justify-content: center; padding: 24px; border: 1px dashed var(--border-hover); border-radius: 13px; background: var(--bg-card); text-align: center; transition: border-color .18s, background-color .18s, box-shadow .18s; }
.upload-area--dragging, .resume-file-input:focus-visible + .upload-area { border-color: var(--accent-primary); background: var(--accent-soft); box-shadow: 0 0 0 4px color-mix(in srgb, var(--accent-primary) 10%, transparent); }
.upload-icon { display: grid; width: 48px; height: 48px; margin-bottom: 17px; place-items: center; border: 1px solid color-mix(in srgb, var(--accent-primary) 14%, transparent); border-radius: 15px; background: var(--accent-soft); color: var(--accent-primary); }
.upload-title { margin: 0; color: var(--text-primary); font-size: 13px; font-weight: 570; line-height: 1.8; }
.upload-browse, .change-file-button { color: var(--accent-primary); font-weight: 650; cursor: pointer; text-decoration: underline; text-decoration-color: color-mix(in srgb, var(--accent-primary) 36%, transparent); text-underline-offset: 3px; }
.upload-caption { margin: 7px 0 0; color: var(--text-muted); font-size: 11px; }
.upload-limit { margin: 16px 0 0; padding: 5px 10px; border: 1px solid var(--border-default); border-radius: 999px; color: var(--text-muted); font-size: 10px; }
.file-hint { display: flex; align-items: flex-start; gap: 7px; margin: 13px 0 0; color: var(--text-muted); font-size: 11px; line-height: 1.65; }
.file-hint :deep(svg) { flex: 0 0 auto; margin-top: 1px; color: var(--accent-primary); }
.upload-area--has-file { min-height: 115px; align-items: stretch; padding: 16px; }
.selected-file { display: flex; min-width: 0; align-items: center; gap: 10px; text-align: left; }
.selected-file-icon { display: grid; width: 39px; height: 43px; flex: 0 0 auto; place-items: center; border-radius: 10px; background: var(--accent-soft); color: var(--accent-primary); }
.selected-file-details { display: flex; min-width: 0; flex: 1; flex-direction: column; gap: 5px; }
.selected-file-name { overflow: hidden; color: var(--text-primary); font-size: 12px; font-weight: 650; text-overflow: ellipsis; white-space: nowrap; }
.selected-file-caption { color: var(--text-muted); font-size: 10px; }
.change-file-button { flex: 0 0 auto; font-size: 11px; text-decoration: none; }
.remove-file-button { display: grid; width: 30px; height: 30px; flex: 0 0 auto; place-items: center; border: 1px solid var(--border-default); border-radius: 9px; background: var(--bg-card); color: var(--text-muted); }
.remove-file-button:hover { border-color: var(--red); color: var(--red); }
.position-section { display: flex; flex-direction: column; }
.position-section .section-heading { margin-bottom: 26px; }
.form-group { min-width: 0; margin-bottom: 22px; }
.form-group label { display: block; margin-bottom: 9px; color: var(--text-primary); font-size: 13px; font-weight: 620; }
.required-mark { color: var(--red); }
.form-group input, .form-group select, .form-group textarea { display: block; width: 100%; max-width: 100%; min-width: 0; border-radius: 10px; background: var(--bg-input); color: var(--text-primary); font-size: 13px; transition: border-color .18s, background-color .18s, box-shadow .18s; }
.form-group input, .form-group select { min-height: 46px; padding: 0 13px; }
.form-group input:focus, .form-group textarea:focus { background: var(--bg-input-focus); }
.form-group input.input-error, .form-group input.input-error:focus { border-color: var(--red); box-shadow: 0 0 0 3px var(--red-bg); }
.job-description-group { margin-bottom: 0; }
.label-row { display: flex; flex-wrap: wrap; align-items: center; justify-content: space-between; gap: 4px 12px; margin-bottom: 9px; }
.label-row > label { margin-bottom: 0; }
.optional-label { margin-left: 5px; color: var(--text-muted); font-size: 11px; font-weight: 450; }
.label-note { color: var(--text-muted); font-size: 10px; }
.job-description-group textarea { min-height: 130px; padding: 12px 13px; resize: vertical; line-height: 1.8; }
.job-description-group textarea::placeholder, .form-group input::placeholder { color: var(--text-muted); opacity: .85; }
.field-hint { display: flex; flex-wrap: wrap; justify-content: space-between; gap: 4px 12px; margin-top: 8px; color: var(--text-muted); font-size: 10px; line-height: 1.6; }
.character-count { flex: 0 0 auto; font-variant-numeric: tabular-nums; }
.resume-form-footer { margin-top: auto; padding-top: 22px; }
.interview-note { display: flex; align-items: center; gap: 8px; margin-bottom: 15px; color: var(--text-secondary); font-size: 11px; }
.interview-note-mark { display: grid; width: 24px; height: 24px; flex: 0 0 auto; place-items: center; border-radius: 8px; background: var(--accent-soft); color: var(--accent-primary); }
.resume-submit { width: 100%; min-height: 49px; justify-content: space-between; padding: 0 17px; border-radius: 11px; font-size: 13px; box-shadow: 0 7px 17px -10px var(--accent-glow); }
.resume-submit:not(.resume-submit--ready) { background: color-mix(in srgb, var(--accent-primary) 40%, var(--bg-card)); box-shadow: none; }
.submit-hint { display: flex; align-items: center; gap: 6px; margin: 0 0 8px; color: var(--text-muted); font-size: 12px; line-height: 1.6; }
.resume-checklist { margin-top: 20px; padding: 14px 16px; border: 1px solid var(--border-default); border-radius: 12px; background: var(--bg-surface); }
.checklist-title { margin: 0 0 8px; color: var(--text-secondary); font-size: 12px; font-weight: 600; }
.resume-checklist ul { list-style: none; margin: 0; padding: 0; display: grid; gap: 6px; }
.resume-checklist li { display: flex; align-items: flex-start; gap: 7px; color: var(--text-muted); font-size: 12px; line-height: 1.6; }
.resume-checklist li :deep(svg) { margin-top: 3px; color: var(--state-success); }
.resume-submit :deep(svg) { order: 1; transition: transform .18s ease; }
.resume-submit:hover:not(:disabled) :deep(svg) { transform: translateX(3px); }
.error { margin: 0 0 12px; color: var(--red); font-size: 12px; line-height: 1.65; }
.parsed-info, .analysis-card { padding: 21px; }
.parsed-info p { font-size: 14px; margin-bottom: 6px; line-height: 1.6; color: var(--text-secondary); }

.parsing-stage { text-align: center; padding: 30px 0; }
.parsing-icon { font-size: 48px; margin-bottom: 16px; animation: pulse 1.5s ease-in-out infinite; }
.ai-face-anim { margin-bottom: 16px; animation: faceFloat 2s ease-in-out infinite; }
.starting-interviewer-avatar { display: block; width: 88px; height: 88px; margin: 0 auto; border: 2px solid var(--border-default); border-radius: 50%; object-fit: cover; background: var(--bg-hover); }
@keyframes faceFloat { 0%, 100% { transform: translateY(0); } 50% { transform: translateY(-8px); } }
@keyframes pulse { 0%, 100% { transform: scale(1); opacity: 1; } 50% { transform: scale(1.15); opacity: 0.7; } }
.parsing-stage h3 { font-size: 16px; color: var(--text-primary); margin-bottom: 20px; }
.progress-bar-wrapper {
  width: 100%; height: 8px; background: var(--bg-hover); border-radius: 4px; overflow: hidden; margin-bottom: 8px;
}
.progress-bar {
  height: 100%; border-radius: 4px; transition: width 0.3s ease;
  background: var(--accent-primary);
  background-size: 200% 100%;
  animation: shimmer 2s linear infinite;
}
@keyframes shimmer { 0% { background-position: 200% 0; } 100% { background-position: -200% 0; } }
.progress-text { font-size: 13px; color: var(--text-muted); margin-bottom: 24px; }
.tips-area {
  min-height: 50px; display: flex; align-items: center; justify-content: center;
  background: var(--bg-card); border: 1px solid var(--border-default);
  border-radius: 8px; padding: 14px 20px;
}
.tip-text { font-size: 13px; color: var(--text-secondary); line-height: 1.6; margin: 0; }
.tip-fade-enter-active, .tip-fade-leave-active { transition: all 0.4s ease; }
.tip-fade-enter-from { opacity: 0; transform: translateY(8px); }
.tip-fade-leave-to { opacity: 0; transform: translateY(-8px); }

.analysis-card { border: 1px solid var(--border-default); }
.analysis-score { display: flex; align-items: center; gap: 12px; margin-bottom: 14px; }
.score-badge {
  width: 48px; height: 48px; border-radius: 50%; display: flex; align-items: center;
  justify-content: center; color: white; font-size: 18px; font-weight: 700;
  box-shadow: var(--shadow-sm);
}
.score-text { font-size: 14px; color: var(--text-muted); }
.analysis-summary {
  font-size: 14px; line-height: 1.8; color: var(--text-secondary); margin-bottom: 16px;
  padding: 10px 14px; background: var(--bg-card); border-radius: 8px;
}
.analysis-section { margin-bottom: 14px; }
.analysis-section h4 { font-size: 14px; margin-bottom: 8px; color: var(--accent-light); }
.tag-list { display: flex; flex-wrap: wrap; gap: 8px; }
.tag { padding: 3px 10px; border-radius: 8px; font-size: 12px; }
.tag-green { background: rgba(128, 128, 128,0.1); color: var(--green); }
.tag-red { background: rgba(128, 128, 128,0.1); color: var(--red); }
.analysis-two-col { display: grid; grid-template-columns: 1fr 1fr; gap: 16px; margin-bottom: 14px; }
.analysis-two-col ul, .analysis-section ul { list-style: none; padding: 0; }
.analysis-two-col li, .analysis-section li {
  font-size: 13px; line-height: 1.8; padding-left: 14px; position: relative; color: var(--text-secondary);
}
.analysis-two-col li::before, .analysis-section li::before {
  content: '•'; position: absolute; left: 0; color: var(--text-muted);
}

/* ---- 移动端适配：长英文技能名/链接不换行会把卡片撑破 ---- */
.parsed-info p,
.analysis-summary,
.analysis-section li,
.analysis-two-col li {
  overflow-wrap: anywhere;
  word-break: break-word;
}
.tag {
  max-width: 100%;
  overflow-wrap: anywhere;
}
.analysis-two-col > div {
  min-width: 0;
}

.resume-history { padding: 24px 32px 29px; border-top: 1px solid var(--border-default); background: var(--bg-card); }
.history-heading { display: flex; align-items: flex-start; justify-content: space-between; gap: 16px; margin-bottom: 15px; }
.history-eyebrow { margin: 0 0 4px; color: var(--accent-primary); font-size: 10px; font-weight: 700; letter-spacing: .08em; }
.history-heading h2 { margin: 0; color: var(--text-primary); font-size: 15px; }
.history-heading p:last-child { margin: 5px 0 0; color: var(--text-muted); font-size: 11px; line-height: 1.6; }
.history-refresh { flex: 0 0 auto; padding: 7px 10px; border: 1px solid var(--border-default); border-radius: 8px; background: var(--bg-card); color: var(--text-secondary); font-size: 11px; }
.history-refresh:disabled,.history-use:disabled,.history-retry:disabled { opacity: .55; cursor: wait; }
.history-list { display: grid; gap: 8px; }
.history-item { display: flex; min-width: 0; align-items: center; gap: 11px; padding: 11px 12px; border: 1px solid var(--border-default); border-radius: 10px; background: var(--bg-surface); }
.history-file-icon { display: grid; width: 34px; height: 36px; flex: 0 0 auto; place-items: center; border-radius: 9px; background: var(--accent-soft); color: var(--accent-primary); }
.history-info { display: grid; min-width: 0; flex: 1; gap: 4px; }
.history-info strong { overflow: hidden; color: var(--text-primary); font-size: 11px; text-overflow: ellipsis; white-space: nowrap; }
.history-info span { overflow: hidden; color: var(--text-muted); font-size: 10px; text-overflow: ellipsis; white-space: nowrap; }
.history-reason { white-space: normal !important; overflow: visible !important; color: var(--state-error) !important; font-size: 11px !important; line-height: 1.55; }
.history-status { flex: 0 0 auto; display: inline-flex; align-items: center; gap: 4px; padding: 4px 7px; border-radius: 99px; background: var(--bg-hover); color: var(--text-muted); font-size: 9px; }
.history-foot { display: flex; justify-content: flex-end; margin-top: 10px; }
.history-delete {
  min-height: 32px;
  padding: 0 12px;
  border: 1px solid var(--state-error);
  border-radius: var(--radius-pill);
  background: transparent;
  color: var(--state-error);
  font-size: 12px;
  cursor: pointer;
}
.history-delete:hover:not(:disabled) { background: var(--red-bg); }
.history-delete:disabled { opacity: .55; cursor: wait; }

.history-retry-all { padding: 7px 12px; border: 1px solid var(--border-default); border-radius: 8px; background: var(--bg-card); color: var(--text-secondary); font-size: 12px; cursor: pointer; }
.history-retry-all:hover:not(:disabled) { color: var(--text-primary); border-color: var(--border-hover); }
.history-status--completed { background: rgba(22,163,74,.1); color: #15803d; }
.history-status--parsing,.history-status--pending { background: rgba(37,99,235,.1); color: var(--accent-primary); }
.history-status--failed { background: rgba(220,38,38,.1); color: var(--red); }
.history-use,.history-retry { flex: 0 0 auto; padding: 7px 9px; border: 1px solid color-mix(in srgb, var(--accent-primary) 22%, transparent); border-radius: 8px; background: var(--accent-soft); color: var(--accent-primary); font-size: 10px; font-weight: 620; }
.history-retry { border-color: color-mix(in srgb, var(--red) 24%, transparent); background: rgba(220,38,38,.06); color: var(--red); }
.history-empty { padding: 15px; border: 1px dashed var(--border-default); border-radius: 9px; color: var(--text-muted); font-size: 11px; text-align: center; }
.history-error { margin: 0 0 10px; color: var(--red); font-size: 11px; }
.retry-current { width: 100%; margin: 0 0 10px; padding: 9px; border: 1px solid color-mix(in srgb, var(--red) 24%, transparent); border-radius: 9px; background: rgba(220,38,38,.06); color: var(--red); font-size: 12px; font-weight: 600; }

@media (max-width: 760px) {
  .resume-page { min-height: calc(100vh - 64px); padding: 34px 20px 64px; }
  .resume-form-layout { grid-template-columns: minmax(0, 1fr); }
  .resume-upload-section { border-right: 0; border-bottom: 1px solid var(--border-default); }
  .resume-form-section { padding: 26px; }
  .resume-history { padding: 22px 26px; }
  .history-item { flex-wrap: wrap; }
  .history-info { flex-basis: calc(100% - 48px); }
  .history-status { margin-left: 45px; }
  .upload-area { min-height: 178px; }
  .upload-area--has-file { min-height: 104px; }
}
@media (max-width: 480px) {
  .resume-page { padding: 30px 15px 48px; }
  :global(body:has(.resume-page) .bug-report-wrapper) { display: none; }
  .resume-heading { margin-bottom: 22px; }
  .resume-eyebrow { flex-wrap: wrap; gap: 7px; font-size: 9px; }
  .resume-heading h1 { font-size: 29px; }
  .resume-heading > p { font-size: 13px; }
  .resume-card { border-radius: 14px; }
  .resume-form-section { padding: 22px 19px; }
  .resume-history { padding: 20px 19px; }
  .history-item { gap: 8px; }
  .history-status { margin-left: 42px; }
  .history-use,.history-retry { margin-left: auto; }
  .section-heading { margin-bottom: 22px; }
  .position-section .section-heading { margin-bottom: 22px; }
  .upload-area { padding: 20px 14px; }
  .upload-title { font-size: 12px; }
  .field-hint { font-size: 9px; }
  .label-note { display: none; }
}

@media (prefers-reduced-motion: reduce) {
  .resume-heading,
  .resume-card--form { animation: none; }
}

@media (max-width: 640px) {
  .resume-card:not(.resume-card--form) { padding: 16px; }
  /* 24px → 16px，给内容多留 16px 宽度 */
  .parsed-info,
  .analysis-card {
    padding: 16px;
  }
  /* 双栏在 375px 屏上每栏仅约 135px，改为单栏上下排列 */
  .analysis-two-col {
    grid-template-columns: 1fr;
    gap: 12px;
  }
}
</style>
