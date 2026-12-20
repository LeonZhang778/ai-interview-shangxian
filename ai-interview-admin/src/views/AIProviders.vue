<template>
  <section class="providers-page">
    <header class="page-heading">
      <div><p class="eyebrow">模型路由与成本控制</p><h1>AI 服务配置</h1><p class="subtitle">管理文本、图像与实时语音通道，分别配置模型和优先级。</p></div>
      <button v-if="isSuperAdmin" class="btn-primary create-btn" type="button" @click="openCreate"><BaseIcon name="sparkles" :size="16" /> 添加服务商</button>
    </header>

    <div class="overview-grid">
      <article class="overview-card"><span class="overview-icon"><BaseIcon name="settings" :size="17" /></span><span>已配置服务商</span><strong>{{ providers.length }}</strong><small>全部模型通道</small></article>
      <article class="overview-card"><span class="overview-icon"><BaseIcon name="message-square" :size="17" /></span><span>文本服务</span><strong>{{ providers.filter(p => p.provider_type === 'text').length }}</strong><small>{{ providers.filter(p => p.provider_type === 'text' && p.is_active).length }} 个参与故障转移</small></article>
      <article class="overview-card"><span class="overview-icon"><BaseIcon name="image" :size="17" /></span><span>图像服务</span><strong>{{ providers.filter(p => p.provider_type === 'image').length }}</strong><small>{{ providers.filter(p => p.provider_type === 'image' && p.is_active).length }} 个参与故障转移</small></article>
      <article class="overview-card"><span class="overview-icon"><BaseIcon name="volume" :size="17" /></span><span>实时语音</span><strong>{{ providers.filter(isVoice).length }}</strong><small>{{ providers.filter(p => isVoice(p) && p.is_active).length }} 个已启用 · 仅后台试音</small></article>
      <article class="overview-card"><span class="overview-icon"><BaseIcon name="check-circle" :size="17" /></span><span>连通性正常</span><strong>{{ providers.filter(p => p.last_test_status === 'success').length }}</strong><small>以最近一次连接测试结果为准</small></article>
    </div>

    <div v-if="pageMessage" :class="['notice', pageError ? 'notice-error' : 'notice-success']" role="status"><BaseIcon :name="pageError ? 'alert-triangle' : 'check-circle'" :size="16" />{{ pageMessage }}<button class="notice-close" type="button" aria-label="关闭提示" @click="pageMessage = ''"><BaseIcon name="x" :size="14" /></button></div>

    <div class="filter-bar"><div class="filters"><button v-for="option in typeOptions" :key="option.value" :class="['filter-chip', { active: filterType === option.value }]" type="button" @click="filterType = option.value; loadProviders()">{{ option.label }}<span>{{ option.count }}</span></button></div><button class="refresh-btn" type="button" :disabled="loading" @click="loadProviders"><BaseIcon name="refresh" :size="14" /> 刷新</button></div>

    <div v-if="loading && !providers.length" class="loading-panel"><span class="spinner"></span><span>正在读取服务商配置…</span></div>
    <div v-else-if="!visibleProviders.length" class="empty-panel"><span class="empty-symbol"><BaseIcon name="sparkles" :size="22" /></span><strong>{{ filterType === 'all' ? '还没有配置 AI 服务商' : '此类型尚无服务商' }}</strong><span>{{ filterType === VOICE ? '添加豆包 Seeduplex 配置后，即可在后台用麦克风试音。' : '添加服务商并配置模型后，即可测试连接。' }}</span><button v-if="isSuperAdmin" class="btn-primary" type="button" @click="openCreate">添加第一个服务商</button></div>
    <div v-else class="provider-grid">
      <article v-for="provider in visibleProviders" :key="provider.id" :class="['provider-card', { active: provider.is_active }]">
        <header class="provider-top"><div class="provider-brand" :class="provider.provider_type"><span :style="getProviderBrandStyle(provider)"><img v-if="getProviderBrand(provider)?.logo" class="provider-card-brand-image" :src="getProviderBrand(provider).logo" alt="" /><BaseIcon v-else :name="isVoice(provider) ? 'volume' : provider.provider_type === 'image' ? 'image' : 'sparkles'" :size="17" /></span><div><strong>{{ provider.name }}</strong><small>{{ isVoice(provider) ? '豆包 · Seeduplex' : provider.provider_type === 'image' ? '图像生成通道' : '文本生成通道' }}</small></div></div><span :class="['state-pill', provider.is_active ? 'state-active' : 'state-idle']"><i></i>{{ !provider.is_active ? '未启用' : isVoice(provider) ? '已启用' : '已加入调用链' }}</span></header>
        <div class="endpoint-row"><span class="endpoint-label">API ENDPOINT</span><code :title="provider.base_url">{{ provider.base_url }}</code></div>
        <div class="provider-meta"><div><small>当前配置模型</small><strong>{{ provider.selected_model || '尚未选择' }}</strong></div><div><small>优先级</small><strong><span class="priority-number">{{ provider.priority }}</span> {{ provider.priority === 1 ? '主用' : `第 ${provider.priority - 1} 备用` }}</strong></div><div v-if="isVoice(provider)"><small>音色</small><strong>{{ voices[provider.extra_options?.voice] }}</strong></div><div v-else><small>可选模型</small><strong>{{ provider.models?.length || 0 }} 个</strong></div></div>
        <div class="last-call-row"><span>{{ isVoice(provider) ? '最近试音' : '最近实际调用' }}</span><strong>{{ provider.last_call_model || '尚无调用记录' }}</strong><span v-if="provider.last_call_status" :class="['last-call-status', provider.last_call_status]">{{ provider.last_call_status === 'success' ? '成功' : provider.last_call_status === 'failed' ? '失败' : '熔断跳过' }}</span><small>{{ provider.last_called_at ? formatDate(provider.last_called_at) : '' }}</small></div>
        <div class="test-line"><span :class="['test-dot', provider.last_test_status || 'unknown']"></span><span>{{ provider.last_test_message || '尚未测试连接' }}</span><small>{{ provider.updated_at ? formatDate(provider.updated_at) : '' }}</small></div>
        <div v-if="isVoice(provider)" class="voice-tools">
          <strong>全双工 · 支持打断 · 实时转写</strong>
          <span>仅供后台试音，尚未接入正式面试。测试连接和试音可能消耗额度。</span>
          <div v-if="isSuperAdmin" class="action-group">
            <button type="button" :disabled="!!actingId" @click="voiceAction(provider, 'check')">检查配置</button>
            <button type="button" :disabled="!!actingId" @click="voiceAction(provider, 'test')">{{ actingId === provider.id && probing ? '连接中…' : '测试连接' }}</button>
            <button type="button" class="try-voice" :disabled="!!actingId" @click="trialProvider = provider">实时试音</button>
          </div>
        </div>
        <footer class="provider-actions">
          <button v-if="isSuperAdmin && isVoice(provider)" class="btn-activate" type="button" :disabled="!!actingId" @click="provider.is_active ? voiceAction(provider, 'disable') : activateProvider(provider)">{{ provider.is_active ? '停用' : '启用' }}</button>
          <button v-else-if="isSuperAdmin && !provider.is_active" class="btn-activate" type="button" :disabled="!provider.selected_model || actingId === provider.id" @click="activateProvider(provider)"><BaseIcon name="check" :size="14" /> {{ actingId === provider.id ? '处理中' : '加入故障转移' }}</button><span v-else-if="provider.is_active" class="active-note"><BaseIcon name="check-circle" :size="14" /> 正在参与调用</span><span v-else class="active-note">仅查看模式</span><div class="action-group"><button type="button" :disabled="actingId === provider.id" @click="openEdit(provider)">配置</button><button v-if="isSuperAdmin" type="button" class="danger-action" :disabled="actingId === provider.id" title="删除服务商配置" @click="deleteProvider(provider)">删除</button></div></footer>
      </article>
    </div>
    <p v-if="!isSuperAdmin" class="permission-note"><BaseIcon name="shield" :size="15" /> 当前账号具有查看权限；新增、编辑、删除和激活操作需要超级管理员权限。</p>

    <VoiceTrial v-if="trialProvider" :provider="trialProvider" @close="trialProvider = null" @finished="loadProviders" />
    <Teleport to="body"><div v-if="showEditor" class="modal-backdrop" @click.self="closeEditor"><section class="editor-modal" role="dialog" aria-modal="true" aria-labelledby="editor-title"><header class="modal-header"><div><p class="eyebrow">{{ editingId ? '渠道维护' : '接入新渠道' }}</p><h2 id="editor-title">{{ editingId ? '配置 AI 服务商' : '添加 AI 服务商' }}</h2></div><button class="icon-close" type="button" aria-label="关闭" @click="closeEditor"><BaseIcon name="x" :size="18" /></button></header>
      <form class="editor-body" @submit.prevent="saveProvider">
        <div v-if="editorError" class="form-alert" role="alert"><BaseIcon name="alert-triangle" :size="15" />{{ editorError }}</div>
        <div class="form-grid"><label>显示名称<input v-model.trim="form.name" required maxlength="100" :placeholder="isVoice(form) ? '例如：豆包实时语音' : '例如：主文本模型服务'" /></label><label>服务类型<select v-model="form.provider_type" :disabled="Boolean(editingId) || testing || fetchingModels" @change="changeProviderType"><option value="text">文本生成</option><option value="image">图像生成</option><option :value="VOICE">实时语音</option></select></label>
          <template v-if="isVoice(form)">
            <label>接入协议<select v-model="voiceOptions.protocol"><option value="seeduplex">豆包 Seeduplex</option></select></label>
            <label>音色<select v-model="voiceOptions.voice"><option v-for="(name, key) in voices" :key="key" :value="key">{{ name }}</option></select></label>
            <label>语速（-50 ~ 100）<input v-model.number="voiceOptions.speed" type="number" min="-50" max="100" required /></label>
            <label>音量（-50 ~ 100）<input v-model.number="voiceOptions.loudness" type="number" min="-50" max="100" required /></label>
          </template>
          <label class="span-2">{{ isVoice(form) ? 'WebSocket 地址（协议指定）' : 'API Base URL' }}<input :readonly="isVoice(form)" v-model.trim="form.base_url" required maxlength="500" placeholder="https://api.example.com/v1" autocomplete="url" /></label><label class="span-2">API Key <span class="label-hint">{{ editingId ? '留空保持已保存密钥不变；服务端不会回传密钥明文。' : '密钥只提交到服务端保存，不会在页面回显。' }}</span><input v-model="form.api_key" type="password" :required="!editingId" autocomplete="new-password" placeholder="粘贴服务商 API Key" /></label><label class="current-model-field">当前模型
          <select v-if="editingId && !isVoice(form)" v-model="form.selected_model">
            <option value="">请选择模型</option>
            <option v-for="model in modelChoices" :key="model.id" :value="model.id">{{ model.name || model.id }}</option>
          </select>
          <input
            v-else
            class="current-model-readonly"
            type="text"
            :value="selectedModelLabel"
            :placeholder="discoveredModels.length ? '请在下方按服务商分组选择' : '拉取模型后可选'"
            readonly
            aria-live="polite"
          />
        </label><label>{{ isVoice(form) ? '语音优先级' : '故障转移优先级' }}<select v-model.number="form.priority"><option v-for="option in priorityOptions" :key="option.value" :value="option.value" :disabled="!editingId && option.occupant">{{ option.value }} · {{ option.value === 1 ? '主用' : `第 ${option.value - 1} 备用` }}{{ option.occupant ? (editingId ? ` · 与「${option.occupant.name}」交换` : ` · 已被「${option.occupant.name}」占用`) : '' }}</option></select><span class="label-hint">每个服务类型每级仅允许一个模型；编辑时选择已占用梯队会与该配置交换位置。</span></label><label v-if="!isVoice(form)" class="span-2">额外请求头（JSON）<textarea v-model="form.extra_headers" rows="2" placeholder='例如：{"X-Region":"global"}'></textarea></label><label v-if="!isVoice(form)" class="span-2">扩展选项（JSON）<textarea v-model="form.extra_options" rows="2" placeholder='可选，例如：{"supports_json_schema":true}'></textarea></label></div>
        <p v-if="isVoice(form)" class="voice-tools">保存后可在服务商卡片检查配置、测试连接或试音，无需先启用。语速和音量设为 0 即使用默认值。</p>
        <template v-else>
        <div class="connection-tools"><div><strong>接入前检查</strong><small>测试连接需要 API Key；拉取模型可使用已保存的密钥。</small></div><div class="connection-actions"><button type="button" :disabled="testing || !form.base_url || !form.api_key" @click="testConnection"><BaseIcon name="check-circle" :size="14" />{{ testing ? '正在测试' : '测试连接' }}</button><button type="button" :disabled="fetchingModels || !form.base_url || (!form.api_key && !editingId)" @click="fetchModels"><BaseIcon name="refresh" :size="14" />{{ fetchingModels ? '获取中' : '拉取模型' }}</button></div></div>
        <div v-if="testResult" :class="['test-result', testResult.status === 'success' ? 'ok' : 'bad']"><BaseIcon :name="testResult.status === 'success' ? 'check-circle' : 'alert-triangle'" :size="16" /><span>{{ testResult.message }}</span><small v-if="testResult.response_time_ms">{{ testResult.response_time_ms }} ms</small></div>
        <div v-if="discoveredModels.length" class="discovered">
          <div class="discovered-head">
            <div><strong>可选模型 {{ modelChoices.length }} 个</strong><span class="provider-group-count">{{ discoveredModelGroups.length }} 个服务商</span></div>
            <span>列表会随配置保存；拉取模型会合并更新，不覆盖已有手动模型</span>
          </div>
          <div class="provider-model-groups" aria-label="按模型服务商选择模型">
            <ProviderModelGroup
              v-for="group in discoveredModelGroups"
              :key="group.key"
              :group="group"
              :selected-model-id="form.selected_model"
              @select="form.selected_model = $event"
            />
          </div>
        </div>
        <div class="manual-model"><input v-model.trim="manualModelId" placeholder="手动添加模型 ID" @keyup.enter.prevent="addManualModel" /><button type="button" :disabled="!manualModelId || addingModel" @click="addManualModel">{{ addingModel ? '添加中' : '加入可用模型' }}</button></div>
        </template>
        <footer class="modal-actions"><button type="button" class="btn-quiet" @click="closeEditor">取消</button><button type="submit" class="btn-primary" :disabled="saving || !isSuperAdmin">{{ saving ? '保存中…' : editingId ? '保存配置' : '创建服务商' }}</button></footer>
      </form>
    </section></div></Teleport>
  </section>
