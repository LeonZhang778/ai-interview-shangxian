<template>
  <button
    type="button"
    class="theme-toggle"
    role="switch"
    :aria-checked="theme === 'dark'"
    :aria-label="theme === 'dark' ? '切换浅色模式' : '切换深色模式'"
    :title="theme === 'dark' ? '切换浅色模式' : '切换深色模式'"
    @click="toggleTheme"
  >
    <span class="toggle-track">
      <span class="toggle-icon" :class="{ active: theme === 'light' }" aria-hidden="true">
        <BaseIcon name="sun" :size="14" />
      </span>
      <span class="toggle-icon" :class="{ active: theme === 'dark' }" aria-hidden="true">
        <BaseIcon name="moon" :size="14" />
      </span>
      <span class="toggle-thumb" :class="{ dark: theme === 'dark' }" aria-hidden="true"></span>
    </span>
  </button>
</template>

<script setup>
import BaseIcon from './BaseIcon.vue'
import { useTheme } from '../composables/useTheme'

const { theme, toggleTheme } = useTheme()
</script>

<style scoped>
.theme-toggle {
  background: none;
  border: none;
  padding: 4px;
  cursor: pointer;
  display: flex;
  align-items: center;
  border-radius: var(--radius-pill);
}

.toggle-track {
  position: relative;
  width: 52px;
  height: 28px;
  border-radius: var(--radius-pill);
  background: var(--bg-hover);
  border: 1px solid var(--border-default);
  display: flex;
  align-items: center;
  justify-content: space-between;
  padding: 0 7px;
  box-sizing: border-box;
  transition: background-color 0.2s ease, border-color 0.2s ease;
}

/* 图标：默认是弱化的 muted，激活时用 currentColor 变深 */
.toggle-icon {
  position: relative;
  z-index: 1;
  display: flex;
  align-items: center;
  justify-content: center;
  color: var(--text-muted);
  transition: color 0.2s ease, opacity 0.2s ease;
  opacity: 0.75;
}
.toggle-icon.active {
  color: var(--text-primary);
  opacity: 1;
}

/* 滑块：浅色停在左侧太阳，深色滑到右侧月亮 —— 始终与激活图标同侧。
   底色用中性 --bg-card 而非强调色：图标浮在滑块之上，
   中性底能同时满足两主题下图标 ≥4.5:1 的对比度（强调色底会掉到 2:1）。 */
.toggle-thumb {
  position: absolute;
  top: 2px;
  left: 2px;
  width: 22px;
  height: 22px;
  border-radius: 50%;
  background: var(--bg-card);
  border: 1px solid var(--border-default);
  box-shadow: var(--shadow-sm);
  box-sizing: border-box;
  transform: translateX(0);
  transition: transform 0.24s cubic-bezier(0.4, 0, 0.2, 1);
}
.toggle-thumb.dark {
  transform: translateX(24px);
}

.theme-toggle:focus-visible .toggle-track {
  outline: 2px solid var(--accent-primary);
  outline-offset: 2px;
}

@media (prefers-reduced-motion: reduce) {
  .toggle-track,
  .toggle-icon,
  .toggle-thumb { transition: none; }
}
</style>