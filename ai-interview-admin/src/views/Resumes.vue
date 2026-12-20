<template>
  <section class="resumes-page">
    <header class="page-heading">
      <div>
        <p class="eyebrow">人才资料中心</p>
        <h1>简历管理</h1>
        <p class="page-subtitle">集中查看用户上传、AI 解析和练习转化情况。页面每 20 秒自动同步一次。</p>
      </div>
      <div class="heading-actions">
        <span class="sync-indicator"><i :class="{ syncing: refreshing }"></i>{{ refreshing ? '正在同步' : `更新于 ${lastUpdated || '—'}` }}</span>
        <button class="btn-primary" type="button" :disabled="loading" @click="loadResumes()"><BaseIcon name="refresh" :size="15" /> 刷新列表</button>
      </div>
    </header>

    <div class="summary-grid">
      <article class="summary-card summary-total"><span class="summary-mark"><BaseIcon name="file-text" :size="17" /></span><span class="summary-label">简历总量</span><strong>{{ summary.total }}</strong><small>全部上传记录</small></article>
      <article class="summary-card"><span class="summary-mark"><BaseIcon name="loader" :size="17" /></span><span class="summary-label">解析中</span><strong>{{ summary.parsing + summary.pending }}</strong><small>等待队列 {{ summary.pending }} 条</small></article>
      <article class="summary-card"><span class="summary-mark"><BaseIcon name="check-circle" :size="17" /></span><span class="summary-label">解析完成</span><strong>{{ summary.completed }}</strong><small>可用于面试练习</small></article>
      <article class="summary-card summary-failed"><span class="summary-mark"><BaseIcon name="alert-triangle" :size="17" /></span><span class="summary-label">解析异常</span><strong>{{ summary.failed }}</strong><small>可联系用户重新上传</small></article>
    </div>

    <div v-if="pageError" class="notice notice-error" role="alert"><BaseIcon name="alert-triangle" :size="17" /> <span>{{ pageError }}</span><button type="button" class="btn-sm" @click="loadResumes()">重试</button></div>

    <div class="toolbar card">
      <label class="search-box"><BaseIcon name="search" :size="16" /><input v-model="keyword" type="search" placeholder="搜索文件名、职位、用户邮箱" @input="scheduleSearch" /></label>
      <select v-model="statusFilter" aria-label="按解析状态筛选" @change="changeFilter"><option value="">全部状态</option><option value="pending">等待解析</option><option value="parsing">解析中</option><option value="completed">已完成</option><option value="failed">解析失败</option></select>
      <span class="result-count">共 {{ total }} 份</span>
    </div>

    <div class="table-card card">
      <div v-if="loading && !items.length" class="state-box"><span class="spinner"></span><span>正在加载简历资料…</span></div>
      <div v-else-if="!items.length && !pageError" class="state-box empty-state"><span class="empty-icon"><BaseIcon name="file-text" :size="23" /></span><strong>{{ keyword || statusFilter ? '没有匹配的简历' : '还没有简历记录' }}</strong><span>用户上传简历后，解析状态和记录会自动显示在这里。</span></div>
      <div v-else class="table-wrap">
        <table>
          <thead><tr><th>简历 / 目标职位</th><th>用户</th><th>解析状态</th><th>关联面试</th><th>上传时间</th><th class="action-col">操作</th></tr></thead>
          <tbody>
            <tr v-for="resume in items" :key="resume.id">
              <td><div class="file-cell"><span class="file-icon"><BaseIcon name="file-text" :size="16" /></span><span><button type="button" class="file-name" :title="resume.file_name" @click="preview = resume">{{ resume.file_name || `简历 #${resume.id}` }}</button><small>{{ resume.target_position || '未填写目标职位' }}</small></span></div></td>
              <td><span class="user-email">{{ resume.user_email || `用户 #${resume.user_id}` }}</span><small class="user-name">{{ resume.user_name || '—' }}</small></td>
              <td><span :class="['badge', `badge-${resume.status}`]"><i></i>{{ statusLabel(resume.status) }}</span></td>
              <td><span class="interview-count">{{ resume.interview_count }} <small>场</small></span></td>
              <td><span class="date-cell">{{ formatDate(resume.created_at) }}</span></td>
              <td class="action-col">
                <button class="text-action" type="button" @click="preview = resume"><BaseIcon name="eye" :size="15" /> 在线预览</button>
                <button class="text-action" type="button" @click="openDetail(resume)">查看资料</button>
              </td>
            </tr>
          </tbody>
        </table>
      </div>
      <footer v-if="total > perPage" class="pagination"><span>第 {{ page }} 页 / 共 {{ Math.ceil(total / perPage) }} 页</span><div><button type="button" :disabled="page <= 1 || loading" @click="page--; loadResumes()">上一页</button><button type="button" :disabled="page >= Math.ceil(total / perPage) || loading" @click="page++; loadResumes()">下一页</button></div></footer>
    </div>

    <Teleport to="body">
      <ResumePreview v-if="preview" :key="preview.id" :resume="preview" :status="statusLabel(preview.status)"
        :uploaded="formatDate(preview.created_at)" @close="preview = null" @detail="openDetail(preview)" />
      <div v-if="showDetail" class="drawer-backdrop" @click.self="closeDetail" @keydown.esc="closeDetail">
        <aside class="resume-drawer" role="dialog" aria-modal="true" aria-labelledby="drawer-title">
          <header class="drawer-header"><div><p class="eyebrow">简历详情 · #{{ selectedId }}</p><h2 id="drawer-title">{{ detail?.file_name || '简历资料' }}</h2></div><button class="icon-button" type="button" aria-label="关闭详情" @click="closeDetail"><BaseIcon name="x" :size="18" /></button></header>
          <div v-if="detailLoading" class="state-box"><span class="spinner"></span><span>正在读取解析资料…</span></div>
          <div v-else-if="detailError" class="notice notice-error">{{ detailError }}</div>
          <div v-else-if="detail" class="drawer-body">
            <div class="profile-strip"><div class="avatar-mark">{{ (detail.user_name || detail.user_email || 'U').slice(0, 1).toUpperCase() }}</div><div><strong>{{ detail.user_name || '用户' }}</strong><small>{{ detail.user_email }}</small></div><span :class="['badge', `badge-${detail.status}`]"><i></i>{{ statusLabel(detail.status) }}</span></div>
            <div class="detail-meta"><div><small>目标职位</small><strong>{{ detail.target_position || '未填写' }}</strong></div><div><small>上传时间</small><strong>{{ formatDate(detail.created_at) }}</strong></div></div>
            <section class="detail-section"><div class="section-heading"><span class="section-index">01</span><h3>AI 解析资料</h3></div><div v-if="hasObject(detail.parsed_content)" class="field-grid"><article v-for="([key, value]) in entries(detail.parsed_content)" :key="key" class="field-card"><small>{{ fieldLabel(key) }}</small><p v-if="typeof value === 'string' || typeof value === 'number'">{{ value || '—' }}</p><pre v-else>{{ pretty(value) }}</pre></article></div><p v-else class="muted-box">{{ detail.parsed_content || '该简历尚未生成结构化解析内容。' }}</p></section>
            <section class="detail-section"><div class="section-heading"><span class="section-index">02</span><h3>分析建议</h3></div><div v-if="hasObject(detail.analysis)" class="field-grid"><article v-for="([key, value]) in entries(detail.analysis)" :key="key" class="field-card"><small>{{ fieldLabel(key) }}</small><p v-if="typeof value === 'string' || typeof value === 'number'">{{ value || '—' }}</p><pre v-else>{{ pretty(value) }}</pre></article></div><p v-else class="muted-box">暂时没有单独的简历分析建议。</p></section>
          </div>
        </aside>
      </div>
    </Teleport>
  </section>
