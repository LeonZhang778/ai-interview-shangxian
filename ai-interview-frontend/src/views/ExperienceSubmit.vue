<template>
  <div class="submit-page">
    <div class="page-header">
      <h1>{{ isEditMode ? '编辑面经' : '投稿面经' }}</h1>
      <p>{{ isEditMode ? '修改后的内容会重新进入审核流程，请确认信息准确' : '分享真实面试经历，帮助更多人准备面试' }}</p>
    </div>

    <div class="form-container">
      <form @submit.prevent="handleSubmit">
        <div class="form-row">
          <div class="form-group">
            <label for="f-title">标题 <span class="required" aria-hidden="true">*</span><span class="sr-only">必填</span></label>
            <input id="f-title" v-model="form.title" type="text" maxlength="100" placeholder="例如：字节跳动后端开发一面总结" required />
          </div>
        </div>

        <div class="form-row form-row-2">
          <div class="form-group">
            <label for="f-company">公司 <span class="required" aria-hidden="true">*</span><span class="sr-only">必填</span></label>
            <input id="f-company" v-model="form.company" type="text" maxlength="50" placeholder="例如：字节跳动" required list="company-list" />
            <datalist id="company-list">
              <option v-for="c in commonCompanies" :key="c" :value="c" />
            </datalist>
          </div>
          <div class="form-group">
            <label for="f-position">岗位 <span class="required" aria-hidden="true">*</span><span class="sr-only">必填</span></label>
            <input id="f-position" v-model="form.position" type="text" maxlength="50" placeholder="例如：后端开发" required list="position-list" />
            <datalist id="position-list">
              <option v-for="p in commonPositions" :key="p" :value="p" />
            </datalist>
          </div>
        </div>

        <div class="form-row form-row-2">
          <div class="form-group">
            <label for="f-level">级别</label>
            <select id="f-level" v-model="form.level">
              <option value="">请选择</option>
              <option v-for="l in levels" :key="l" :value="l">{{ l }}</option>
            </select>
          </div>
          <div class="form-group">
            <label for="f-round">轮次</label>
            <select id="f-round" v-model="form.round">
              <option value="">请选择</option>
              <option v-for="r in rounds" :key="r" :value="r">{{ r }}</option>
            </select>
          </div>
        </div>

        <div class="form-group">
          <label for="f-summary">摘要</label>
          <textarea
            id="f-summary"
            v-model="form.summary"
            rows="2"
            maxlength="200"
            placeholder="可选；留空时自动截取正文首段作为摘要"
          ></textarea>
          <span class="field-hint">不填也可以，系统会从正文第一段自动生成，列表页展示前 120 字。</span>
        </div>

        <div class="form-group">
          <label for="f-content">面经内容 <span class="required" aria-hidden="true">*</span><span class="sr-only">必填</span></label>

          <!-- 工具栏：按「格式 / 导入 / 状态」分组，每个按钮都有可读标签 -->
          <div class="editor-toolbar" role="toolbar" aria-label="正文编辑工具栏">
            <div class="toolbar-group" role="group" aria-label="文字格式">
              <button type="button" aria-label="加粗" title="加粗" @click="insertFormat('**', '**')"><strong>B</strong></button>
              <button type="button" aria-label="斜体" title="斜体" @click="insertFormat('*', '*')"><em>I</em></button>
              <button type="button" aria-label="标题" title="标题" @click="insertFormat('### ', '')">H</button>
              <button type="button" aria-label="引用" title="引用" @click="insertFormat('> ', '')">&ldquo;</button>
              <button type="button" aria-label="无序列表" title="无序列表" @click="insertFormat('- ', '')">&bull;</button>
              <button type="button" aria-label="代码块" title="代码块" @click="insertFormat('```\\n', '\\n```')">&lt;/&gt;</button>
            </div>

            <span class="toolbar-divider" aria-hidden="true"></span>

            <div class="toolbar-group" role="group" aria-label="导入与预览">
              <button type="button" aria-label="从文本文件导入正文" title="从 .txt / .md 文件导入" @click="fileInput?.click()">
                <BaseIcon name="file-text" :size="13" /> 导入
              </button>
              <input ref="fileInput" type="file" accept=".txt,.md,.text,.markdown" class="sr-only" @change="handleFileImport" />
              <button
                type="button"
                class="preview-toggle"
                :class="{ active: showPreview }"
                :aria-pressed="showPreview"
                aria-label="切换预览"
                @click="showPreview = !showPreview"
              >{{ showPreview ? '返回编辑' : '预览' }}</button>
            </div>

            <span class="toolbar-divider" aria-hidden="true"></span>

            <!-- 字数统计靠右，带明确上限 -->
            <span class="char-count" :class="{ 'near-limit': charRatio > 0.9, 'at-limit': charRatio >= 1 }">
              {{ form.content.length }} / {{ MAX_CONTENT }}
            </span>
          </div>

          <textarea
            v-if="!showPreview"
            id="f-content"
            ref="contentRef"
            v-model="form.content"
            :maxlength="MAX_CONTENT"
            placeholder="请按 Markdown 书写，例如：面试流程、题目、回答思路、复盘建议。系统会清理复杂 HTML 与 SVG，避免详情页样式异常。"
            required
          ></textarea>
          <div v-else class="markdown-preview" v-html="renderedContent"></div>
        </div>

        <div class="form-group">
          <label for="f-tags">标签<span class="label-hint">（最多 5 个，用于列表筛选）</span></label>
          <div class="tags-input">
            <div v-if="form.tags.length" class="tags-list">
              <span v-for="(tag, i) in form.tags" :key="i" class="tag-item">
                {{ tag }}
                <button type="button" class="tag-remove" :aria-label="`移除标签 ${tag}`" @click="removeTag(i)">
                  <BaseIcon name="x" :size="12" />
                </button>
              </span>
            </div>
            <input
              id="f-tags"
              v-model="tagInput"
              type="text"
              maxlength="20"
              :placeholder="form.tags.length >= MAX_TAGS ? '已达 5 个标签上限' : '输入标签后按回车添加'"
              :disabled="form.tags.length >= MAX_TAGS"
              @keydown.enter.prevent="addTag"
            />
          </div>
          <div class="suggested-tags">
            <span class="suggested-label">常用：</span>
            <button
              v-for="t in suggestedTags"
              :key="t"
              type="button"
              class="suggested-btn"
              :class="{ selected: form.tags.includes(t) }"
              :aria-pressed="form.tags.includes(t)"
              :disabled="!form.tags.includes(t) && form.tags.length >= MAX_TAGS"
              @click="toggleSuggestedTag(t)"
            >{{ t }}</button>
          </div>
        </div>

        <div class="form-group anonymous-row">
          <label class="switch-label" for="f-anon">
            <input id="f-anon" type="checkbox" v-model="form.is_anonymous" />
            <span class="switch-text">匿名发布</span>
          </label>
          <span class="field-hint">开启后列表与详情页只显示「匿名用户」，不会展示你的昵称。</span>
        </div>

        <!-- 底部操作栏：sticky 固定，随时可提交，不用滚到底 -->
        <div class="form-actions">
          <span v-if="isDirty" class="unsaved-hint" role="status">
            <BaseIcon name="alert-triangle" :size="13" /> 有未保存的修改
          </span>
          <div class="form-actions-btns">
            <button type="button" class="btn-cancel" @click="handleCancel">取消</button>
            <button v-if="!isEditMode" type="button" class="btn-draft" :disabled="submitting" @click="saveDraft">保存草稿</button>
            <button type="submit" class="btn-submit" :disabled="submitting">
              {{ submitting ? '提交中...' : '提交审核' }}
            </button>
          </div>
        </div>
      </form>
    </div>
  </div>
