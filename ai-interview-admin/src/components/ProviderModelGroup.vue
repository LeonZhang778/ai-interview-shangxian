<template>
  <article ref="rootEl" class="model-provider" :class="{ 'model-provider--open': isOpen }">
    <button
      class="model-provider-trigger"
      type="button"
      aria-haspopup="listbox"
      :aria-expanded="isOpen"
      :aria-label="triggerLabel"
      @click="togglePicker"
      @keydown.down.prevent="openPicker"
    >
      <span class="model-provider-logo" :style="logoStyle" aria-hidden="true">
        <img v-if="group.logo" class="model-provider-logo-image" :src="group.logo" alt="" />
        <span v-else>{{ group.mark }}</span>
      </span>
      <span class="model-provider-details">
        <span class="model-provider-name">{{ group.name }}</span>
        <span class="model-provider-count">{{ group.models.length }} 个模型</span>
      </span>
      <span class="model-provider-selection" :class="{ 'is-selected': selectedLabel }">
        {{ selectedLabel || '选择模型' }}
      </span>
      <span class="model-provider-arrow" :class="{ 'is-open': isOpen }">
        <BaseIcon name="chevron-down" :size="16" />
      </span>
    </button>

    <div v-if="isOpen" class="model-picker-panel">
      <label class="model-picker-search">
        <BaseIcon name="search" :size="15" />
        <input
          ref="searchInput"
          v-model="query"
          type="search"
          role="combobox"
          aria-autocomplete="list"
          aria-haspopup="listbox"
          :aria-expanded="true"
          :aria-controls="listId"
          :aria-label="`搜索 ${group.name} 模型`"
          placeholder="搜索模型名称或 ID…"
          autocomplete="off"
          @keydown.escape.stop.prevent="closePicker(true)"
          @keydown.enter.prevent="selectFirstMatch"
        />
        <kbd v-if="query" class="search-result-count">{{ filteredModels.length }}</kbd>
        <kbd v-else class="search-shortcut">ESC</kbd>
      </label>

      <div :id="listId" class="model-picker-options" role="listbox" :aria-label="`${group.name} 模型列表`">
        <button
          v-for="model in filteredModels"
          :key="model.id"
          class="model-picker-option"
          :class="{ 'is-selected': selectedModelId === model.id }"
          type="button"
          role="option"
          :aria-selected="selectedModelId === model.id"
          @click="selectModel(model)"
        >
          <span>{{ model.name || model.id }}</span>
        </button>
        <p v-if="!filteredModels.length" class="model-picker-empty">没有找到匹配的模型</p>
      </div>
      <p class="model-picker-hint">输入模型名称即可快速筛选</p>
    </div>
  </article>
</template>

<script setup>
import { computed, nextTick, onBeforeUnmount, onMounted, ref } from 'vue'
import BaseIcon from './BaseIcon.vue'

const props = defineProps({
  group: { type: Object, required: true },
  selectedModelId: { type: String, default: '' },
})
const emit = defineEmits(['select'])
const rootEl = ref(null)
const searchInput = ref(null)
const isOpen = ref(false)
const query = ref('')
const listId = `model-options-${props.group.key}`

const selectedModel = computed(() => props.group.models.find(model => model.id === props.selectedModelId))
const selectedLabel = computed(() => selectedModel.value?.name || selectedModel.value?.id || '')
const triggerLabel = computed(() => `${props.group.name}，${props.group.models.length} 个模型。${selectedLabel.value ? `已选择：${selectedLabel.value}` : '点击筛选模型'}`)
const logoStyle = computed(() => ({ color: props.group.color, backgroundColor: props.group.softColor }))
const filteredModels = computed(() => {
  const term = query.value.trim().toLocaleLowerCase()
  if (!term) return props.group.models
  return props.group.models.filter(model => `${model.name || ''} ${model.id}`.toLocaleLowerCase().includes(term))
})

function closePicker(restoreFocus = false) {
  isOpen.value = false
  query.value = ''
  if (restoreFocus) nextTick(() => rootEl.value?.querySelector('.model-provider-trigger')?.focus())
}

async function openPicker() {
  if (isOpen.value) return
  isOpen.value = true
  query.value = ''
  await nextTick()
  searchInput.value?.focus()
}

function togglePicker() {
  if (isOpen.value) closePicker()
  else openPicker()
}

function selectModel(model) {
  emit('select', model.id)
  closePicker(true)
}

function selectFirstMatch() {
  if (filteredModels.value.length === 1) selectModel(filteredModels.value[0])
}

function onPointerDown(event) {
  if (isOpen.value && !rootEl.value?.contains(event.target)) closePicker()
}

onMounted(() => document.addEventListener('pointerdown', onPointerDown))
onBeforeUnmount(() => document.removeEventListener('pointerdown', onPointerDown))
</script>

