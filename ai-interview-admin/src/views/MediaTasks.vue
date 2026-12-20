<template>
  <section class="tasks-page">
    <header class="page-heading"><div><p class="eyebrow">异步作业与处理队列</p><h1>媒体任务</h1><p class="subtitle">监控转换、压缩和修复任务进度；失败作业可安全重试，执行中的异常作业可手动终止。每 15 秒同步。</p></div><div class="heading-right"><span class="sync-label"><i :class="{ pulsing: refreshing }"></i>{{ refreshing ? '同步中' : `最近更新 ${updatedAt || '—'}` }}</span><button class="btn-primary" type="button" :disabled="loading" @click="loadTasks"><BaseIcon name="refresh" :size="15" /> 刷新</button></div></header>

    <div class="task-strip"><div class="strip-mark"><BaseIcon name="film" :size="18" /></div><div class="strip-copy"><strong>{{ total }} 条任务</strong><span>筛选结果 · 第 {{ page }} 页显示 {{ tasks.length }} 条</span></div><div class="strip-stats"><span><i class="dot pending"></i>排队 {{ pageCount('pending') }}</span><span><i class="dot processing"></i>运行 {{ pageCount('processing') }}</span><span><i class="dot failed"></i>失败 {{ pageCount('failed') }}</span></div></div>

    <div class="filters card"><label>任务状态<select v-model="filters.status" @change="resetAndLoad"><option value="">全部状态</option><option value="pending">排队中</option><option value="processing">处理中</option><option value="completed">已完成</option><option value="failed">失败</option><option value="cancelled">已终止</option></select></label><label>处理工具<select v-model="filters.tool_code" @change="resetAndLoad"><option value="">全部工具</option><option v-for="tool in tools" :key="tool.value" :value="tool.value">{{ tool.label }}</option></select></label><label>用户 ID<input v-model="filters.user_id" type="number" min="1" inputmode="numeric" placeholder="按用户筛选" @keyup.enter="resetAndLoad" /></label><button type="button" class="btn-secondary" @click="resetAndLoad"><BaseIcon name="search" :size="14" /> 筛选</button><button type="button" class="clear-btn" @click="clearFilters">清空条件</button></div>

    <div v-if="pageError" class="error-banner" role="alert"><BaseIcon name="alert-triangle" :size="16" />{{ pageError }}<button type="button" @click="loadTasks">重试</button></div>

    <div class="tasks-card card">
      <div v-if="loading && !tasks.length" class="loading-state"><span class="spinner"></span>正在读取任务队列…</div>
      <div v-else-if="!tasks.length && !pageError" class="empty-state"><span><BaseIcon name="film" :size="22" /></span><strong>当前没有匹配的媒体任务</strong><small>任务开始运行后会自动显示在这里。</small></div>
      <div v-else class="table-scroll"><table><thead><tr><th>任务</th><th>用户 / 输入文件</th><th>进度</th><th>结果 / 异常</th><th>创建时间</th><th class="actions-col">操作</th></tr></thead><tbody>
        <tr v-for="task in tasks" :key="task.id">
          <td><div class="task-id">#{{ task.id }}</div><div class="tool-name">{{ toolLabel(task.tool_code) }}</div><span :class="['status-badge', `status-${task.status}`]"><i></i>{{ statusLabel(task.status) }}</span></td>
          <td><span class="user-tag">用户 #{{ task.user_id }}</span><small class="file-line">输入文件 {{ task.input_file_ids?.length ? task.input_file_ids.map(id => `#${id}`).join('、') : '—' }}</small><small v-if="task.output_file" class="file-line output-line">输出：{{ task.output_file.original_name }}</small></td>
          <td><div class="progress-wrap"><div class="progress-track"><span :class="{ completed: task.status === 'completed', failed: task.status === 'failed' }" :style="{ width: `${Math.min(100, Math.max(0, task.progress || 0))}%` }"></span></div><strong>{{ task.progress || 0 }}%</strong></div><small class="retry-count">已重试 {{ task.retry_count || 0 }} / 3 次</small></td>
          <td><div v-if="task.error_message" class="failure-detail"><strong>{{ task.error_code || '处理失败' }}</strong><span :title="task.error_message">{{ task.error_message }}</span></div><div v-else-if="task.output_file" class="output-detail"><strong>{{ task.output_file.original_name }}</strong><span>{{ formatBytes(task.output_file.size_bytes) }} · {{ task.output_file.source_format }}</span></div><span v-else class="muted">{{ task.status === 'processing' ? '任务正在执行' : task.status === 'pending' ? '等待工作节点领取' : '暂无附加信息' }}</span></td>
          <td><span class="date-main">{{ formatDate(task.created_at) }}</span><small v-if="task.started_at" class="file-line">开始 {{ formatDate(task.started_at) }}</small><small v-if="task.finished_at" class="file-line">结束 {{ formatDate(task.finished_at) }}</small></td>
          <td class="actions-col"><button v-if="task.status === 'failed' && task.retry_count < 3" class="row-action retry-action" type="button" :disabled="actingId === task.id" @click="retryTask(task)"><BaseIcon name="repeat" :size="13" />重试</button><button v-if="['pending','processing'].includes(task.status)" class="row-action stop-action" type="button" :disabled="actingId === task.id" @click="terminateTask(task)"><BaseIcon name="x-circle" :size="13" />终止</button><span v-if="task.status === 'failed' && task.retry_count >= 3" class="retry-exhausted">重试次数已用尽</span><span v-if="!['failed','pending','processing'].includes(task.status)" class="muted">无可用操作</span></td>
        </tr>
      </tbody></table></div>
      <footer v-if="total > pageSize" class="pagination"><span>第 {{ page }} 页，共 {{ Math.ceil(total / pageSize) }} 页</span><div><button type="button" :disabled="page <= 1 || loading" @click="page--; loadTasks()">上一页</button><button type="button" :disabled="page >= Math.ceil(total / pageSize) || loading" @click="page++; loadTasks()">下一页</button></div></footer>
    </div>
    <div v-if="notice" :class="['toast', noticeError ? 'toast-error' : 'toast-ok']" role="status"><BaseIcon :name="noticeError ? 'alert-triangle' : 'check-circle'" :size="15" />{{ notice }}</div>
  </section>