</template>

<script setup>
import { ref, reactive, computed, onMounted, nextTick } from 'vue'
import { useRoute, useRouter } from 'vue-router'
import { submitExperience, getMyExperienceDetail, updateMyExperience } from '../api/experience'
import BaseIcon from '../components/BaseIcon.vue'
import { renderExperienceContent } from '../utils/experienceContent'

const route = useRoute()
const router = useRouter()
const contentRef = ref(null)
const fileInput = ref(null)
const showPreview = ref(false)
const submitting = ref(false)
const tagInput = ref('')
const isEditMode = computed(() => Boolean(route.params.id))

const form = reactive({
  title: '',
  company: '',
  position: '',
  content: '',
  level: '',
  round: '',
  summary: '',
  tags: [],
  is_anonymous: false
})

const levels = ['校招', '1-3年', '3-5年', '5年以上']
const rounds = ['一面', '二面', '三面', 'HR 面', '综合']
const commonCompanies = ['字节跳动', '腾讯', '阿里巴巴', '美团', '百度', '京东', '快手', '小红书', '华为', '小米', '网易', '拼多多', '滴滴', '蚂蚁集团']
const commonPositions = ['后端开发', '前端开发', '算法工程师', '测试开发', '产品经理', '数据分析', '运维工程师', '客户端开发', 'Java 开发', 'Python 开发']
const suggestedTags = ['算法', '系统设计', '数据库', '网络', '操作系统', '项目经验', 'HR 面', '手撕代码', '八股文', '场景题']

