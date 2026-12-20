<template>
  <div class="empty-state-block">
    <EmptyIllustration :type="illustration" :size="size" class="empty-ill" />
    <p class="empty-title">{{ title }}</p>
    <p v-if="description" class="empty-desc">{{ description }}</p>
    <div v-if="primaryLabel || secondaryLabel || $slots.actions" class="empty-actions">
      <slot name="actions">
        <router-link v-if="primaryTo" :to="primaryTo" class="empty-btn empty-btn-primary">
          {{ primaryLabel }}
        </router-link>
        <button v-else-if="primaryLabel" type="button" class="empty-btn empty-btn-primary" @click="$emit('primary')">
          {{ primaryLabel }}
        </button>
        <router-link v-if="secondaryTo" :to="secondaryTo" class="empty-btn empty-btn-secondary">
          {{ secondaryLabel }}
        </router-link>
        <button v-else-if="secondaryLabel" type="button" class="empty-btn empty-btn-secondary" @click="$emit('secondary')">
          {{ secondaryLabel }}
        </button>
      </slot>
    </div>
    <p v-if="hint" class="empty-hint">{{ hint }}</p>
  </div>
</template>

<script setup>
/**
 * 通用空状态组件。
 *
 * 原先每个页面各写一套空态，出现了「插画偏左、文案居中」的错位
 * （插画是 display:block 的 SVG，不吃父级 text-align）。
 * 这里统一用 flex 纵向居中，插画/标题/说明/按钮共用同一条中轴。
 */
import EmptyIllustration from './EmptyIllustration.vue'

defineProps({
  illustration: { type: String, default: 'star' },
  size: { type: Number, default: 96 },
  title: { type: String, required: true },
  description: { type: String, default: '' },
  hint: { type: String, default: '' },
  primaryLabel: { type: String, default: '' },
  primaryTo: { type: String, default: '' },
  secondaryLabel: { type: String, default: '' },
  secondaryTo: { type: String, default: '' }
})

defineEmits(['primary', 'secondary'])
</script>

<style scoped>
.empty-state-block {
  display: flex;
  flex-direction: column;
  align-items: center;
  gap: 16px;
  padding: 64px 24px;
  text-align: center;
}

/* 插画与文案共用父级的中轴，避免 block 元素贴左 */
.empty-ill {
  margin-inline: auto;
}

.empty-title {
  margin: 0;
  font-size: 15px;
  font-weight: 600;
  color: var(--text-primary);
  line-height: 1.5;
}

.empty-desc {
  margin: -8px 0 0;
  max-width: 420px;
  font-size: 13px;
  line-height: 1.7;
  color: var(--text-muted);
}

.empty-actions {
  display: flex;
  align-items: center;
  justify-content: center;
  gap: 12px;
  flex-wrap: wrap;
  margin-top: 4px;
}

.empty-btn {
  display: inline-flex;
  align-items: center;
  justify-content: center;
  min-height: 40px;
  padding: 0 20px;
  border-radius: var(--radius-pill);
  font-size: 14px;
  font-weight: 600;
  text-decoration: none;
  border: 1px solid transparent;
  cursor: pointer;
  transition: background .12s, border-color .12s, color .12s;
}

.empty-btn-primary {
  background: var(--accent-primary);
  color: var(--on-accent);
}

.empty-btn-primary:hover {
  background: var(--accent-dark);
  color: var(--on-accent);
}

.empty-btn-secondary {
  background: var(--bg-card);
  border-color: var(--border-default);
  color: var(--text-primary);
}

.empty-btn-secondary:hover {
  background: var(--bg-hover);
  border-color: var(--border-hover);
  color: var(--text-primary);
}

.empty-hint {
  margin: 0;
  font-size: 13px;
  color: var(--text-muted);
}

.empty-hint a {
  color: var(--accent-primary);
  text-decoration: none;
}

.empty-hint a:hover {
  text-decoration: underline;
}
</style>
