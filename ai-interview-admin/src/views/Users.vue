<template>
  <section class="users-page">
    <header class="page-heading"><div><p class="eyebrow">账号与访问管理</p><h1>用户管理</h1><p class="subtitle">维护平台账号状态，并按活跃周期清理过期游客账号。</p></div><div class="heading-actions"><button class="btn-danger" type="button" @click="showCleanup = !showCleanup"><BaseIcon name="trash" :size="14" /> 清理游客账号</button><button class="btn-primary" type="button" :disabled="loading" @click="loadUsers"><BaseIcon name="refresh" :size="14" /> 刷新</button></div></header>

    <div v-if="stats" class="stats-grid"><article><small>平台注册用户</small><strong>{{ stats.user_count ?? '—' }}</strong></article><article><small>简历记录</small><strong>{{ stats.resume_count ?? '—' }}</strong></article><article><small>面试记录</small><strong>{{ stats.interview_count ?? '—' }}</strong></article><article><small>已完成面试</small><strong>{{ stats.completed_interview_count ?? '—' }}</strong></article></div>

    <section v-if="showCleanup" class="cleanup-panel" aria-labelledby="cleanup-title"><div class="cleanup-icon"><BaseIcon name="alert-triangle" :size="18" /></div><div class="cleanup-copy"><strong id="cleanup-title">清理长期未活跃游客账号</strong><p>这会永久删除达到所选未活跃天数的游客账号及其关联数据，且无法撤销。正式清理前请确认数据保留策略。</p><div class="cleanup-controls"><label>未活跃时间<select v-model.number="cleanupDays"><option :value="30">30 天</option><option :value="60">60 天</option><option :value="90">90 天</option><option :value="180">180 天</option><option :value="365">365 天</option></select></label><span>清理后会在下方显示实际删除数量。</span></div></div><div class="cleanup-actions"><button class="btn-quiet" type="button" :disabled="cleaning" @click="showCleanup = false">取消</button><button class="btn-danger" type="button" :disabled="cleaning" @click="cleanupGuests">{{ cleaning ? '正在清理…' : `确认清理 ${cleanupDays} 天未活跃游客` }}</button></div></section>

    <div v-if="notice" :class="['notice', noticeError ? 'notice-error' : 'notice-success']" role="status"><BaseIcon :name="noticeError ? 'alert-triangle' : 'check-circle'" :size="15" />{{ notice }}</div>
    <div v-if="pageError" class="notice notice-error" role="alert"><BaseIcon name="alert-triangle" :size="15" />{{ pageError }}<button type="button" class="btn-sm" @click="loadUsers">重试</button></div>

    <div class="filter-card card"><label class="search-box"><BaseIcon name="search" :size="15" /><input v-model="keyword" placeholder="搜索邮箱或姓名…" @input="debouncedSearch" /></label><span>当前列表 {{ total }} 个账号</span></div>
    <div class="table-card card"><div v-if="loading && !users.length" class="state">正在加载用户列表…</div><div v-else-if="!users.length && !pageError" class="state"><strong>没有找到用户</strong><span>尝试更换邮箱或姓名关键词。</span></div><div v-else class="table-wrap"><table><thead><tr><th>用户</th><th>账号状态</th><th>注册时间</th><th class="actions-col">管理</th></tr></thead><tbody><tr v-for="user in users" :key="user.id"><td><div class="identity"><span class="avatar">{{ (displayName(user) || user.email || 'U').slice(0,1).toUpperCase() }}</span><span><strong>{{ displayName(user) }}</strong><small>{{ user.email }}</small></span></div></td><td><span :class="['badge', user.is_active ? 'badge-green' : 'badge-red']"><i></i>{{ user.is_active ? '正常' : '已禁用' }}</span><span v-if="user.is_verified" class="verified">已验证</span></td><td>{{ formatDate(user.created_at) }}</td><td class="actions-col"><button :class="user.is_active ? 'btn-danger btn-sm' : 'btn-primary btn-sm'" :disabled="actingId === user.id" @click="toggleActive(user)">{{ actingId === user.id ? '处理中…' : user.is_active ? '禁用账号' : '启用账号' }}</button></td></tr></tbody></table></div><footer v-if="total > perPage" class="pagination"><span>第 {{ page }} / {{ Math.ceil(total / perPage) }} 页</span><div><button type="button" :disabled="page <= 1 || loading" @click="page--; loadUsers()">上一页</button><button type="button" :disabled="page >= Math.ceil(total / perPage) || loading" @click="page++; loadUsers()">下一页</button></div></footer></div>
  </section>