// 与后端 MAX_TAGS / 正文字数上限保持一致，避免前后端口径不一致
const MAX_TAGS = 5
const MAX_CONTENT = 20000

const charRatio = computed(() => (form.content.length || 0) / MAX_CONTENT)

// 有未保存改动时给出提示（对比打开表单时的初始快照）
const snapshot = ref('')
const isDirty = computed(() => snapshot.value !== '' && snapshot.value !== JSON.stringify(form))

const renderedContent = computed(() => renderExperienceContent(form.content || ''))

function handleFileImport(event) {
  const file = event.target.files?.[0]
  if (!file) return
  const reader = new FileReader()
  reader.onload = (e) => {
    form.content = String(e.target?.result || '')
  }
  reader.readAsText(file)
  event.target.value = ''
}

function insertFormat(prefix, suffix) {
  const el = contentRef.value
  if (!el) return
  const start = el.selectionStart
  const end = el.selectionEnd
  const selected = form.content.substring(start, end)
  const replacement = prefix + selected + suffix
  form.content = form.content.substring(0, start) + replacement + form.content.substring(end)
}

function addTag() {
  const tag = tagInput.value.trim()
  if (tag && !form.tags.includes(tag) && form.tags.length < MAX_TAGS) {
    form.tags.push(tag)
    tagInput.value = ''
  }
}

/** 常用标签可点选/取消，状态与已选标签保持同步 */
function toggleSuggestedTag(tag) {
  const i = form.tags.indexOf(tag)
  if (i >= 0) {
    form.tags.splice(i, 1)
    return
  }
  if (form.tags.length < MAX_TAGS) form.tags.push(tag)
}

function removeTag(index) {
  form.tags.splice(index, 1)
}

function handleCancel() {
  if (isDirty.value && !confirm('当前有未保存的内容，确定离开吗？')) return
  router.push(isEditMode.value ? '/my/experiences' : '/experiences')
}

function saveDraft() {
  localStorage.setItem('experience-draft', JSON.stringify(form))
  alert('草稿已保存，下次进入投稿页会自动回填')
}

async function handleSubmit() {
  if (!form.title || !form.company || !form.position || !form.content) {
    alert('请填写必填项')
    return
  }

  submitting.value = true
  try {
    if (isEditMode.value) {
      await updateMyExperience(route.params.id, form)
      alert('面经已更新，并重新进入审核队列')
      router.push('/my/experiences')
    } else {
      await submitExperience(form)
      localStorage.removeItem('experience-draft')
      alert('投稿成功，内容将进入审核队列')
      router.push('/experiences')
    }
  } catch (e) {
    alert(e.response?.data?.message || '提交失败，请重试')
  } finally {
    submitting.value = false
  }
}

async function loadEditData() {
  try {
    const data = await getMyExperienceDetail(route.params.id)
    Object.assign(form, {
      title: data.title || '',
      company: data.company || '',
      position: data.position || '',
      content: data.content || '',
      level: data.level || '',
      round: data.round || '',
      summary: data.summary || '',
      tags: Array.isArray(data.tags) ? [...data.tags] : [],
      is_anonymous: !!data.is_anonymous
    })
  } catch {
    alert('加载投稿失败')
    router.push('/my/experiences')
  }
}

onMounted(async () => {
  if (isEditMode.value) {
    await loadEditData()
  } else {
    const draft = localStorage.getItem('experience-draft')
    if (draft) {
      try {
        Object.assign(form, JSON.parse(draft))
      } catch {
        // ignore malformed draft
      }
    }
  }
  // 数据回填完再打快照，作为「未保存修改」的判断基准
  await nextTick()
  snapshot.value = JSON.stringify(form)
})
</script>