</template>

<script setup>
import { computed, onBeforeUnmount, onMounted, reactive, ref } from 'vue'
import BaseIcon from '../components/BaseIcon.vue'
import { mediaTaskApi } from '../api'

const pageSize = 20
const page = ref(1)
const total = ref(0)
const tasks = ref([])
const loading = ref(false)
const refreshing = ref(false)
const pageError = ref('')
const updatedAt = ref('')
const actingId = ref(null)
const notice = ref('')
const noticeError = ref(false)
const filters = reactive({ status: '', tool_code: '', user_id: '' })
let pollTimer
let toastTimer
const tools = [
  { value: 'convert', label: '格式转换' }, { value: 'compress', label: '媒体压缩' }, { value: 'trim', label: '裁剪截取' },
  { value: 'extract_audio', label: '提取音频' }, { value: 'audio_convert', label: '音频转换' }, { value: 'gif', label: '生成 GIF' }, { value: 'merge', label: '媒体合并' },
  { value: 'watermark', label: '添加水印' }, { value: 'redact', label: '隐私遮挡' },
]
const params = computed(() => ({ page: page.value, size: pageSize, status: filters.status || undefined, tool_code: filters.tool_code || undefined, user_id: filters.user_id ? Number(filters.user_id) : undefined }))
function pageCount(status) { return tasks.value.filter(task => task.status === status).length }
function statusLabel(status) { return ({ pending: '排队中', processing: '处理中', completed: '已完成', failed: '失败', cancelled: '已终止' })[status] || status || '未知' }
function toolLabel(code) { return tools.find(tool => tool.value === code)?.label || code || '未知任务' }
function formatDate(value) { if (!value) return '—'; const date = new Date(value); return Number.isNaN(date.getTime()) ? '—' : date.toLocaleString('zh-CN', { month: '2-digit', day: '2-digit', hour: '2-digit', minute: '2-digit', second: '2-digit' }) }
function formatBytes(value) { const bytes = Number(value || 0); if (bytes < 1024) return `${bytes} B`; if (bytes < 1024 ** 2) return `${(bytes / 1024).toFixed(1)} KB`; return `${(bytes / 1024 ** 2).toFixed(1)} MB` }
function toast(message, error = false) { notice.value = message; noticeError.value = error; clearTimeout(toastTimer); toastTimer = setTimeout(() => { notice.value = '' }, 4500) }
async function loadTasks(background = false) {
  if (loading.value) return
  loading.value = true; refreshing.value = background; pageError.value = ''
  try { const data = await mediaTaskApi.list(params.value); tasks.value = data.items || []; total.value = data.total || 0; updatedAt.value = new Date().toLocaleTimeString('zh-CN', { hour: '2-digit', minute: '2-digit', second: '2-digit' }) }
  catch (error) { pageError.value = error?.message || '媒体任务读取失败。' }
  finally { loading.value = false; refreshing.value = false }
}
function resetAndLoad() { page.value = 1; loadTasks() }
function clearFilters() { filters.status = ''; filters.tool_code = ''; filters.user_id = ''; resetAndLoad() }
async function retryTask(task) {
  if (!window.confirm(`重新提交媒体任务 #${task.id}？系统会再次消耗处理资源，最多允许重试 3 次。`)) return
  actingId.value = task.id
  try { await mediaTaskApi.retry(task.id); toast(`任务 #${task.id} 已重新排队。`); await loadTasks() }
  catch (error) { toast(error?.message || '任务重试失败。', true) }
  finally { actingId.value = null }
}
async function terminateTask(task) {
  if (!window.confirm(`确定终止任务 #${task.id}？该操作会停止当前媒体处理，无法恢复原进度。`)) return
  actingId.value = task.id
  try { await mediaTaskApi.terminate(task.id); toast(`任务 #${task.id} 已终止。`); await loadTasks() }
  catch (error) { toast(error?.message || '任务终止失败。', true) }
  finally { actingId.value = null }
}
function handleVisibility() { if (!document.hidden) loadTasks(true) }
onMounted(() => { loadTasks(); pollTimer = setInterval(() => { if (!document.hidden) loadTasks(true) }, 15000); document.addEventListener('visibilitychange', handleVisibility) })
onBeforeUnmount(() => { clearInterval(pollTimer); clearTimeout(toastTimer); document.removeEventListener('visibilitychange', handleVisibility) })
</script>

