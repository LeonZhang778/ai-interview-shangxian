<template>
  <dialog ref="dialog" class="preview" :class="{ expanded }" aria-labelledby="preview-title"
    @cancel.prevent="dismiss" @click.self="dismiss">
    <header>
      <BaseIcon name="file-text" :size="20" />
      <h2 id="preview-title" :title="filename">{{ filename }}</h2>
      <a v-if="downloadUrl" :href="downloadUrl" :download="filename" class="download"><BaseIcon name="download" :size="16" />下载原件</a>
      <button @click="expanded = !expanded">{{ expanded ? '退出全屏' : '全屏' }}</button>
      <button autofocus aria-label="关闭预览" @click="$emit('close')"><BaseIcon name="x" :size="19" /></button>
    </header>
    <div class="layout">
      <section class="reader" aria-label="简历原件">
        <div class="controls">
          <template v-if="pages > 1">
            <button aria-label="上一页" :disabled="page <= 1" @click="turn(page - 1)"><BaseIcon name="chevron-left" :size="16" /></button>
            <span>{{ page }} / {{ pages }}</span>
            <button aria-label="下一页" :disabled="page >= pages" @click="turn(page + 1)"><BaseIcon name="chevron-right" :size="16" /></button>
            <i></i>
          </template>
          <span v-else-if="ready && kind !== 'text'">1 / 1</span>
          <button aria-label="缩小" :disabled="!ready || scale <= 0.2" @click="zoom(scale / 1.2)">−</button>
          <span>{{ Math.round(scale * 100) }}%</span>
          <button aria-label="放大" :disabled="!ready || scale >= 4" @click="zoom(scale * 1.2)">＋</button>
          <button :disabled="!ready" :aria-pressed="fitting" @click="fit">适应宽度</button>
        </div>
        <div ref="stage" class="stage">
          <div v-show="kind === 'pdf'" ref="pdfContainer" class="viewport"><div class="pdfViewer"></div></div>
          <iframe v-if="kind === 'docx'" ref="wordFrame" title="Word 简历原件" sandbox="allow-same-origin"></iframe>
          <div v-if="kind === 'text'" ref="textContainer" class="viewport"><pre :style="{ zoom: scale }">{{ text }}</pre></div>
          <div v-if="error" class="message" role="alert">
            <BaseIcon name="alert-triangle" :size="24" />
            <strong>无法预览简历</strong><p>{{ error }}</p>
            <button @click="load"><BaseIcon name="refresh" :size="15" />重新加载</button>
          </div>
          <div v-else-if="!ready" class="message" role="status">正在加载简历原件…</div>
        </div>
      </section>
      <aside>
        <h3>简历信息</h3>
        <div class="owner"><strong>{{ resume.user_name || `用户 #${resume.user_id}` }}</strong><small>{{ resume.user_email || '未填写邮箱' }}</small></div>
        <dl>
          <div><dt>目标职位</dt><dd>{{ resume.target_position || '未填写' }}</dd></div>
          <div><dt>上传时间</dt><dd>{{ uploaded }}</dd></div>
          <div><dt>AI 解析状态</dt><dd :class="resume.status">{{ status }}</dd></div>
          <div><dt>关联面试</dt><dd>{{ resume.interview_count }} 场</dd></div>
        </dl>
        <button class="details" @click="$emit('detail')">查看 AI 解析资料<BaseIcon name="chevron-right" :size="15" /></button>
        <p v-if="kind === 'docx'">Word 在线预览的字体和分页可能与本地略有差异。</p>
      </aside>
    </div>
  </dialog>
</template>

<script setup>
import { nextTick, onBeforeUnmount, onMounted, ref } from 'vue'
import { resumeApi } from '../api'
import BaseIcon from './BaseIcon.vue'

const props = defineProps({ resume: Object, status: String, uploaded: String })
const emit = defineEmits(['close', 'detail'])
const filename = props.resume.file_name || `简历-${props.resume.id}`
const dialog = ref(null)
const stage = ref(null)
const pdfContainer = ref(null)
const wordFrame = ref(null)
const textContainer = ref(null)
const expanded = ref(false)
const downloadUrl = ref('')
const error = ref('')
const ready = ref(false)
const kind = ref('')
const text = ref('')
const page = ref(1)
const pages = ref(1)
const fitting = ref(true)
const scale = ref(1)
let controller, pdf, task, observer
let wordPages = []
const damaged = '文件可能已损坏或格式不正确，请下载原件检查。'
const pdfUnavailable = 'PDF 预览加载失败，请刷新页面重试或下载原件查看。'

