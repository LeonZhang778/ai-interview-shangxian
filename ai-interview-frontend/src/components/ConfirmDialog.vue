<template>
  <Teleport to="body">
    <div v-if="open" class="confirm-overlay" @click.self="$emit('cancel')">
      <div ref="dialogEl" class="confirm-dialog" role="alertdialog" aria-modal="true" :aria-labelledby="titleId" :aria-describedby="bodyId">
        <div class="confirm-icon" :class="{ danger: danger }">
          <BaseIcon :name="danger ? 'alert-triangle' : 'info'" :size="20" />
        </div>
        <h3 :id="titleId" class="confirm-title">{{ title }}</h3>
        <p :id="bodyId" class="confirm-message">{{ message }}</p>
        <div class="confirm-actions">
          <button type="button" class="btn-cancel" @click="$emit('cancel')" :disabled="loading">{{ cancelText }}</button>
          <button type="button" class="btn-confirm" :class="{ danger }" @click="$emit('confirm')" :disabled="loading">
            {{ loading ? '处理中…' : confirmText }}
          </button>
        </div>
      </div>
    </div>
  </Teleport>
</template>

<script setup>
import { onMounted, onUnmounted, watch, nextTick, ref } from 'vue'
import BaseIcon from './BaseIcon.vue'

const props = defineProps({
  open: { type: Boolean, default: false },
  title: { type: String, default: '确认操作' },
  message: { type: String, default: '' },
  confirmText: { type: String, default: '确定' },
  cancelText: { type: String, default: '取消' },
  danger: { type: Boolean, default: false },
  loading: { type: Boolean, default: false },
})
const emit = defineEmits(['confirm', 'cancel'])

const titleId = `confirm-title-${Math.random().toString(36).slice(2, 8)}`
const bodyId = `confirm-body-${Math.random().toString(36).slice(2, 8)}`
const dialogEl = ref(null)

function onKeydown(event) {
  if (event.key === 'Escape' && props.open && !props.loading) {
    event.preventDefault()
    emit('cancel')
  }
}

watch(() => props.open, async (isOpen) => {
  if (!isOpen) return
  await nextTick()
  dialogEl.value?.querySelector('.btn-cancel')?.focus()
})

onMounted(() => window.addEventListener('keydown', onKeydown))
onUnmounted(() => window.removeEventListener('keydown', onKeydown))
</script>

<style scoped>
.confirm-overlay {
  position: fixed;
  inset: 0;
  z-index: 10000;
  display: flex;
  align-items: center;
  justify-content: center;
  padding: 20px;
  background: rgba(10, 10, 10, 0.42);
}
.confirm-dialog {
  width: min(100%, 400px);
  padding: 24px 24px 20px;
  border: 1px solid var(--border-default);
  border-radius: 16px;
  background: var(--bg-card);
  box-shadow: var(--shadow-lg);
}
.confirm-icon {
  display: grid;
  width: 40px;
  height: 40px;
  place-items: center;
  margin-bottom: 14px;
  border-radius: 12px;
  background: var(--accent-tint);
  color: var(--accent-primary);
}
.confirm-icon.danger { background: var(--red-bg); color: var(--state-error); }
.confirm-title {
  margin: 0 0 8px;
  color: var(--text-primary);
  font-size: 17px;
  font-weight: 650;
  line-height: 1.5;
}
.confirm-message {
  margin: 0 0 22px;
  color: var(--text-secondary);
  font-size: 14px;
  line-height: 1.7;
}
.confirm-actions {
  display: flex;
  justify-content: flex-end;
  gap: 10px;
}
.btn-cancel,
.btn-confirm {
  min-height: 40px;
  padding: 0 18px;
  border-radius: 10px;
  font-size: 14px;
  font-weight: 600;
  cursor: pointer;
}
.btn-cancel {
  border: 1px solid var(--border-default);
  background: var(--bg-card);
  color: var(--text-secondary);
}
.btn-cancel:hover:not(:disabled) {
  border-color: var(--border-hover);
  color: var(--text-primary);
}
.btn-confirm {
  border: 1px solid var(--accent-primary);
  background: var(--accent-primary);
  color: var(--on-accent);
}
.btn-confirm.danger {
  border-color: var(--state-error);
  background: var(--state-error);
  color: #fff;
}
.btn-confirm:hover:not(:disabled) { opacity: 0.9; }
.btn-cancel:disabled,
.btn-confirm:disabled { opacity: 0.6; cursor: wait; }
</style>