</template>

<script setup>
import { computed, onMounted, reactive, ref } from 'vue'
import VoiceTrial from '../components/VoiceTrial.vue'
import BaseIcon from '../components/BaseIcon.vue'
import ProviderModelGroup from '../components/ProviderModelGroup.vue'
import { getModelProviderGroups } from '../utils/modelProviders.js'
import { aiProviderApi } from '../api'
import { useAuthStore } from '../stores/auth'

const authStore = useAuthStore()
const isSuperAdmin = computed(() => authStore.role === 'superadmin')
const providers = ref([])
const loading = ref(false)
const filterType = ref('all')
const showEditor = ref(false)
const editingId = ref(null)
const saving = ref(false)
const testing = ref(false)
const fetchingModels = ref(false)
const addingModel = ref(false)
const actingId = ref(null)
const editorError = ref('')
const pageMessage = ref('')
const pageError = ref(false)
const testResult = ref(null)
const discoveredModels = ref([])
const manualModelId = ref('')
const form = reactive(blankForm())
const VOICE = 'realtime_voice'
const isVoice = provider => provider.provider_type === VOICE
const trialProvider = ref(null)
const probing = ref(false)
const voices = { zh_female_xiaohe_jupiter_bigtts: '小何 · 女声', zh_male_xiaotian_jupiter_bigtts: '小天 · 男声' }
const defaults = { protocol: 'seeduplex', voice: Object.keys(voices)[0], speed: 0, loudness: 0 }
const voiceOptions = reactive({ ...defaults })