function dismiss() {
  if (expanded.value) expanded.value = false
  else emit('close')
}
function turn(number) {
  if (pdf) pdf.currentPageNumber = number
  else wordPages[number - 1]?.scrollIntoView({ block: 'start' })
}
function zoom(value) {
  fitting.value = false
  scale.value = Math.min(4, Math.max(0.2, value))
  if (pdf) pdf.currentScale = scale.value
  if (wordPages.length) wordFrame.value.contentDocument.body.style.zoom = scale.value
}
function fit() {
  if (pdf) pdf.currentScaleValue = 'page-width'
  else {
    const viewport = wordPages.length ? wordFrame.value.contentDocument.documentElement : textContainer.value
    const width = wordPages.length ? Math.max(...wordPages.map(p => p.offsetWidth)) : 794
    zoom(viewport.clientWidth / width)
  }
  fitting.value = true
}

async function renderPdf(blob, signal) {
  // The viewer reads the PDF.js API during module initialization.
  const lib = await import('pdfjs-dist/build/pdf.mjs')
  const { EventBus, PDFViewer } = await import('pdfjs-dist/web/pdf_viewer.mjs')
  await import('pdfjs-dist/web/pdf_viewer.css')
  lib.GlobalWorkerOptions.workerSrc = (await import('pdfjs-dist/build/pdf.worker.min.mjs?url')).default
  const assets = import.meta.env.BASE_URL + (import.meta.env.DEV ? 'node_modules/pdfjs-dist/' : 'pdfjs/')
  const data = await blob.arrayBuffer()
  signal.throwIfAborted()
  task = lib.getDocument({ data, cMapUrl: assets + 'cmaps/', cMapPacked: true,
    standardFontDataUrl: assets + 'standard_fonts/', wasmUrl: assets + 'wasm/', iccUrl: assets + 'iccs/' })
  const document = await task.promise
  signal.throwIfAborted()
  pages.value = document.numPages
  const eventBus = new EventBus()
  pdf = new PDFViewer({ container: pdfContainer.value, eventBus, abortSignal: signal, removePageBorders: true,
    annotationMode: lib.AnnotationMode.DISABLE, annotationEditorMode: lib.AnnotationEditorType.DISABLE,
    enableAutoLinking: false })
  eventBus.on('pagesinit', fit, { signal })
  eventBus.on('pagechanging', e => { page.value = e.pageNumber }, { signal })
  eventBus.on('scalechanging', e => { scale.value = e.scale }, { signal })
  eventBus.on('pagerendered', e => {
    if (e.error) error.value = pdfUnavailable
    else ready.value = true
  }, { signal })
  pdf.setDocument(document)
  pdf.pagesPromise.catch(() => { if (!signal.aborted) error.value = pdfUnavailable })
}

async function renderWord(blob, signal) {
  const { renderAsync } = await import('docx-preview')
  signal.throwIfAborted()
  const frame = wordFrame.value
  // Keep document styles and embedded content isolated from the admin page.
  await new Promise(resolve => {
    frame.onload = resolve
    frame.srcdoc = `<meta http-equiv="Content-Security-Policy" content="default-src 'none'; style-src 'unsafe-inline'; img-src data:; font-src data:">
      <style>body{margin:0}.docx-wrapper{background:none!important;padding:0!important;align-items:safe center!important}section.docx{margin-bottom:12px!important}</style>
      <body><div></div><main></main></body>`
  })
  signal.throwIfAborted()
  const doc = frame.contentDocument
  await renderAsync(blob, doc.querySelector('main'), doc.querySelector('div'), {
    useBase64URL: true, renderAltChunks: false, ignoreLastRenderedPageBreak: false
  })
  signal.throwIfAborted()
  doc.querySelectorAll('a[href]').forEach(link => link.removeAttribute('href'))
  wordPages = [...doc.querySelectorAll('.docx-wrapper > section.docx')]
  if (!wordPages.length) throw new Error(damaged)
  pages.value = wordPages.length
  doc.addEventListener('scroll', () => {
    const index = wordPages.findIndex(p => p.getBoundingClientRect().bottom > frame.clientHeight / 2)
    page.value = index === -1 ? pages.value : index + 1
  }, { signal })
}

function release() {
  controller?.abort()
  pdf?.setDocument(null)
  task?.destroy()
  task = pdf = null
  wordPages = []
  if (downloadUrl.value) URL.revokeObjectURL(downloadUrl.value)
  downloadUrl.value = ''
}
async function load() {
  release()
  controller = new AbortController()
  const { signal } = controller
  ready.value = false
  fitting.value = true
  kind.value = error.value = text.value = ''
  page.value = pages.value = scale.value = 1
  try {
    const blob = await resumeApi.original(props.resume.id, signal)
    signal.throwIfAborted()
    if (!blob.size) throw new Error('简历原件为空，请联系用户重新上传。')
    downloadUrl.value = URL.createObjectURL(blob)
    if (blob.type === 'application/pdf') kind.value = 'pdf'
    else if (blob.type.includes('wordprocessingml')) kind.value = 'docx'
    else if (blob.type.startsWith('text/plain')) kind.value = 'text'
    else throw new Error(damaged)
    await nextTick()
    if (kind.value === 'pdf') return await renderPdf(blob, signal)
    if (kind.value === 'docx') await renderWord(blob, signal)
    else {
      const bytes = await blob.arrayBuffer()
      signal.throwIfAborted()
      try { text.value = new TextDecoder('utf-8', { fatal: true }).decode(bytes) }
      catch { text.value = new TextDecoder('gb18030').decode(bytes) }
    }
    fit()
    ready.value = true
  } catch (err) {
    if (signal.aborted) return
    if (err.name === 'PasswordException') error.value = 'PDF 已加密，请下载原件后输入密码查看。'
    else if (kind.value === 'pdf' && err.name !== 'InvalidPDFException') error.value = pdfUnavailable
    else if (downloadUrl.value) error.value = damaged
    else if (/network error|timeout/i.test(err.message)) error.value = '读取原件失败，请检查网络后重试。'
    else error.value = err.message || '读取原件失败，请检查网络后重试。'
  }
}
onMounted(() => {
  dialog.value.showModal()
  observer = new ResizeObserver(() => { if (ready.value && fitting.value) fit() })
  observer.observe(stage.value)
  load()
})
onBeforeUnmount(() => {
  observer.disconnect()
  release()
  dialog.value.close()
})
</script>