<style scoped>
.model-provider { overflow: visible; border: 1px solid var(--admin-border); border-radius: var(--admin-radius-lg); background: var(--admin-bg-card); transition: border-color .16s ease, box-shadow .16s ease; }
.model-provider:hover { border-color: var(--admin-border-strong); }
.model-provider--open { position: relative; z-index: 2; border-color: color-mix(in srgb, var(--admin-primary) 46%, var(--admin-border)); box-shadow: 0 5px 18px rgba(37, 99, 235, .08); }
.model-provider-trigger { display: grid; width: 100%; min-height: 60px; grid-template-columns: 36px minmax(110px, 1fr) minmax(90px, 1.2fr) 20px; align-items: center; gap: 11px; padding: 9px 13px; border: 0; border-radius: inherit; background: transparent; color: var(--admin-text-primary); text-align: left; }
.model-provider-trigger:hover:not(:disabled) { opacity: 1; background: var(--admin-bg-muted); }
.model-provider-logo { display: grid; width: 34px; height: 34px; place-items: center; border: 1px solid color-mix(in srgb, currentColor 15%, transparent); border-radius: 10px; font-size: 15px; font-weight: 750; letter-spacing: -.06em; user-select: none; }
.model-provider-logo-image { display: block; width: 25px; height: 25px; object-fit: contain; }
.model-provider-details { display: flex; min-width: 0; align-items: center; justify-content: space-between; gap: 8px; }
.model-provider-name { overflow: hidden; font-size: 12px; font-weight: 700; text-overflow: ellipsis; white-space: nowrap; }
.model-provider-count { flex: 0 0 auto; color: var(--admin-text-muted); font-size: 10px; font-weight: 450; white-space: nowrap; }
.model-provider-selection { min-width: 0; overflow: hidden; color: var(--admin-text-muted); font-size: 10px; text-align: right; text-overflow: ellipsis; white-space: nowrap; }
.model-provider-selection.is-selected { color: var(--admin-primary); font-weight: 600; }
.model-provider-arrow { display: grid; place-items: center; color: var(--admin-text-muted); transition: transform .16s ease, color .16s ease; }
.model-provider-arrow.is-open { transform: rotate(180deg); color: var(--admin-primary); }
.model-picker-panel { padding: 0 12px 12px; border-top: 1px solid var(--admin-border); animation: picker-reveal .14s ease-out both; }
@keyframes picker-reveal { from { opacity: 0; transform: translateY(-3px); } to { opacity: 1; transform: translateY(0); } }
.model-picker-search { display: flex; min-height: 37px; align-items: center; gap: 8px; padding: 0 10px; margin-top: 11px; border: 1px solid var(--admin-border); border-radius: var(--admin-radius-md); background: var(--admin-bg-page); color: var(--admin-text-muted); }
.model-picker-search:focus-within { border-color: var(--admin-primary); box-shadow: 0 0 0 3px color-mix(in srgb, var(--admin-primary) 12%, transparent); }
.model-picker-search input { width: 100%; min-width: 0; height: 35px; padding: 0; border: 0; outline: 0; background: transparent; box-shadow: none; color: var(--admin-text-primary); font: inherit; font-size: 11px; }
.model-picker-search input::placeholder { color: var(--admin-text-muted); }
.model-picker-search input:focus-visible { outline: 0; }
.model-picker-search input::-webkit-search-cancel-button { cursor: pointer; }
.model-picker-search kbd { flex: 0 0 auto; padding: 2px 5px; border: 1px solid var(--admin-border); border-radius: 4px; color: var(--admin-text-muted); font-family: inherit; font-size: 9px; }
.model-picker-options { max-height: 178px; overflow: auto; overscroll-behavior: contain; margin-top: 7px; scrollbar-width: thin; scrollbar-color: var(--admin-border-strong) transparent; }
.model-picker-option { display: block; width: 100%; min-height: 34px; padding: 8px 10px; overflow: hidden; border: 0; border-radius: 6px; background: transparent; color: var(--admin-text-secondary); font-size: 11px; text-align: left; text-overflow: ellipsis; white-space: nowrap; }
.model-picker-option:hover:not(:disabled), .model-picker-option:focus-visible { outline: 0; background: var(--admin-bg-muted); color: var(--admin-text-primary); opacity: 1; }
.model-picker-option.is-selected { background: var(--admin-primary-soft); color: var(--admin-primary); font-weight: 650; }
.model-picker-empty { padding: 16px 10px; color: var(--admin-text-muted); font-size: 11px; text-align: center; }
.model-picker-hint { padding: 8px 2px 0; color: var(--admin-text-muted); font-size: 9px; }

@media (max-width: 600px) {
  .model-provider-trigger { grid-template-columns: 34px minmax(0, 1fr) 18px; gap: 9px; }
  .model-provider-selection { grid-column: 2; grid-row: 2; text-align: left; }
  .model-provider-arrow { grid-column: 3; grid-row: 1 / span 2; }
  .model-provider-name { max-width: 160px; }
}

@media (prefers-reduced-motion: reduce) {
  .model-provider, .model-provider-arrow { transition: none; }
  .model-picker-panel { animation: none; }
}
</style>