function blankForm() { return { name: '', provider_type: 'text', base_url: '', api_key: '', extra_headers: '{}', extra_options: '{}', selected_model: '', priority: 1 } }
const visibleProviders = computed(() => [...(filterType.value === 'all' ? providers.value : providers.value.filter(provider => provider.provider_type === filterType.value))].sort((a, b) => a.provider_type.localeCompare(b.provider_type) || a.priority - b.priority || a.id - b.id))
const typeOptions = computed(() => [
  { value: 'all', label: '全部通道', count: providers.value.length },
  { value: 'text', label: '文本模型', count: providers.value.filter(p => p.provider_type === 'text').length },
  { value: VOICE, label: '实时语音', count: providers.value.filter(isVoice).length },
  { value: 'image', label: '图像模型', count: providers.value.filter(p => p.provider_type === 'image').length },
])
const discoveredModelGroups = computed(() => getModelProviderGroups(discoveredModels.value, form.base_url))
const modelChoices = computed(() => {
  const stored = providers.value.find(provider => provider.id === editingId.value)?.models || []
  const selected = form.selected_model ? [{ id: form.selected_model, name: form.selected_model }] : []
  const merged = [...stored, ...selected, ...discoveredModels.value]
  return [...new Map(merged.filter(model => model?.id).map(model => [model.id, model])).values()]
})
const priorityOptions = computed(() => Array.from({ length: 100 }, (_, index) => {
  const value = index + 1
  const occupant = providers.value.find(provider => provider.provider_type === form.provider_type && provider.priority === value && provider.id !== editingId.value)
  return { value, occupant }
}))
function selectAvailablePriority() {
  const available = priorityOptions.value.find(option => !option.occupant)
  if (available) form.priority = available.value
}
const selectedModelLabel = computed(() => modelChoices.value.find(model => model.id === form.selected_model)?.name || form.selected_model || '')
function getProviderBrand(provider) {
  if (!provider?.selected_model || isVoice(provider)) return null
  return getModelProviderGroups([{ id: provider.selected_model }], provider.base_url)[0] || null
}
function getProviderBrandStyle(provider) {
  const brand = getProviderBrand(provider)
  return brand?.logo ? { color: brand.color, backgroundColor: brand.softColor } : undefined
}
function formatDate(value) { if (!value) return ''; const date = new Date(value); return Number.isNaN(date.getTime()) ? '' : date.toLocaleString('zh-CN', { month: '2-digit', day: '2-digit', hour: '2-digit', minute: '2-digit' }) }
function notify(message, isError = false) { pageMessage.value = message; pageError.value = isError }
function parseObject(text, label) {
  if (!text.trim()) return null
  let value
  try { value = JSON.parse(text) } catch { throw new Error(`${label}必须是合法 JSON 格式。`) }
  if (!value || Array.isArray(value) || typeof value !== 'object') throw new Error(`${label}需要是 JSON 对象。`)
  return value
}
async function loadProviders() {
  loading.value = true
  try {
    const data = await aiProviderApi.list()
    providers.value = Array.isArray(data) ? data : []
  } catch (error) { notify(error?.message || '服务商列表加载失败。', true) }
  finally { loading.value = false }
}
function resetForm() { Object.assign(form, blankForm()); editorError.value = ''; testResult.value = null; discoveredModels.value = []; manualModelId.value = '' }
function changeProviderType() {
  const { name, provider_type } = form
  resetForm()
  Object.assign(form, { name, provider_type })
  if (isVoice(form)) {
    Object.assign(voiceOptions, defaults)
    form.base_url = 'wss://openspeech.bytedance.com/api/v3/duplex/realtime/dialogue'
    form.selected_model = '1.2.6.1'
  }
  selectAvailablePriority()
}
function openCreate() {
  if (!isSuperAdmin.value) return
  editingId.value = null
  form.name = ''
  form.provider_type = filterType.value === 'all' ? 'text' : filterType.value
  changeProviderType()
  showEditor.value = true
}
async function openEdit(provider) {
  resetForm(); form.provider_type = provider.provider_type; editingId.value = provider.id; showEditor.value = true
  try {
    const detail = await aiProviderApi.detail(provider.id)
    if (editingId.value !== provider.id) return
    if (isVoice(detail)) Object.assign(voiceOptions, defaults, detail.extra_options)
    Object.assign(form, { name: detail.name || '', provider_type: detail.provider_type || 'text', base_url: detail.base_url || '', api_key: '', extra_headers: JSON.stringify(detail.extra_headers || {}, null, 2), extra_options: JSON.stringify(detail.extra_options || {}, null, 2), selected_model: detail.selected_model || '', priority: detail.priority || 1 })
    discoveredModels.value = Array.isArray(detail.models) ? detail.models : []
  } catch (error) { editorError.value = error?.message || '配置详情加载失败。' }
}
function closeEditor() { form.api_key = ''; showEditor.value = false; editingId.value = null }
function connectionPayload() { return { base_url: form.base_url.trim(), api_key: form.api_key || null, extra_headers: parseObject(form.extra_headers, '额外请求头'), ...(editingId.value ? { provider_id: editingId.value } : {}) } }
async function testConnection() {
  editorError.value = ''; testResult.value = null
  try { testing.value = true; testResult.value = await aiProviderApi.testConnection(connectionPayload()) }
  catch (error) { editorError.value = error?.message || '连接测试失败。' }
  finally { testing.value = false }
}
async function fetchModels() {
  editorError.value = ''
  try { fetchingModels.value = true; const data = await aiProviderApi.fetchModels(connectionPayload()); const fetched = data.models || []; const currentModelMissing = Boolean(form.selected_model && !fetched.some(model => model.id === form.selected_model)); const merged = [...discoveredModels.value, ...fetched]; discoveredModels.value = [...new Map(merged.filter(model => model?.id).map(model => [model.id, model])).values()]; notify(currentModelMissing ? `已读取 ${data.count ?? fetched.length} 个模型；当前模型「${form.selected_model}」不在返回列表中，已保留原选择，请确认服务商仍支持该模型。` : `已读取 ${data.count ?? fetched.length} 个模型；已有模型选择已保留。`, currentModelMissing) }
  catch (error) { editorError.value = error?.message || '模型列表获取失败。' }
  finally { fetchingModels.value = false }
}
async function saveProvider() {
  if (!isSuperAdmin.value) return
  editorError.value = ''; saving.value = true
  try {
    const wasEditing = Boolean(editingId.value)
    const payload = { name: form.name.trim(), provider_type: form.provider_type, base_url: form.base_url.trim(), extra_headers: isVoice(form) ? null : parseObject(form.extra_headers, '额外请求头'), extra_options: isVoice(form) ? { ...voiceOptions } : parseObject(form.extra_options, '扩展选项'), selected_model: form.selected_model || null, models: modelChoices.value, priority: Number(form.priority) }
    if (form.api_key.trim()) payload.api_key = form.api_key
    if (!wasEditing && !payload.api_key) throw new Error('新增服务商时必须填写 API Key。')
    if (wasEditing) await aiProviderApi.update(editingId.value, payload)
    else await aiProviderApi.create(payload)
    if (filterType.value !== 'all') filterType.value = payload.provider_type
    closeEditor(); await loadProviders()
    notify(wasEditing ? '服务商配置与可选模型目录已更新。' : '服务商配置与可选模型目录已创建。')
  } catch (error) { editorError.value = error?.message || '保存服务商失败。' }
  finally { saving.value = false }
}
async function addManualModel() {
  const modelId = manualModelId.value.trim()
  if (!modelId) return
  if (!editingId.value) {
    if (!discoveredModels.value.some(model => model.id === modelId)) discoveredModels.value.push({ id: modelId, name: modelId })
    form.selected_model = form.selected_model || modelId
    manualModelId.value = ''
    notify('模型已加入待保存列表。')
    return
  }
  addingModel.value = true; editorError.value = ''
  try {
    await aiProviderApi.addModel(editingId.value, { model_id: modelId, model_name: modelId })
    form.selected_model = form.selected_model || modelId
    manualModelId.value = ''
    await loadProviders()
    const detail = await aiProviderApi.detail(editingId.value)
    discoveredModels.value = detail.models || []
    notify('模型已加入服务商列表。')
  } catch (error) { editorError.value = error?.message || '模型添加失败。' }
  finally { addingModel.value = false }
}
async function voiceAction(provider, action) {
  if (!isSuperAdmin.value || actingId.value) return
  if (action === 'test' && !window.confirm('将连接豆包并建立短时会话，可能消耗额度。继续吗？')) return
  actingId.value = provider.id
  probing.value = action === 'test'
  try {
    const invoke = { check: aiProviderApi.checkVoice, test: aiProviderApi.testVoice, disable: aiProviderApi.deactivateVoice }[action]
    const result = await invoke(provider.id)
    notify(result?.message || '实时语音服务已停用。', result?.status === 'failed')
    if (action !== 'check') await loadProviders()
  } catch (error) { notify(error.message || '语音操作失败。', true) }
  finally { actingId.value = null; probing.value = false }
}
async function activateProvider(provider) {
  if (!isSuperAdmin.value || !provider.selected_model) return
  if (!window.confirm(`确定将「${provider.name}」加入 ${isVoice(provider) ? '实时语音' : provider.provider_type === 'image' ? '图像' : '文本'}模型调用链？${isVoice(provider) ? '当前不会改变正式面试。' : ''}`)) return
  actingId.value = provider.id
  try { await aiProviderApi.activate(provider.id); await loadProviders(); notify(`${provider.name} 已加入调用链。`) }
  catch (error) { notify(error?.message || '激活失败，请确认已选择模型。', true) }
  finally { actingId.value = null }
}
async function deleteProvider(provider) {
  if (!isSuperAdmin.value) return
  const remainingActive = providers.value.filter(item => item.provider_type === provider.provider_type && item.is_active && item.id !== provider.id).length
  const impact = isVoice(provider) ? '删除不会改变正式面试。' : provider.is_active && remainingActive === 0 ? '这是该类型最后一个已启用模型，删除后对应 AI 功能将不可用。' : provider.is_active ? '它正在参与调用；删除后新请求将按剩余优先级路由，已开始的请求可继续完成。' : '此配置不会再参与后续调用。'
  if (!window.confirm(`确定删除「${provider.name}」(${provider.selected_model || '未选模型'})？${impact}历史业务数据会保留。`)) return
  actingId.value = provider.id
  try { await aiProviderApi.delete(provider.id); await loadProviders(); notify('服务商配置已删除，剩余优先级已自动整理。') }
  catch (error) { notify(error?.message || '删除失败。', true) }
  finally { actingId.value = null }
}
onMounted(loadProviders)
</script>