</template>

<script setup>
import { onBeforeUnmount, onMounted, ref } from 'vue'
import BaseIcon from '../components/BaseIcon.vue'
import { userApi } from '../api'

const users = ref([])
const total = ref(0)
const page = ref(1)
const perPage = 20
const keyword = ref('')
const stats = ref(null)
const loading = ref(false)
const cleaning = ref(false)
const actingId = ref(null)
const pageError = ref('')
const notice = ref('')
const noticeError = ref(false)
const showCleanup = ref(false)
const cleanupDays = ref(30)
let searchTimer
function formatDate(value) { if (!value) return '—'; const date = new Date(value); return Number.isNaN(date.getTime()) ? '—' : date.toLocaleString('zh-CN') }
// 中文按「姓 名」展示（陈 林），英文名保持「名 姓」（Admin Local）
function displayName(user) {
  const first = (user.first_name || '').trim(), last = (user.last_name || '').trim()
  if (!first && !last) return '未填写姓名'
  const cjk = /[\u4e00-\u9fa5]/.test(first + last)
  return (cjk ? [last, first] : [first, last]).filter(Boolean).join(' ')
}
async function loadUsers() {
  loading.value = true; pageError.value = ''
  try {
    const results = await Promise.allSettled([
      userApi.list({ page: page.value, per_page: perPage, keyword: keyword.value.trim() || undefined }),
      userApi.stats(),
    ])
    if (results[0].status === 'rejected') throw results[0].reason
    users.value = results[0].value.items || []
    total.value = results[0].value.total || 0
    if (results[1].status === 'fulfilled') stats.value = results[1].value
  } catch (error) { pageError.value = error?.message || '用户列表加载失败。' }
  finally { loading.value = false }
}
function debouncedSearch() { clearTimeout(searchTimer); searchTimer = setTimeout(() => { page.value = 1; loadUsers() }, 300) }
async function toggleActive(user) {
  actingId.value = user.id
  try { const result = await userApi.toggleActive(user.id); user.is_active = result.is_active; notice.value = `账号已${result.is_active ? '启用' : '禁用'}。`; noticeError.value = false }
  catch (error) { notice.value = error?.message || '账号状态更新失败。'; noticeError.value = true }
  finally { actingId.value = null }
}
async function cleanupGuests() {
  if (!window.confirm(`将永久删除连续 ${cleanupDays.value} 天未活跃的游客账号及其关联记录。请确认已理解此操作不可撤销。`)) return
  cleaning.value = true; notice.value = ''
  try {
    const result = await userApi.cleanupGuests(cleanupDays.value)
    notice.value = result?.deleted ? `清理完成：已删除 ${result.deleted} 个长期未活跃游客账号。` : (result?.message || '清理完成，没有符合条件的游客账号。')
    noticeError.value = false; showCleanup.value = false; await loadUsers()
  } catch (error) { notice.value = error?.message || '游客账号清理失败。'; noticeError.value = true }
  finally { cleaning.value = false }
}
onMounted(loadUsers)
onBeforeUnmount(() => clearTimeout(searchTimer))
</script>