<style scoped>
.submit-page {
  min-height: 100vh;
  padding-bottom: 60px;
}

.page-header {
  background: var(--bg-surface);
  padding: 48px 20px 40px;
  text-align: center;
  border-bottom: 1px solid var(--border-default);
}

.page-header h1 {
  font-family: "Noto Sans SC", sans-serif;
  font-size: 32px;
  font-weight: 800;
  margin: 0 0 10px;
  color: var(--text-primary);

}

.page-header p {
  font-size: 16px;
  color: var(--text-muted);
  margin: 0;
}

.form-container {
  /* 800 是表单内容宽度，24px 内边距要加在外面，才能与详情页阅读列对齐 */
  max-width: 848px;
  margin: 32px auto 0;
  padding: 0 24px;
}

form {
  background: var(--bg-card);
  border: 1px solid var(--border-default);
  border-radius: var(--radius-md);
  padding: 28px;
}

.form-row {
  margin-bottom: 20px;
}

.form-row-2 {
  display: grid;
  grid-template-columns: 1fr 1fr;
  gap: 16px;
}

.form-group {
  margin-bottom: 20px;
}

.form-group label {
  display: block;
  font-size: 14px;
  font-weight: 600;
  color: var(--text-secondary);
  margin-bottom: 8px;
}

/* 必填星号：用红而非灰，与「可选」字段形成有效视觉区分 */
.required {
  color: #dc2626;
  font-weight: 700;
}

.label-hint {
  font-weight: 400;
  color: var(--text-muted);
  font-size: 12px;
}

/* 字段说明：解释自动行为，减少用户猜测 */
.field-hint {
  display: block;
  margin-top: 6px;
  font-size: 12px;
  color: var(--text-muted);
  line-height: 1.6;
}

/* 仅供屏幕阅读器，视觉隐藏 */
.sr-only {
  position: absolute;
  width: 1px; height: 1px;
  padding: 0; margin: -1px;
  overflow: hidden;
  clip: rect(0, 0, 0, 0);
  white-space: nowrap;
  border: 0;
}

input[type="text"],
select,
textarea {
  width: 100%;
  padding: 10px 14px;
  background: var(--bg-input);
  border: 1px solid var(--border-default);
  border-radius: var(--radius-md);
  color: var(--text-primary);
  font-size: 14px;
  outline: none;
  transition: border-color 0.12s, box-shadow 0.12s;
  box-sizing: border-box;
  font-family: inherit;
}

input::placeholder,
textarea::placeholder {
  color: var(--text-muted);
}

input:focus,
select:focus,
textarea:focus {
  border-color: var(--border-focus);
  box-shadow: 0 0 0 2px var(--accent-soft);
}

textarea {
  resize: vertical;
  line-height: 1.6;
}

/* 正文编辑器：给足高度，长面经不用在小框里滚 */
.form-group textarea#f-content {
  min-height: 360px;
}

.editor-toolbar {
  display: flex;
  align-items: center;
  gap: 6px;
  margin-bottom: 8px;
  padding: 6px 8px;
  background: var(--bg-surface);
  border: 1px solid var(--border-default);
  border-radius: var(--radius-md) var(--radius-md) 0 0;
  border-bottom: none;
  flex-wrap: wrap;
}

/* 工具栏分组：格式 / 导入 / 计数，避免 9 个按钮平铺成一堆 */
.toolbar-group {
  display: inline-flex;
  align-items: center;
  gap: 2px;
}

.toolbar-divider {
  width: 1px;
  height: 18px;
  background: var(--border-default);
  margin: 0 4px;
  flex-shrink: 0;
}

.editor-toolbar + textarea,
.editor-toolbar + .markdown-preview {
  border-radius: 0 0 var(--radius-md) var(--radius-md);
}

.editor-toolbar button {
  padding: 4px 10px;
  background: transparent;
  border: 1px solid transparent;
  border-radius: 4px;
  color: var(--text-secondary);
  cursor: pointer;
  font-size: 13px;
  transition: all 0.2s;
}