<style scoped>
.tasks-page { max-width:1460px; margin:0 auto; color:var(--admin-text-primary); }
.page-heading { display:flex; align-items:flex-end; justify-content:space-between; gap:20px; margin-bottom:22px; }
.eyebrow { margin-bottom:7px; color:var(--admin-primary); font-size:10px; font-weight:700; letter-spacing:.12em; text-transform:uppercase; }
h1 { font-size:25px; letter-spacing:-.04em; }.subtitle { max-width:760px; margin-top:8px; color:var(--admin-text-secondary); font-size:13px; line-height:1.7; }
.heading-right { display:flex; align-items:center; gap:14px; }.heading-right button { display:flex; align-items:center; gap:7px; }.sync-label { display:flex; align-items:center; gap:7px; color:var(--admin-text-muted); font-size:11px; white-space:nowrap; }.sync-label i { width:7px; height:7px; border-radius:50%; background:#16a34a; }.sync-label i.pulsing { animation:pulse 1s infinite; }
.task-strip { display:flex; align-items:center; gap:13px; padding:15px 18px; margin-bottom:15px; background:linear-gradient(110deg,var(--admin-bg-card),var(--admin-bg-page)); border:1px solid var(--admin-border); border-radius:var(--admin-radius-lg); }
.strip-mark { display:grid; place-items:center; flex:none; width:38px; height:38px; color:var(--admin-primary); background:var(--admin-primary-soft); border-radius:10px; }.strip-copy { display:flex; flex-direction:column; gap:4px; }.strip-copy strong { font-size:14px; }.strip-copy span { color:var(--admin-text-muted); font-size:10px; }.strip-stats { display:flex; gap:16px; margin-left:auto; color:var(--admin-text-secondary); font-size:11px; }.strip-stats span { display:flex; align-items:center; gap:6px; }.dot { width:7px; height:7px; border-radius:50%; }.dot.pending { background:#eab308; }.dot.processing { background:var(--admin-primary); }.dot.failed { background:var(--admin-danger); }
.filters { display:flex; align-items:flex-end; gap:12px; padding:13px; margin-bottom:13px; }.filters label { display:flex; flex-direction:column; gap:6px; color:var(--admin-text-muted); font-size:10px; }.filters select,.filters input { min-width:150px; padding:8px 10px; font-size:12px; }.filters label:nth-child(3) input { width:130px; min-width:130px; }.filters button { display:flex; align-items:center; gap:6px; padding:8px 12px; font-size:11px; }.clear-btn { border:0; background:transparent; color:var(--admin-text-muted); }
.tasks-card { padding:0; overflow:hidden; }.table-scroll { overflow:auto; }table { min-width:1090px; }th { height:44px; font-size:10px; letter-spacing:.06em; text-transform:uppercase; }td { height:86px; vertical-align:middle; }.task-id { font-size:12px; font-weight:700; font-variant-numeric:tabular-nums; }.tool-name { margin:4px 0 6px; color:var(--admin-text-secondary); font-size:11px; }.status-badge { display:inline-flex; align-items:center; gap:5px; padding:3px 7px; border-radius:10px; font-size:9px; }.status-badge i { width:5px; height:5px; border-radius:50%; background:currentColor; }.status-pending { color:#a16207; background:rgba(234,179,8,.1); }.status-processing { color:var(--admin-primary); background:var(--admin-primary-soft); }.status-processing i { animation:pulse 1s infinite; }.status-completed { color:#15803d; background:rgba(34,197,94,.1); }.status-failed { color:var(--admin-danger); background:rgba(220,38,38,.08); }.status-cancelled { color:var(--admin-text-muted); background:var(--admin-bg-muted); }
.user-tag { color:var(--admin-text-secondary); font-size:11px; }.file-line { display:block; max-width:210px; margin-top:5px; overflow:hidden; color:var(--admin-text-muted); text-overflow:ellipsis; white-space:nowrap; font-size:9px; }.output-line { color:#15803d; }.progress-wrap { display:flex; align-items:center; gap:8px; min-width:110px; }.progress-wrap strong { width:30px; font-size:10px; font-variant-numeric:tabular-nums; }.progress-track { flex:1; height:5px; overflow:hidden; border-radius:5px; background:var(--admin-bg-muted); }.progress-track span { display:block; height:100%; background:var(--admin-primary); border-radius:5px; transition:width .2s; }.progress-track span.completed { background:#16a34a; }.progress-track span.failed { background:var(--admin-danger); }.retry-count { display:block; margin-top:6px; color:var(--admin-text-muted); font-size:9px; }.failure-detail,.output-detail { display:flex; flex-direction:column; gap:4px; max-width:200px; }.failure-detail strong { color:var(--admin-danger); font-size:10px; }.failure-detail span,.output-detail span { overflow:hidden; color:var(--admin-text-secondary); text-overflow:ellipsis; white-space:nowrap; font-size:10px; }.output-detail strong { overflow:hidden; text-overflow:ellipsis; white-space:nowrap; font-size:10px; }.muted { color:var(--admin-text-muted); font-size:10px; }.date-main { white-space:nowrap; font-size:10px; color:var(--admin-text-secondary); }.actions-col { text-align:right; white-space:nowrap; }.row-action { display:inline-flex; align-items:center; gap:5px; padding:6px 8px; margin-left:5px; border-width:1px; font-size:10px; }.retry-action { color:var(--admin-primary); background:var(--admin-primary-soft); }.stop-action { color:var(--admin-danger); background:rgba(220,38,38,.07); border-color:rgba(220,38,38,.2); }.row-action:disabled { opacity:.45; cursor:wait; }.retry-exhausted { color:var(--admin-text-muted); font-size:9px; }
.loading-state,.empty-state { min-height:210px; display:flex; flex-direction:column; align-items:center; justify-content:center; gap:11px; color:var(--admin-text-muted); font-size:12px; }.empty-state>span { display:grid; place-items:center; width:48px; height:48px; color:var(--admin-primary); background:var(--admin-primary-soft); border-radius:50%; }.empty-state strong { color:var(--admin-text-primary); font-size:14px; }.empty-state small { font-size:11px; }.spinner { width:19px; height:19px; border:2px solid var(--admin-border); border-top-color:var(--admin-primary); border-radius:50%; animation:spin .7s linear infinite; }
.error-banner { display:flex; align-items:center; gap:9px; padding:10px 12px; margin-bottom:12px; color:var(--admin-danger); background:rgba(220,38,38,.06); border:1px solid rgba(220,38,38,.2); border-radius:var(--admin-radius-md); font-size:11px; }.error-banner button { margin-left:auto; padding:5px 9px; font-size:10px; }
.pagination { display:flex; align-items:center; justify-content:space-between; padding:12px 15px; border-top:1px solid var(--admin-border); color:var(--admin-text-muted); font-size:11px; }.pagination div { display:flex; gap:7px; }.pagination button { padding:6px 10px; background:var(--admin-bg-card); border:1px solid var(--admin-border); color:var(--admin-text-secondary); font-size:10px; }.pagination button:disabled { opacity:.45; cursor:not-allowed; }.toast { position:fixed; right:24px; bottom:24px; z-index:1200; display:flex; align-items:center; gap:8px; padding:12px 16px; border:1px solid var(--admin-border); border-radius:var(--admin-radius-md); background:var(--admin-bg-card); box-shadow:var(--admin-shadow-md); font-size:12px; animation:toast-in .18s ease-out; }.toast-ok { color:#15803d; }.toast-error { color:var(--admin-danger); }
@keyframes spin { to { transform:rotate(360deg); } }@keyframes pulse { 50% { opacity:.4; } }@keyframes toast-in { from { opacity:0; transform:translateY(7px); } to { opacity:1; transform:translateY(0); } }
@media(max-width:880px) { .page-heading { flex-direction:column; align-items:flex-start; }.heading-right { width:100%; justify-content:space-between; }.filters { flex-wrap:wrap; }.strip-stats { gap:9px; } }
@media(max-width:560px) { .task-strip { align-items:flex-start; flex-wrap:wrap; }.strip-stats { width:100%; margin-left:51px; }.filters label { flex:1; }.filters select,.filters input,.filters label:nth-child(3) input { min-width:0; width:100%; }.filters button { flex:1; justify-content:center; } }
</style>
