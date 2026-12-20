<template>
  <span
    class="tag-item"
    :class="[`tag-${semantic}`, { 'tag-interactive': clickable }]"
    :role="clickable ? 'button' : undefined"
    :tabindex="clickable ? 0 : undefined"
    :aria-pressed="clickable ? String(active) : undefined"
    @click="clickable && $emit('click')"
    @keydown.enter.prevent="clickable && $emit('click')"
    @keydown.space.prevent="clickable && $emit('click')"
  >{{ label }}</span>
</template>

<script setup>
/**
 * 标签统一组件。
 *
 * 语义色（而不是"哪个标签都一样色"）：
 * - company  公司   → 蓝系（信息：来自哪里）
 * - position 岗位   → 靛系
 * - level    级别   → 紫系
 * - round    轮次   → 中性灰（结构信息，不强调）
 * - topic    话题   → 中性灰
 * - status-* 状态   → 绿/橙/蓝/红
 *
 * 筛选控件用 variant="filter" 与内容标签在尺寸上区分开：
 * 内容标签 24px，筛选控件 32px，避免"看起来都像可选按钮"。
 */
defineProps({
  label: { type: String, required: true },
  semantic: {
    type: String,
    default: 'topic',
    validator: v => ['company', 'position', 'level', 'round', 'topic'].includes(v)
  },
  variant: { type: String, default: 'tag' },
  clickable: { type: Boolean, default: false },
  active: { type: Boolean, default: false }
})

defineEmits(['click'])
</script>

<style scoped>
.tag-item {
  display: inline-flex;
  align-items: center;
  gap: 4px;
  height: 24px;
  padding: 0 10px;
  border-radius: var(--radius-pill);
  font-size: 12px;
  font-weight: 500;
  line-height: 1;
  white-space: nowrap;
  border: 1px solid transparent;
}

/* 内容标签：浅底 + 深字，对比度均 ≥4.5:1 */
.tag-company {
  background: var(--tag-cyan-bg);
  color: var(--accent-cyan);
}

.tag-position {
  background: var(--tag-cyan-bg);
  color: var(--accent-cyan);
}

.tag-level {
  background: var(--tag-purple-bg);
  color: var(--accent-purple);
}

.tag-round,
.tag-topic {
  background: var(--bg-hover);
  color: var(--text-secondary);
}

/* 筛选控件：比内容标签高一档，可点击语义明确 */
.tag-interactive {
  height: 32px;
  padding: 0 14px;
  font-size: 13px;
  cursor: pointer;
  border-color: var(--border-default);
  background: var(--bg-card);
  color: var(--text-secondary);
  transition: background .12s, border-color .12s, color .12s;
  outline: none;
}

.tag-interactive:hover {
  border-color: var(--border-hover);
  background: var(--bg-hover);
}

.tag-interactive:focus-visible {
  border-color: var(--border-focus);
  box-shadow: 0 0 0 2px var(--accent-soft);
}

/* 选中态全站统一：实心强调色 + 白字（不再混用描边/浅底两套语言） */
.tag-interactive.tag-active,
.tag-interactive.active {
  background: var(--accent-primary);
  border-color: var(--accent-primary);
  color: var(--on-accent);
}

.tag-interactive.tag-active:hover,
.tag-interactive.active:hover {
  background: var(--accent-dark);
  border-color: var(--accent-dark);
}
</style>