</template>

<script setup>
import { onBeforeUnmount, onMounted, ref } from 'vue'
import BaseIcon from '../components/BaseIcon.vue'
import ResumePreview from '../components/ResumePreview.vue'
import { resumeApi } from '../api'

const items = ref([])
const total = ref(0)
const page = ref(1)
const perPage = 20
const keyword = ref('')
const statusFilter = ref('')
const loading = ref(false)
const refreshing = ref(false)
const pageError = ref('')
const lastUpdated = ref('')
const summary = ref({ total: 0, pending: 0, parsing: 0, completed: 0, failed: 0 })
const preview = ref(null)
const showDetail = ref(false)
const detailLoading = ref(false)
const detailError = ref('')
const detail = ref(null)
const selectedId = ref(null)
let pollTimer
let searchTimer

function formatDate(value) {
  if (!value) return '—'
  const date = new Date(value)
  return Number.isNaN(date.getTime()) ? '—' : date.toLocaleString('zh-CN', { month: '2-digit', day: '2-digit', hour: '2-digit', minute: '2-digit' })
}
function statusLabel(status) { return ({ pending: '等待解析', parsing: '解析中', completed: '已完成', failed: '解析失败' })[status] || status || '未知' }
function fieldLabel(key) { return String(key).replaceAll('_', ' ').replace(/\b\w/g, letter => letter.toUpperCase()) }
function entries(value) { return value && typeof value === 'object' ? Object.entries(value) : [] }
function hasObject(value) { return value && typeof value === 'object' && Object.keys(value).length > 0 }
function pretty(value) { return JSON.stringify(value, null, 2) }