.editor-toolbar button:hover {
  background: var(--bg-hover);
  border-color: var(--border-default);
}

.toolbar-divider {
  width: 1px;
  background: var(--border-default);
  margin: 0 4px;
}

.char-count {
  font-size: 12px;
  color: var(--text-dim);
  padding: 0 4px;
  display: inline-flex;
  align-items: center;
}

.preview-toggle.active {
  background: rgba(128, 128, 128,0.15);
  color: var(--accent-purple);
}

.markdown-preview {
  min-height: 300px;
  padding: 16px;
  background: var(--bg-surface);
  border: 1px solid var(--border-default);
  color: var(--text-primary);
  line-height: 1.8;
  font-size: 14px;
}

.markdown-preview :deep(svg) {
  display: none !important;
}

.markdown-preview :deep(*) {
  max-width: 100%;
}

.markdown-preview :deep(pre) {
  background: var(--bg-base);
  color: #f3f4f6;
  padding: 12px;
  border-radius: 8px;
  overflow-x: auto;
}

.markdown-preview :deep(code) {
  background: var(--bg-base);
  padding: 2px 6px;
  border-radius: 4px;
  font-size: 13px;
}

.markdown-preview :deep(blockquote) {
  border-left: 3px solid var(--accent-primary);
  padding: 10px 12px;
  margin: 10px 0;
  color: var(--text-secondary);
  background: var(--bg-hover);
}

.markdown-preview :deep(table) {
  width: 100%;
  border-collapse: collapse;
}

.markdown-preview :deep(th),
.markdown-preview :deep(td) {
  border: 1px solid var(--border-default);
  padding: 8px 10px;
}

.tags-input {
  background: var(--bg-input);
  border: 1px solid var(--border-default);
  border-radius: var(--radius-md);
  padding: 8px;
  display: flex;
  flex-wrap: wrap;
  gap: 8px;
  align-items: center;
}

.tags-input:focus-within {
  border-color: var(--border-focus);
  box-shadow: 0 0 0 2px var(--accent-soft);
}

.tags-input input {
  border: none;
  background: transparent;
  flex: 1;
  min-width: 120px;
  padding: 4px;
  font-size: 14px;
  color: var(--text-primary);
}

.tags-input input:focus {
  outline: none;
  box-shadow: none;
}

.tags-list {
  display: flex;
  flex-wrap: wrap;
  gap: 6px;
}

.tag-item {
  display: flex;
  align-items: center;
  gap: 4px;
  padding: 3px 6px 3px 10px;
  background: var(--tag-purple-bg);
  color: var(--accent-purple);
  border-radius: var(--radius-pill);
  font-size: 13px;
}

/* 移除按钮：24px 点击区，图标 12px，避免小到点不中 */
.tag-remove {
  display: inline-flex;
  align-items: center;
  justify-content: center;
  width: 24px;
  height: 24px;
  margin-right: -4px;
  background: none;
  border: none;
  border-radius: 50%;
  color: var(--accent-purple);
  cursor: pointer;
  padding: 0;
  line-height: 1;
}

.tag-remove:hover {
  background: color-mix(in srgb, var(--accent-purple) 14%, transparent);
}

.tag-remove:focus-visible {
  outline: 2px solid var(--accent-soft);
  outline-offset: 1px;
}

.suggested-tags {
  margin-top: 8px;
  display: flex;
  flex-wrap: wrap;
  gap: 6px;
  align-items: center;
  font-size: 12px;
  color: var(--text-muted);
}

.suggested-label { color: var(--text-muted); }

.suggested-btn {
  padding: 4px 12px;
  background: var(--bg-card);
  border: 1px solid var(--border-default);
  border-radius: var(--radius-pill);
  color: var(--text-secondary);
  font-size: 12px;
  font-family: inherit;
  cursor: pointer;
  transition: border-color .12s, background .12s, color .12s;
}

.suggested-btn:hover:not(:disabled) {
  border-color: var(--border-hover);
  color: var(--accent-primary);
}

.suggested-btn:disabled {
  opacity: 0.45;
  cursor: not-allowed;
}

/* 已选：实心强调色，一眼能看出哪些已加上 */
.suggested-btn.selected {
  background: var(--accent-primary);
  border-color: var(--accent-primary);
  color: var(--on-accent);
  font-weight: 600;
}