<style scoped>
.providers-page { max-width:1400px; margin:0 auto; color:var(--admin-text-primary); }
.page-heading { display:flex; justify-content:space-between; align-items:flex-end; gap:20px; margin-bottom:24px; }
.eyebrow { margin-bottom:7px; color:var(--admin-primary); font-size:10px; font-weight:700; letter-spacing:.12em; text-transform:uppercase; }
h1 { font-size:25px; letter-spacing:-.04em; }
.subtitle { margin-top:8px; color:var(--admin-text-secondary); font-size:13px; line-height:1.7; }
.create-btn { display:flex; align-items:center; gap:8px; white-space:nowrap; }
.overview-grid { display:grid; grid-template-columns:repeat(5,minmax(0,1fr)); gap:12px; margin-bottom:24px; }
.overview-card { display:grid; grid-template-columns:34px 1fr; grid-template-rows:auto auto auto; column-gap:11px; align-content:center; min-height:112px; padding:15px 17px; border:1px solid var(--admin-border); border-radius:var(--admin-radius-lg); background:var(--admin-bg-card); }
.overview-icon { grid-row:1/4; display:grid; place-items:center; width:34px; height:34px; color:var(--admin-primary); background:var(--admin-primary-soft); border-radius:9px; }
.overview-card>span:nth-child(2) { align-self:end; color:var(--admin-text-secondary); font-size:11px; }
.overview-card strong { font-size:24px; line-height:1.3; letter-spacing:-.04em; font-variant-numeric:tabular-nums; }
.overview-card small { color:var(--admin-text-muted); font-size:10px; }
.notice { position:relative; display:flex; align-items:center; gap:9px; padding:11px 40px 11px 13px; margin-bottom:16px; border-radius:var(--admin-radius-md); font-size:12px; }
.notice-success { color:#15803d; background:rgba(34,197,94,.08); border:1px solid rgba(34,197,94,.2); }
.notice-error { color:var(--admin-danger); background:rgba(220,38,38,.07); border:1px solid rgba(220,38,38,.2); }
.notice-close { position:absolute; right:7px; top:50%; transform:translateY(-50%); display:grid; place-items:center; padding:5px; border:0; background:transparent; color:inherit; }
.filter-bar { display:flex; justify-content:space-between; align-items:center; margin-bottom:14px; }
.filters { display:flex; gap:7px; }
.filter-chip { display:flex; align-items:center; gap:9px; padding:7px 11px; border:1px solid transparent; background:transparent; color:var(--admin-text-secondary); border-radius:20px; font-size:12px; }
.filter-chip span { min-width:19px; padding:1px 5px; border-radius:10px; background:var(--admin-bg-muted); color:var(--admin-text-muted); font-size:10px; }
.filter-chip.active { color:var(--admin-primary); border-color:var(--admin-border); background:var(--admin-bg-card); }
.filter-chip.active span { color:var(--admin-primary); background:var(--admin-primary-soft); }
.refresh-btn { display:flex; align-items:center; gap:6px; padding:6px 9px; background:transparent; border:1px solid var(--admin-border); color:var(--admin-text-secondary); }
.provider-grid { display:grid; grid-template-columns:repeat(2,minmax(0,1fr)); gap:14px; }
.provider-card { min-width:0; padding:18px; background:var(--admin-bg-card); border:1px solid var(--admin-border); border-radius:var(--admin-radius-lg); transition:border-color .16s,transform .16s; }
.provider-card:hover { border-color:var(--admin-border-strong); transform:translateY(-1px); }
.provider-card.active { border-color:color-mix(in srgb,var(--admin-primary) 45%,var(--admin-border)); box-shadow:inset 0 2px 0 var(--admin-primary); }
.provider-top { display:flex; justify-content:space-between; align-items:center; gap:12px; }
.provider-brand { display:flex; align-items:center; gap:10px; min-width:0; }
.provider-brand>span { display:grid; place-items:center; width:38px; height:38px; flex:none; border-radius:10px; color:var(--admin-primary); background:var(--admin-primary-soft); }
.provider-brand.image>span { color:#a855f7; background:rgba(168,85,247,.1); }
.provider-card-brand-image { display:block; width:26px; height:26px; object-fit:contain; }
.provider-brand strong,.provider-brand small { display:block; }
.provider-brand strong { max-width:300px; overflow:hidden; text-overflow:ellipsis; white-space:nowrap; font-size:14px; }
.provider-brand small { margin-top:4px; color:var(--admin-text-muted); font-size:10px; }
.state-pill { display:flex; align-items:center; gap:6px; white-space:nowrap; padding:5px 8px; border-radius:12px; font-size:10px; }
.state-pill i,.test-dot { width:6px; height:6px; border-radius:50%; background:currentColor; }
.state-active { color:#15803d; background:rgba(34,197,94,.1); }
.state-idle { color:var(--admin-text-muted); background:var(--admin-bg-muted); }
.endpoint-row { display:flex; align-items:center; gap:10px; margin:17px 0 13px; padding:10px; background:var(--admin-bg-page); border:1px solid var(--admin-border); border-radius:var(--admin-radius-md); }
.endpoint-label { flex:none; color:var(--admin-text-muted); font-size:9px; letter-spacing:.08em; }
.endpoint-row code { overflow:hidden; color:var(--admin-text-secondary); text-overflow:ellipsis; white-space:nowrap; font-size:11px; }
.provider-meta { display:grid; grid-template-columns:1.35fr 1fr .8fr; gap:8px; }
.provider-meta>div { min-width:0; padding:9px 10px; background:var(--admin-bg-card); border:1px solid var(--admin-border); border-radius:var(--admin-radius-md); }
.provider-meta small,.provider-meta strong { display:block; }
.provider-meta small { color:var(--admin-text-muted); font-size:10px; }
.provider-meta strong { margin-top:5px; overflow:hidden; text-overflow:ellipsis; white-space:nowrap; font-size:11px; }
.priority-number { color:var(--admin-primary); }
.last-call-row { display:flex; align-items:center; gap:8px; padding:9px 0; border-top:1px solid var(--admin-border); color:var(--admin-text-muted); font-size:10px; }.last-call-row strong { max-width:42%; overflow:hidden; color:var(--admin-text-primary); text-overflow:ellipsis; white-space:nowrap; }.last-call-row small { margin-left:auto; }.last-call-status { padding:2px 6px; border-radius:10px; background:var(--admin-bg-muted); }.last-call-status.success { color:#15803d; }.last-call-status.failed { color:var(--admin-danger); }
.test-line { display:flex; align-items:center; gap:7px; min-height:38px; color:var(--admin-text-muted); font-size:10px; }
.test-line span:nth-child(2) { overflow:hidden; text-overflow:ellipsis; white-space:nowrap; }
.test-line small { margin-left:auto; white-space:nowrap; }
.test-dot.success { color:#16a34a; }.test-dot.failed { color:#dc2626; }.test-dot.unknown { color:var(--admin-border-strong); }
.provider-actions { display:flex; align-items:center; justify-content:space-between; gap:10px; padding-top:12px; border-top:1px solid var(--admin-border); }
.btn-activate { display:flex; align-items:center; gap:6px; padding:6px 10px; border:0; background:var(--admin-primary-soft); color:var(--admin-primary); font-size:11px; }
.btn-activate:disabled { opacity:.45; cursor:not-allowed; }
.active-note { display:flex; align-items:center; gap:6px; color:#15803d; font-size:11px; }
.action-group { display:flex; flex-wrap:wrap; gap:6px; }
.voice-tools { display:grid; gap:8px; margin:12px 0; padding:12px; background:var(--admin-bg-muted); border-radius:var(--admin-radius-md); font-size:12px; line-height:1.6; color:var(--admin-text-secondary); }
.voice-tools strong { color:var(--admin-text-primary); }
.voice-tools .action-group button { font-size:12px; background:var(--admin-bg-card); }
.voice-tools .action-group .try-voice { color:var(--admin-primary); background:var(--admin-primary-soft); }
.action-group button { padding:5px 8px; background:transparent; border:1px solid var(--admin-border); color:var(--admin-text-secondary); font-size:10px; }
.action-group .danger-action { color:var(--admin-danger); border-color:rgba(220,38,38,.2); }
.action-group button:disabled { opacity:.4; cursor:not-allowed; }
.permission-note { display:flex; align-items:center; gap:8px; margin-top:18px; color:var(--admin-text-muted); font-size:11px; }
.loading-panel,.empty-panel { min-height:250px; display:flex; flex-direction:column; align-items:center; justify-content:center; gap:11px; padding:24px; background:var(--admin-bg-card); border:1px dashed var(--admin-border); border-radius:var(--admin-radius-lg); color:var(--admin-text-muted); text-align:center; font-size:12px; }
.empty-panel strong { color:var(--admin-text-primary); font-size:14px; }
.empty-panel .btn-primary { margin-top:6px; }
.empty-symbol { display:grid; place-items:center; width:50px; height:50px; border-radius:50%; background:var(--admin-primary-soft); color:var(--admin-primary); }
.spinner { width:19px; height:19px; border:2px solid var(--admin-border); border-top-color:var(--admin-primary); border-radius:50%; animation:spin .7s linear infinite; }
.modal-backdrop { position:fixed; inset:0; z-index:1100; display:grid; place-items:center; padding:22px; background:rgba(10,15,25,.5); backdrop-filter:blur(3px); }
.editor-modal { width:min(720px,100%); max-height:min(92vh,900px); display:flex; flex-direction:column; background:var(--admin-bg-page); border:1px solid var(--admin-border); border-radius:12px; box-shadow:0 24px 70px rgba(0,0,0,.22); overflow:hidden; animation:modal-in .18s ease-out; }
.modal-header { display:flex; align-items:center; justify-content:space-between; padding:18px 22px; background:var(--admin-bg-card); border-bottom:1px solid var(--admin-border); }
.modal-header h2 { font-size:17px; }
.icon-close { display:grid; place-items:center; width:34px; height:34px; padding:0; background:var(--admin-bg-page); border:1px solid var(--admin-border); color:var(--admin-text-secondary); }
.editor-body { overflow:auto; padding:20px 22px 16px; }
.form-grid { display:grid; grid-template-columns:1fr 1fr; gap:14px; }
.form-grid label { display:flex; flex-direction:column; gap:7px; color:var(--admin-text-secondary); font-size:11px; font-weight:600; }
.form-grid input,.form-grid select,.form-grid textarea { width:100%; font-size:12px; }
.form-grid .current-model-readonly[readonly] { cursor:default; background:var(--admin-bg-muted); color:var(--admin-primary); }
.form-grid .current-model-readonly[readonly]::placeholder { color:var(--admin-text-muted); }
.form-grid textarea { resize:vertical; font-family:ui-monospace,SFMono-Regular,Consolas,monospace; font-size:10px; }
.span-2 { grid-column:1/-1; }
.label-hint { display:inline; color:var(--admin-text-muted); font-size:10px; font-weight:400; }
.connection-tools { display:flex; justify-content:space-between; align-items:center; gap:12px; margin-top:16px; padding:12px; background:var(--admin-bg-card); border:1px solid var(--admin-border); border-radius:var(--admin-radius-md); }
.connection-tools strong,.connection-tools small { display:block; }
.connection-tools strong { font-size:11px; }
.connection-tools small { margin-top:4px; color:var(--admin-text-muted); font-size:10px; }
.connection-actions { display:flex; gap:7px; }
.connection-actions button,.manual-model button { display:flex; align-items:center; gap:5px; padding:6px 8px; background:var(--admin-bg-card); border:1px solid var(--admin-border); color:var(--admin-text-secondary); font-size:10px; white-space:nowrap; }
.connection-actions button:disabled,.manual-model button:disabled { opacity:.4; cursor:not-allowed; }
.test-result { display:flex; align-items:center; gap:8px; padding:10px 12px; margin-top:10px; border-radius:var(--admin-radius-md); font-size:11px; }
.test-result small { margin-left:auto; }.test-result.ok { color:#15803d; background:rgba(34,197,94,.09); }.test-result.bad { color:var(--admin-danger); background:rgba(220,38,38,.08); }
.discovered { margin-top:14px; padding:12px; background:var(--admin-bg-card); border:1px solid var(--admin-border); border-radius:var(--admin-radius-md); }
.discovered-head { display:flex; align-items:flex-start; justify-content:space-between; gap:10px; font-size:10px; }.discovered-head>div { display:flex; min-width:0; flex-wrap:wrap; align-items:center; gap:8px; }.discovered-head>span { color:var(--admin-text-muted); text-align:right; }.provider-group-count { padding:2px 6px; border-radius:20px; background:var(--admin-primary-soft); color:var(--admin-primary); font-size:9px; font-weight:600; white-space:nowrap; }.provider-model-groups { display:grid; gap:7px; margin-top:11px; }
.manual-model { display:flex; gap:8px; margin-top:12px; }.manual-model input { flex:1; min-width:0; }
.form-alert { display:flex; gap:8px; align-items:center; margin-bottom:14px; padding:10px; background:rgba(220,38,38,.07); border:1px solid rgba(220,38,38,.2); border-radius:var(--admin-radius-md); color:var(--admin-danger); font-size:11px; }
.modal-actions { display:flex; justify-content:flex-end; gap:8px; padding-top:16px; margin-top:16px; border-top:1px solid var(--admin-border); }
.modal-actions button { min-width:92px; }.btn-quiet { background:transparent; border:1px solid var(--admin-border); color:var(--admin-text-secondary); }
@keyframes spin { to { transform:rotate(360deg); } }@keyframes modal-in { from { opacity:0; transform:translateY(8px) scale(.99); } to { opacity:1; transform:none; } }
@media(max-width:950px) { .overview-grid { grid-template-columns:repeat(2,1fr); }.provider-grid { grid-template-columns:1fr; } }
@media(max-width:600px) { .page-heading { align-items:flex-start; flex-direction:column; }.create-btn { width:100%; justify-content:center; }.overview-grid { gap:8px; }.overview-card { min-height:96px; padding:11px; }.filter-bar { align-items:flex-start; gap:8px; }.filters { flex-wrap:wrap; }.provider-card { padding:14px; }.form-grid { grid-template-columns:1fr; }.span-2 { grid-column:auto; }.connection-tools { align-items:flex-start; flex-direction:column; }.connection-actions { width:100%; }.connection-actions button { flex:1; justify-content:center; }.modal-backdrop { padding:8px; }.editor-modal { max-height:96vh; }.editor-body,.modal-header { padding-left:15px; padding-right:15px; }.discovered-head { flex-direction:column; gap:5px; }.discovered-head>span { text-align:left; }.discovered { padding:10px; } }
</style>