async function loadResumes(background = false) {
  if (loading.value || preview.value) return
  loading.value = true
  refreshing.value = background
  pageError.value = ''
  try {
    const data = await resumeApi.list({ page: page.value, per_page: perPage, keyword: keyword.value.trim() || undefined, status: statusFilter.value || undefined })
    if (background && preview.value) return
    items.value = data.items || []
    total.value = data.total || 0
    summary.value = { ...summary.value, ...(data.summary || {}) }
    lastUpdated.value = new Date().toLocaleTimeString('zh-CN', { hour: '2-digit', minute: '2-digit', second: '2-digit' })
  } catch (error) {
    pageError.value = error?.message || '简历列表加载失败，请稍后重试。'
  } finally {
    loading.value = false
    refreshing.value = false
  }
}
function scheduleSearch() {
  clearTimeout(searchTimer)
  searchTimer = setTimeout(() => { page.value = 1; loadResumes() }, 280)
}
function changeFilter() { page.value = 1; loadResumes() }
async function openDetail(row) {
  preview.value = null
  showDetail.value = true
  selectedId.value = row.id
  detail.value = null
  detailError.value = ''
  detailLoading.value = true
  try { detail.value = await resumeApi.detail(row.id) }
  catch (error) { detailError.value = error?.message || '简历详情读取失败。' }
  finally { detailLoading.value = false }
}
function closeDetail() { showDetail.value = false; detail.value = null }
function handleVisibility() { if (!document.hidden) loadResumes(true) }

onMounted(() => {
  loadResumes()
  pollTimer = setInterval(() => { if (!document.hidden) loadResumes(true) }, 20000)
  document.addEventListener('visibilitychange', handleVisibility)
})
onBeforeUnmount(() => {
  clearInterval(pollTimer)
  clearTimeout(searchTimer)
  document.removeEventListener('visibilitychange', handleVisibility)
})
</script>

