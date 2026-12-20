<template>
  <svg
    class="ill"
    :width="size"
    :height="Math.round(size * 104 / 120)"
    viewBox="0 0 120 104"
    fill="none"
    xmlns="http://www.w3.org/2000/svg"
    aria-hidden="true"
  >
    <defs>
      <linearGradient id="ill-grad" x1="0" y1="0" x2="1" y2="1">
        <stop offset="0" style="stop-color: var(--accent-primary)" />
        <stop offset="1" style="stop-color: var(--accent-light)" />
      </linearGradient>
      <linearGradient id="ill-grad-soft" x1="0" y1="0" x2="0" y2="1">
        <stop offset="0" style="stop-color: var(--soft-info)" />
        <stop offset="1" stop-color="transparent" />
      </linearGradient>
    </defs>

    <!-- 通用底光 -->
    <ellipse cx="60" cy="88" rx="40" ry="8" fill="url(#ill-grad-soft)" />

    <!-- 铃铛：通知 -->
    <g v-if="type === 'bell'">
      <path d="M60 18 C 42 18 38 34 38 50 L 38 62 C 38 70 32 74 30 78 L 90 78 C 88 74 82 70 82 62 L 82 50 C 82 34 78 18 60 18 Z"
        fill="url(#ill-grad)" opacity="0.9" />
      <path d="M60 18 C 42 18 38 34 38 50 L 38 62 C 38 70 32 74 30 78 L 90 78 C 88 74 82 70 82 62 L 82 50 C 82 34 78 18 60 18 Z"
        stroke="var(--text-dim)" stroke-width="2.5" stroke-linejoin="round" fill="none" />
      <path d="M52 84 C 52 89 56 92 60 92 C 64 92 68 89 68 84" stroke="var(--text-dim)" stroke-width="2.5" stroke-linecap="round" fill="none" />
      <circle class="ill-float" cx="96" cy="26" r="4" fill="var(--accent-light)" />
      <path d="M22 34 Q 27 30 32 34" stroke="var(--text-dim)" stroke-width="2.5" stroke-linecap="round" fill="none" />
      <path d="M18 44 Q 26 39 34 44" stroke="var(--text-dim)" stroke-width="2.5" stroke-linecap="round" fill="none" opacity="0.6" />
    </g>

    <!-- 信封：公告/收件 -->
    <g v-else-if="type === 'inbox'">
      <rect x="26" y="34" width="68" height="46" rx="8" stroke="var(--text-dim)" stroke-width="2.5" fill="none" />
      <path d="M28 38 L 60 62 L 92 38" stroke="var(--text-dim)" stroke-width="2.5" stroke-linecap="round" stroke-linejoin="round" fill="none" />
      <g class="ill-float">
        <rect x="42" y="14" width="36" height="24" rx="5" fill="url(#ill-grad)" opacity="0.92" />
        <path d="M47 20 L 60 30 L 73 20" stroke="rgba(10,10,10,0.55)" stroke-width="2.2" stroke-linecap="round" fill="none" />
      </g>
      <circle cx="20" cy="52" r="3" fill="var(--accent-light)" opacity="0.8" />
    </g>

    <!-- 星星：收藏 -->
    <g v-else-if="type === 'star'">
      <path d="M60 22 L 69 46 L 94 48 L 74 64 L 81 88 L 60 74 L 39 88 L 46 64 L 26 48 L 51 46 Z"
        fill="url(#ill-grad)" opacity="0.92" stroke="var(--text-dim)" stroke-width="2.5" stroke-linejoin="round" />
      <path class="ill-float" d="M96 22 L 98.5 28 L 104.5 28.5 L 100 33 L 101.5 39 L 96 36 L 90.5 39 L 92 33 L 87.5 28.5 L 93.5 28 Z"
        fill="var(--accent-light)" opacity="0.85" />
      <path d="M20 30 L 22 34.5 L 26.5 35 L 23 38 L 24 42.5 L 20 40 L 16 42.5 L 17 38 L 13.5 35 L 18 34.5 Z"
        fill="var(--accent-light)" opacity="0.6" />
    </g>

    <!-- 报纸：面经 -->
    <g v-else-if="type === 'newspaper'">
      <rect x="24" y="26" width="60" height="54" rx="7" stroke="var(--text-dim)" stroke-width="2.5" fill="none" />
      <rect x="31" y="33" width="28" height="18" rx="4" fill="url(#ill-grad)" opacity="0.9" />
      <path d="M64 36 L 77 36" stroke="var(--text-dim)" stroke-width="2.5" stroke-linecap="round" />
      <path d="M64 44 L 77 44" stroke="var(--text-dim)" stroke-width="2.5" stroke-linecap="round" opacity="0.6" />
      <path d="M31 58 L 77 58" stroke="var(--text-dim)" stroke-width="2.5" stroke-linecap="round" opacity="0.7" />
      <path d="M31 66 L 66 66" stroke="var(--text-dim)" stroke-width="2.5" stroke-linecap="round" opacity="0.45" />
      <path class="ill-float" d="M88 20 L 92 20 L 92 16" stroke="var(--accent-light)" stroke-width="2.5" stroke-linecap="round" fill="none" opacity="0.9" />
    </g>

    <!-- 笔记本：笔记 -->
    <g v-else-if="type === 'notebook'">
      <rect x="30" y="22" width="48" height="60" rx="7" fill="url(#ill-grad)" opacity="0.18" />
      <rect x="30" y="22" width="48" height="60" rx="7" stroke="var(--text-dim)" stroke-width="2.5" fill="none" />
      <path d="M42 22 L 42 82" stroke="var(--accent-primary)" stroke-width="2.5" opacity="0.7" />
      <path d="M50 40 L 70 40" stroke="var(--text-dim)" stroke-width="2.5" stroke-linecap="round" opacity="0.7" />
      <path d="M50 50 L 70 50" stroke="var(--text-dim)" stroke-width="2.5" stroke-linecap="round" opacity="0.5" />
      <path d="M50 60 L 64 60" stroke="var(--text-dim)" stroke-width="2.5" stroke-linecap="round" opacity="0.35" />
      <g class="ill-float">
        <rect x="74" y="26" width="30" height="10" rx="5" transform="rotate(38 74 26)" fill="url(#ill-grad)" opacity="0.92" />
        <path d="M100 48 L 106 42" stroke="var(--text-dim)" stroke-width="2.5" stroke-linecap="round" />
      </g>
    </g>

    <!-- 层叠卡片：闪卡 -->
    <g v-else-if="type === 'cards'">
      <rect x="30" y="34" width="46" height="30" rx="6" transform="rotate(-8 30 34)" stroke="var(--text-dim)" stroke-width="2.5" fill="none" opacity="0.55" />
      <rect x="34" y="40" width="46" height="30" rx="6" transform="rotate(-4 34 40)" stroke="var(--text-dim)" stroke-width="2.5" fill="none" opacity="0.8" />
      <rect x="38" y="46" width="46" height="30" rx="6" fill="url(#ill-grad)" opacity="0.92" />
      <path d="M50 61 L 56 67 L 70 55" stroke="rgba(10,10,10,0.6)" stroke-width="3" stroke-linecap="round" stroke-linejoin="round" fill="none" />
      <circle class="ill-float" cx="94" cy="30" r="4" fill="var(--accent-light)" opacity="0.85" />
    </g>

    <!-- 柱状+曲线：分析 -->
    <g v-else-if="type === 'chart'">
      <rect x="28" y="52" width="14" height="30" rx="4" fill="var(--accent-primary)" opacity="0.45" />
      <rect x="50" y="40" width="14" height="42" rx="4" fill="var(--accent-primary)" opacity="0.65" />
      <rect x="72" y="28" width="14" height="54" rx="4" fill="url(#ill-grad)" opacity="0.92" />
      <path class="ill-float" d="M24 38 C 40 30 56 34 72 20" stroke="var(--accent-light)" stroke-width="2.5" stroke-linecap="round" fill="none" />
      <path d="M66 20 L 74 18 L 76 26" stroke="var(--accent-light)" stroke-width="2.5" stroke-linecap="round" stroke-linejoin="round" fill="none" />
      <path d="M24 88 L 96 88" stroke="var(--text-dim)" stroke-width="2.5" stroke-linecap="round" opacity="0.5" />
    </g>

    <!-- 放大镜：搜索无结果 -->
    <g v-else-if="type === 'search'">
      <circle cx="54" cy="44" r="26" stroke="var(--text-dim)" stroke-width="2.5" fill="none" />
      <circle cx="54" cy="44" r="20" fill="url(#ill-grad-soft)" />
      <path d="M73 63 L 90 80" stroke="url(#ill-grad)" stroke-width="6" stroke-linecap="round" />
      <circle class="ill-float" cx="47" cy="40" r="3" fill="var(--accent-light)" opacity="0.8" />
      <circle cx="60" cy="52" r="2" fill="var(--accent-light)" opacity="0.5" />
      <path d="M22 22 Q 26 18 30 22" stroke="var(--text-dim)" stroke-width="2.5" stroke-linecap="round" fill="none" opacity="0.6" />
    </g>

    <!-- 气泡：反馈/消息 -->
    <g v-else-if="type === 'message'">
      <path d="M28 30 H 92 A 8 8 0 0 1 100 38 V 62 A 8 8 0 0 1 92 70 H 58 L 42 84 V 70 H 28 A 8 8 0 0 1 20 62 V 38 A 8 8 0 0 1 28 30 Z"
        fill="url(#ill-grad)" opacity="0.9" />
      <path d="M28 30 H 92 A 8 8 0 0 1 100 38 V 62 A 8 8 0 0 1 92 70 H 58 L 42 84 V 70 H 28 A 8 8 0 0 1 20 62 V 38 A 8 8 0 0 1 28 30 Z"
        stroke="var(--text-dim)" stroke-width="2.5" stroke-linejoin="round" fill="none" />
      <circle cx="42" cy="50" r="3.5" fill="rgba(10,10,10,0.55)" />
      <circle cx="56" cy="50" r="3.5" fill="rgba(10,10,10,0.55)" />
      <circle cx="70" cy="50" r="3.5" fill="rgba(10,10,10,0.55)" />
      <path class="ill-float" d="M18 22 Q 23 16 28 22" stroke="var(--text-dim)" stroke-width="2.5" stroke-linecap="round" fill="none" opacity="0.7" />
    </g>

    <!-- 画笔：创作 -->
    <g v-else-if="type === 'brush'">
      <rect x="24" y="24" width="72" height="56" rx="8" stroke="var(--text-dim)" stroke-width="2.5" fill="none" />
      <path d="M34 64 C 44 56 50 60 58 52 C 66 44 74 48 86 40" stroke="var(--accent-light)" stroke-width="3.5" stroke-linecap="round" fill="none" />
      <circle cx="34" cy="64" r="3.5" fill="var(--accent-light)" />
      <g class="ill-float">
        <path d="M80 20 L 92 32" stroke="var(--accent-primary)" stroke-width="6" stroke-linecap="round" />
        <path d="M77 25 L 89 37" stroke="var(--accent-light)" stroke-width="2.5" stroke-linecap="round" opacity="0.7" />
        <circle cx="42" cy="38" r="4" fill="var(--accent-light)" opacity="0.85" />
      </g>
    </g>
  </svg>
</template>

<script setup>
// 空状态插画：8+ 母题，线条语言与 BaseIcon 一致（2.5px 圆角线条 + 渐变主元素）
// 渐变与底光复用主题令牌（--accent-primary/--accent-light/--soft-info），深浅主题自适应
defineProps({
  type: { type: String, required: true }, // bell inbox star newspaper notebook cards chart search message brush
  size: { type: Number, default: 88 },
})
</script>

<style scoped>
.ill {
  display: block;
  /* display:block 的元素不吃父级的 text-align:center，
     必须自己居中，否则会贴在容器左内边距处（插画偏左的根因）。 */
  margin-left: auto;
  margin-right: auto;
  color: var(--text-dim);
}
.ill-float {
  animation: ill-float 3.2s ease-in-out infinite alternate;
}
@keyframes ill-float {
  from { transform: translateY(0); }
  to   { transform: translateY(-4px); }
}
@media (prefers-reduced-motion: reduce) {
  .ill-float { animation: none; }
}
</style>