<style scoped>
.users-page { max-width:1400px; margin:0 auto; color:var(--admin-text-primary); }.page-heading { display:flex; align-items:flex-end; justify-content:space-between; gap:18px; margin-bottom:20px; }.eyebrow { margin-bottom:7px; color:var(--admin-primary); font-size:10px; font-weight:700; letter-spacing:.12em; text-transform:uppercase; }h1 { font-size:24px; letter-spacing:-.035em; }.subtitle { margin-top:7px; color:var(--admin-text-secondary); font-size:12px; }.heading-actions { display:flex; gap:8px; }.heading-actions button { display:flex; align-items:center; gap:6px; font-size:11px; }
.stats-grid { display:grid; grid-template-columns:repeat(4,1fr); gap:11px; margin-bottom:14px; }.stats-grid article { display:flex; flex-direction:column; gap:6px; min-height:88px; padding:15px; background:var(--admin-bg-card); border:1px solid var(--admin-border); border-radius:var(--admin-radius-lg); }.stats-grid small { color:var(--admin-text-muted); font-size:10px; }.stats-grid strong { color:var(--admin-text-primary); font-size:22px; font-variant-numeric:tabular-nums; }
.cleanup-panel { display:grid; grid-template-columns:36px 1fr auto; align-items:start; gap:12px; padding:15px; margin-bottom:14px; border:1px solid rgba(220,38,38,.25); border-radius:var(--admin-radius-lg); background:rgba(220,38,38,.045); }.cleanup-icon { display:grid; place-items:center; width:34px; height:34px; color:var(--admin-danger); background:rgba(220,38,38,.1); border-radius:9px; }.cleanup-copy>strong { font-size:12px; }.cleanup-copy>p { margin-top:5px; color:var(--admin-text-secondary); font-size:11px; line-height:1.6; }.cleanup-controls { display:flex; align-items:center; gap:12px; margin-top:10px; }.cleanup-controls label { display:flex; align-items:center; gap:7px; color:var(--admin-text-secondary); font-size:10px; }.cleanup-controls select { padding:6px 8px; font-size:11px; }.cleanup-controls>span { color:var(--admin-text-muted); font-size:10px; }.cleanup-actions { display:flex; align-items:center; gap:7px; }.cleanup-actions button { padding:7px 10px; font-size:10px; white-space:nowrap; }.btn-quiet { background:transparent; border:1px solid var(--admin-border); color:var(--admin-text-secondary); }
.notice { display:flex; align-items:center; gap:8px; padding:10px 12px; margin-bottom:11px; border-radius:var(--admin-radius-md); font-size:11px; }.notice-success { color:#15803d; background:rgba(34,197,94,.08); border:1px solid rgba(34,197,94,.2); }.notice-error { color:var(--admin-danger); background:rgba(220,38,38,.06); border:1px solid rgba(220,38,38,.2); }.notice button { margin-left:auto; }
.filter-card { display:flex; align-items:center; gap:12px; padding:11px; margin-bottom:11px; }.filter-card>span { margin-left:auto; color:var(--admin-text-muted); font-size:10px; white-space:nowrap; }.search-box { display:flex; align-items:center; gap:8px; width:min(400px,100%); padding:0 9px; color:var(--admin-text-muted); border:1px solid var(--admin-border); border-radius:var(--admin-radius-md); }.search-box input { width:100%; padding:8px 0; border:0; outline:0; box-shadow:none; background:transparent; font-size:12px; }
.table-card { padding:0; overflow:hidden; }.table-wrap { overflow:auto; }table { min-width:720px; }th { height:42px; font-size:10px; text-transform:uppercase; letter-spacing:.05em; }td { height:62px; font-size:11px; color:var(--admin-text-secondary); }.identity { display:flex; align-items:center; gap:10px; }.avatar { display:grid; place-items:center; width:32px; height:32px; flex:none; border-radius:50%; color:var(--admin-primary); background:var(--admin-primary-soft); font-size:12px; font-weight:700; }.identity strong,.identity small { display:block; }.identity strong { color:var(--admin-text-primary); font-size:11px; }.identity small { margin-top:4px; color:var(--admin-text-muted); font-size:10px; }.badge { display:inline-flex; align-items:center; gap:5px; }.badge i { width:6px; height:6px; border-radius:50%; background:currentColor; }.verified { margin-left:7px; color:var(--admin-primary); font-size:9px; }.actions-col { text-align:right; white-space:nowrap; }.pagination { display:flex; justify-content:space-between; align-items:center; padding:12px 15px; border-top:1px solid var(--admin-border); color:var(--admin-text-muted); font-size:10px; }.pagination div { display:flex; gap:7px; }.pagination button { padding:6px 9px; background:var(--admin-bg-card); border:1px solid var(--admin-border); color:var(--admin-text-secondary); font-size:10px; }.pagination button:disabled { opacity:.45; cursor:not-allowed; }.state { min-height:190px; display:flex; flex-direction:column; justify-content:center; align-items:center; gap:9px; color:var(--admin-text-muted); font-size:11px; }.state strong { color:var(--admin-text-primary); font-size:13px; }
@media(max-width:800px) { .stats-grid { grid-template-columns:repeat(2,1fr); }.cleanup-panel { grid-template-columns:34px 1fr; }.cleanup-actions { grid-column:2; }.page-heading { align-items:flex-start; flex-direction:column; } }
@media(max-width:520px) { .heading-actions { width:100%; }.heading-actions button { flex:1; justify-content:center; }.cleanup-controls { align-items:flex-start; flex-direction:column; }.cleanup-actions { flex-wrap:wrap; }.filter-card { align-items:flex-start; flex-direction:column; }.filter-card>span { margin-left:0; } }
</style>