<style scoped>
:global(html:has(dialog.preview[open])) { overflow:hidden; }
.preview { margin:auto; width:min(94vw,1500px); height:92dvh; max-width:100%; max-height:100%; padding:0; border:0; border-radius:12px; color:var(--admin-text-primary); background:var(--admin-bg-card); font-size:13px; overflow:hidden; overscroll-behavior:contain; }
.preview[open] { display:flex; flex-direction:column; }
.preview::backdrop { background:rgb(9 15 28 / 58%); }
.preview.expanded { width:100%; height:100dvh; border-radius:0; }
header, .controls, button, .download { display:flex; align-items:center; gap:7px; }
header { padding:14px 20px; border-bottom:1px solid var(--admin-border); }
header > svg { color:var(--admin-primary); }
h2 { flex:1; min-width:0; overflow:hidden; text-overflow:ellipsis; white-space:nowrap; font-size:15px; }
button, .download { cursor:pointer; justify-content:center; padding:0 10px; height:32px; border:0; border-radius:var(--admin-radius-md); background:transparent; color:inherit; font:inherit; text-decoration:none; white-space:nowrap; }
button:disabled { opacity:.4; cursor:default; }
button:enabled:hover, .download:hover { background:var(--admin-bg-muted); }
.download, button[aria-pressed=true], .message button, button.details { color:var(--admin-primary); background:var(--admin-primary-soft); }
.layout { display:grid; grid-template-columns:minmax(0,1fr) 268px; flex:1; min-height:0; }
.reader { min-height:0; display:flex; flex-direction:column; }
.controls { justify-content:center; padding:8px; font-variant-numeric:tabular-nums; gap:5px; }
.controls i { height:17px; width:1px; margin:0 10px; background:var(--admin-border); }
.controls span { min-width:44px; text-align:center; }
.stage { flex:1; position:relative; background:var(--admin-bg-muted); border-top:1px solid var(--admin-border); }
.viewport, iframe, .message { position:absolute; inset:14px; border:0; overflow:auto; overscroll-behavior:contain; }
iframe { width:calc(100% - 28px); height:calc(100% - 28px); }
pre { width:794px; min-height:100%; margin:auto; background:white; color:#171717; font:16px/1.8 monospace; padding:48px; white-space:pre-wrap; overflow-wrap:anywhere; }
.message { display:flex; flex-direction:column; justify-content:center; align-items:center; text-align:center; gap:12px; background:var(--admin-bg-muted); color:var(--admin-text-secondary); }
.message svg, .failed { color:var(--admin-danger); }
.message strong { color:var(--admin-text-primary); font-size:16px; }
aside { border-left:1px solid var(--admin-border); padding:24px; overflow:auto; overscroll-behavior:contain; overflow-wrap:anywhere; }
h3 { font-size:15px; }
.owner { display:grid; gap:6px; margin:20px 0; padding:16px; background:var(--admin-bg-muted); border-radius:var(--admin-radius-lg); }
small, dt, aside p { font-size:12px; color:var(--admin-text-secondary); }
dl { display:grid; gap:18px; }
dd { margin-top:5px; font-weight:500; }
.completed { color:var(--admin-primary); }
.details { width:100%; height:38px; margin-top:24px; }
aside p { margin-top:16px; line-height:1.6; }
@media (max-width:760px) {
  .preview { width:100%; height:100dvh; border-radius:0; }
  .layout { grid-template-columns:100%; grid-template-rows:minmax(0, 1fr) auto; }
  header { padding:9px; gap:3px; }
  .controls { gap:1px; }
  .controls i, h3, header > svg { display:none; }
  button, .download { padding:0 7px; }
  aside { border-left:0; border-top:1px solid var(--admin-border); padding:12px; max-height:28dvh; }
  .owner { display:flex; flex-wrap:wrap; padding:0; margin:0 0 12px; background:none; }
  dl { grid-template-columns:repeat(2,1fr); gap:10px; }
  .details { margin-top:12px; }
}
</style>