<style scoped>
.resumes-page { max-width: 1440px; margin: 0 auto; color: var(--admin-text-primary); }
.page-heading { display:flex; justify-content:space-between; align-items:flex-end; gap:24px; margin-bottom:24px; }
.eyebrow { color:var(--admin-primary); font-size:11px; font-weight:700; letter-spacing:.12em; margin-bottom:7px; text-transform:uppercase; }
h1 { font-size:25px; letter-spacing:-.035em; }
.page-subtitle { margin-top:8px; color:var(--admin-text-secondary); font-size:13px; }
.heading-actions { display:flex; align-items:center; gap:16px; }
.heading-actions button { display:inline-flex; gap:8px; align-items:center; }
.sync-indicator { display:flex; align-items:center; gap:7px; white-space:nowrap; color:var(--admin-text-muted); font-size:12px; }
.sync-indicator i,.badge i { width:7px; height:7px; border-radius:50%; background:currentColor; display:inline-block; }
.sync-indicator i { background:#16a34a; box-shadow:0 0 0 3px rgba(22,163,74,.12); }
.sync-indicator i.syncing { animation:pulse 1s infinite; }
.summary-grid { display:grid; grid-template-columns:repeat(4,minmax(0,1fr)); gap:14px; margin-bottom:18px; }
.summary-card { min-height:122px; position:relative; display:grid; grid-template-columns:36px 1fr; grid-template-rows:auto auto auto; align-content:center; column-gap:12px; padding:18px 20px; background:var(--admin-bg-card); border:1px solid var(--admin-border); border-radius:var(--admin-radius-lg); }
.summary-mark { grid-row:1 / 4; width:36px; height:36px; display:grid; place-items:center; color:var(--admin-primary); background:var(--admin-primary-soft); border-radius:10px; }
.summary-label { align-self:end; color:var(--admin-text-secondary); font-size:12px; }
.summary-card strong { font-size:26px; line-height:1.25; letter-spacing:-.04em; }
.summary-card small { color:var(--admin-text-muted); font-size:11px; }
.summary-failed .summary-mark { color:#c2413a; background:rgba(220,38,38,.08); }
.summary-failed strong { color:var(--admin-danger); }
.toolbar { display:flex; align-items:center; gap:12px; padding:12px; margin-bottom:12px; }
.search-box { display:flex; align-items:center; gap:9px; flex:1; max-width:460px; color:var(--admin-text-muted); padding:0 10px; border:1px solid var(--admin-border); border-radius:var(--admin-radius-md); }
.search-box:focus-within { border-color:var(--admin-primary); }
.search-box input { width:100%; border:0; outline:0; box-shadow:none; background:transparent; }
.toolbar select { min-width:145px; }
.result-count { margin-left:auto; color:var(--admin-text-muted); font-size:12px; white-space:nowrap; }
.table-card { padding:0; overflow:hidden; }
.table-wrap { overflow:auto; }
table { min-width:850px; }
th { height:46px; font-size:11px; text-transform:uppercase; letter-spacing:.05em; }
td { height:68px; }
.file-cell { display:flex; align-items:center; gap:11px; min-width:240px; }
.file-icon { flex:none; display:grid; place-items:center; width:34px; height:38px; color:var(--admin-primary); background:var(--admin-primary-soft); border:1px solid var(--admin-border); border-radius:7px; }
.file-name,.file-cell small,.user-name { display:block; }
.text-action + .text-action { margin-left:16px; }
.file-name:hover { color:var(--admin-primary); text-decoration:underline; }
.file-name { padding:0; background:none; color:inherit; font-weight:700; border:0; text-align:left; max-width:270px; overflow:hidden; text-overflow:ellipsis; white-space:nowrap; font-size:13px; }
.file-cell small,.user-name { margin-top:4px; color:var(--admin-text-muted); font-size:11px; }
.user-email { font-size:12px; }
.interview-count { font-weight:700; font-variant-numeric:tabular-nums; }
.interview-count small { color:var(--admin-text-muted); font-weight:400; }
.date-cell { color:var(--admin-text-secondary); font-size:12px; white-space:nowrap; }
.action-col { text-align:right; white-space:nowrap; }
.text-action { border:0; padding:5px 0; background:transparent; color:var(--admin-primary); display:inline-flex; align-items:center; gap:6px; font-size:12px; font-weight:600; }
.text-action:hover { opacity:.7; }
.badge { white-space:nowrap; }
.badge-pending { color:#a16207; background:rgba(234,179,8,.1); border-color:rgba(234,179,8,.26); }
.badge-parsing { color:var(--admin-primary); background:var(--admin-primary-soft); border-color:var(--admin-border); }
.badge-parsing i { animation:pulse 1s infinite; }
.badge-completed { color:#15803d; background:rgba(34,197,94,.1); border-color:rgba(34,197,94,.24); }
.badge-failed { color:var(--admin-danger); background:rgba(220,38,38,.08); border-color:rgba(220,38,38,.22); }
.state-box { min-height:190px; display:flex; flex-direction:column; align-items:center; justify-content:center; gap:12px; color:var(--admin-text-muted); font-size:13px; }
.empty-state strong { color:var(--admin-text-primary); font-size:14px; }
.empty-icon { display:grid; place-items:center; width:48px; height:48px; color:var(--admin-primary); background:var(--admin-primary-soft); border-radius:50%; }
.spinner { width:20px; height:20px; border:2px solid var(--admin-border); border-top-color:var(--admin-primary); border-radius:50%; animation:spin .7s linear infinite; }
.notice { display:flex; align-items:center; gap:10px; padding:12px 14px; border-radius:var(--admin-radius-md); font-size:13px; margin-bottom:14px; }
.notice-error { color:var(--admin-danger); background:rgba(220,38,38,.06); border:1px solid rgba(220,38,38,.22); }
.notice button { margin-left:auto; }
.pagination { padding:13px 16px; border-top:1px solid var(--admin-border); display:flex; justify-content:space-between; align-items:center; color:var(--admin-text-muted); font-size:12px; }
.pagination div { display:flex; gap:8px; }
.pagination button { padding:6px 10px; background:var(--admin-bg-card); border:1px solid var(--admin-border); color:var(--admin-text-secondary); border-radius:var(--admin-radius-md); }
.pagination button:disabled { opacity:.45; cursor:not-allowed; }
.drawer-backdrop { position:fixed; inset:0; z-index:1000; display:flex; justify-content:flex-end; background:rgba(10,15,25,.42); backdrop-filter:blur(2px); }
.resume-drawer { display:flex; flex-direction:column; width:min(660px,100%); height:100%; overflow:auto; background:var(--admin-bg-page); box-shadow:-18px 0 48px rgba(0,0,0,.16); animation:slide-in .22s ease-out; }
.drawer-header { position:sticky; top:0; z-index:1; display:flex; justify-content:space-between; align-items:center; padding:22px 26px; background:var(--admin-bg-card); border-bottom:1px solid var(--admin-border); }
.drawer-header h2 { max-width:520px; overflow:hidden; text-overflow:ellipsis; white-space:nowrap; font-size:17px; }
.icon-button { display:grid; place-items:center; width:34px; height:34px; padding:0; background:var(--admin-bg-page); border:1px solid var(--admin-border); color:var(--admin-text-secondary); }
.drawer-body { padding:22px 26px 40px; }
.profile-strip { display:flex; align-items:center; gap:12px; padding:15px; border:1px solid var(--admin-border); border-radius:var(--admin-radius-lg); background:var(--admin-bg-card); }
.avatar-mark { display:grid; place-items:center; width:38px; height:38px; border-radius:50%; background:var(--admin-primary-soft); color:var(--admin-primary); font-weight:700; }
.profile-strip strong,.profile-strip small { display:block; }
.profile-strip strong { font-size:13px; }
.profile-strip small { margin-top:4px; color:var(--admin-text-muted); font-size:11px; }
.profile-strip .badge { margin-left:auto; }
.detail-meta { display:grid; grid-template-columns:1fr 1fr; gap:10px; margin:12px 0 26px; }
.detail-meta div { padding:13px; background:var(--admin-bg-card); border:1px solid var(--admin-border); border-radius:var(--admin-radius-md); }
.detail-meta small,.detail-meta strong { display:block; }
.detail-meta small,.field-card small { color:var(--admin-text-muted); font-size:11px; }
.detail-meta strong { margin-top:6px; font-size:12px; }
.detail-section { margin-top:22px; }
.section-heading { display:flex; align-items:center; gap:10px; margin-bottom:12px; }
.section-index { color:var(--admin-primary); font-size:11px; font-weight:700; letter-spacing:.1em; }
.section-heading h3 { font-size:14px; }
.field-grid { display:grid; grid-template-columns:1fr 1fr; gap:10px; }
.field-card { min-width:0; padding:13px; background:var(--admin-bg-card); border:1px solid var(--admin-border); border-radius:var(--admin-radius-md); }
.field-card p,.field-card pre { margin-top:8px; color:var(--admin-text-primary); font-size:12px; line-height:1.65; overflow-wrap:anywhere; white-space:pre-wrap; font-family:inherit; }
.field-card pre { max-height:240px; overflow:auto; font-family:ui-monospace,SFMono-Regular,Consolas,monospace; font-size:10px; }
.muted-box { padding:14px; color:var(--admin-text-muted); background:var(--admin-bg-card); border:1px dashed var(--admin-border); border-radius:var(--admin-radius-md); font-size:12px; }
@keyframes spin { to { transform:rotate(360deg); } }
@keyframes pulse { 50% { opacity:.35; } }
@keyframes slide-in { from { transform:translateX(18px); opacity:.5; } to { transform:translateX(0); opacity:1; } }
@media (max-width:900px) { .summary-grid { grid-template-columns:repeat(2,minmax(0,1fr)); } .page-heading { align-items:flex-start; flex-direction:column; } }
@media (max-width:600px) { .heading-actions { width:100%; justify-content:space-between; } .toolbar { flex-wrap:wrap; } .search-box { flex:1 1 100%; max-width:none; } .toolbar select { flex:1; } .summary-grid { gap:8px; } .summary-card { padding:13px; min-height:104px; } .summary-card strong { font-size:22px; } .drawer-header,.drawer-body { padding-left:16px; padding-right:16px; } .field-grid,.detail-meta { grid-template-columns:1fr; } }
</style>