.suggested-btn.selected:hover {
  background: var(--accent-dark);
  border-color: var(--accent-dark);
}

.suggested-btn:focus-visible {
  outline: 2px solid var(--accent-soft);
  outline-offset: 2px;
}

.anonymous-row {
  margin-top: 4px;
}

.switch-label {
  display: flex;
  align-items: center;
  gap: 10px;
  cursor: pointer;
  font-size: 14px;
  color: var(--text-secondary);
}

.switch-label input[type="checkbox"] {
  width: 18px;
  height: 18px;
  accent-color: var(--accent-primary);
}

/* 底部操作栏：sticky 贴底，长表单随时可提交，无需滚到底 */
.form-actions {
  position: sticky;
  bottom: 0;
  z-index: 20;
  display: flex;
  align-items: center;
  justify-content: flex-end;
  gap: 12px;
  margin: 8px -28px -28px;
  padding: 14px 28px;
  background: var(--bg-card);
  border-top: 1px solid var(--border-default);
  border-radius: 0 0 var(--radius-md) var(--radius-md);
}

.form-actions-btns {
  display: flex;
  align-items: center;
  gap: 10px;
  margin-left: auto;
}

/* 未保存提示：状态信息，不与按钮抢注意力 */
.unsaved-hint {
  display: inline-flex;
  align-items: center;
  gap: 4px;
  margin-right: auto;
  font-size: 12px;
  color: var(--state-warning);
}

.btn-cancel {
  height: 40px;
  padding: 0 18px;
  background: transparent;
  border: 1px solid var(--border-default);
  border-radius: var(--radius-md);
  color: var(--text-secondary);
  font-size: 14px;
  font-family: inherit;
  cursor: pointer;
}

.btn-cancel:hover {
  border-color: var(--border-hover);
  background: var(--bg-hover);
}

.btn-draft {
  height: 40px;
  padding: 0 20px;
  border-radius: var(--radius-md);
  font-size: 14px;
  font-weight: 600;
  font-family: inherit;
  background: var(--bg-card);
  color: var(--text-secondary);
  border: 1px solid var(--border-default);
  cursor: pointer;
  transition: border-color .12s, background .12s;
}

.btn-draft:hover:not(:disabled) {
  border-color: var(--border-hover);
  background: var(--bg-hover);
}

.btn-draft:disabled { opacity: 0.6; cursor: not-allowed; }

.btn-submit {
  height: 40px;
  padding: 0 28px;
  border-radius: var(--radius-md);
  font-size: 14px;
  font-weight: 700;
  font-family: inherit;
  background: var(--accent-primary); color: var(--on-accent);
  border: none;
  cursor: pointer;
  transition: background .12s;
}

.btn-submit:hover:not(:disabled) {
  background: var(--accent-dark);
  box-shadow: var(--shadow-sm);
}

.btn-submit:disabled {
  opacity: 0.6;
  cursor: not-allowed;
}

.btn-cancel:focus-visible,
.btn-draft:focus-visible,
.btn-submit:focus-visible {
  outline: 2px solid var(--accent-soft);
  outline-offset: 2px;
}

/* 字数统计：靠右并与工具栏基线对齐 */
.editor-toolbar .char-count {
  margin-left: auto;
  font-size: 12px;
  color: var(--text-muted);
  font-variant-numeric: tabular-nums;
  padding: 0 4px;
}

/* 接近上限变橙、到达上限变红，提示可写入余量 */
.editor-toolbar .char-count.near-limit { color: var(--state-warning); font-weight: 600; }
.editor-toolbar .char-count.at-limit { color: var(--state-error); font-weight: 700; }

@media (max-width: 768px) {
  .page-header { padding: 36px 16px 32px; }
  .page-header h1 { font-size: 26px; }
  .form-container { padding: 0 16px; }
  form { padding: 20px; }
  .form-row-2 { grid-template-columns: 1fr; }
  .form-actions { margin: 8px -20px -20px; padding: 12px 20px; flex-wrap: wrap; }
  .form-actions-btns { width: 100%; }
  .btn-cancel, .btn-draft, .btn-submit { flex: 1; text-align: center; justify-content: center; }
  .unsaved-hint { width: 100%; }
  .editor-toolbar .char-count { margin-left: 0; }
}
</style>
