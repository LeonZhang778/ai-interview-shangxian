<template>
  <svg
    class="motif"
    :width="size"
    :height="Math.round(size * 240 / 320)"
    viewBox="0 0 320 240"
    fill="none"
    xmlns="http://www.w3.org/2000/svg"
    aria-hidden="true"
  >
    <defs>
      <linearGradient id="bm-grad" x1="0" y1="0" x2="1" y2="1">
        <stop offset="0" style="stop-color: var(--accent-primary)" />
        <stop offset="1" style="stop-color: var(--accent-light)" />
      </linearGradient>
      <linearGradient id="bm-grad-soft" x1="0" y1="0" x2="0" y2="1">
        <stop offset="0" style="stop-color: var(--soft-info)" />
        <stop offset="1" stop-color="transparent" />
      </linearGradient>
      <radialGradient id="bm-glow" cx="0.5" cy="0.5" r="0.5">
        <stop offset="0" style="stop-color: var(--accent-primary)" stop-opacity="0.16" />
        <stop offset="1" style="stop-color: var(--accent-primary)" stop-opacity="0" />
      </radialGradient>
    </defs>

    <!-- 背景光晕 -->
    <ellipse cx="160" cy="120" rx="150" ry="110" fill="url(#bm-glow)" />

    <!-- 大对话气泡轮廓 -->
    <path d="M96 58 H 208 A 24 24 0 0 1 232 82 V 130 A 24 24 0 0 1 208 154 H 152 L 118 184 V 154 H 96 A 24 24 0 0 1 72 130 V 82 A 24 24 0 0 1 96 58 Z"
      stroke="url(#bm-grad)" stroke-width="3" stroke-linejoin="round" fill="none" opacity="0.9" />
    <circle cx="122" cy="106" r="6" fill="var(--accent-primary)" opacity="0.85" />
    <circle cx="152" cy="106" r="6" fill="var(--accent-light)" opacity="0.65" />
    <circle cx="182" cy="106" r="6" fill="var(--accent-light)" opacity="0.4" />

    <!-- 穿过气泡的上升评分曲线 -->
    <path class="bm-line" d="M44 178 C 92 168 118 150 152 138 C 190 124 216 106 258 74"
      stroke="url(#bm-grad)" stroke-width="3.5" stroke-linecap="round" fill="none" />
    <path d="M246 72 L 260 72 L 258 86" stroke="var(--accent-light)" stroke-width="3" stroke-linecap="round" stroke-linejoin="round" fill="none" />
    <!-- 曲线节点 -->
    <circle cx="44" cy="178" r="5" fill="var(--accent-primary)" opacity="0.9" />
    <circle cx="152" cy="138" r="4" fill="var(--accent-light)" opacity="0.7" />
    <circle cx="258" cy="74" r="5" fill="var(--accent-light)" />

    <!-- 漂浮点缀 -->
    <g class="bm-float">
      <path d="M276 44 L 279 52 L 287 55 L 279 58 L 276 66 L 273 58 L 265 55 L 273 52 Z" fill="var(--accent-light)" opacity="0.85" />
    </g>
    <circle cx="52" cy="70" r="4" fill="var(--accent-light)" opacity="0.5" />
    <path d="M236 196 Q 242 190 248 196" stroke="var(--text-dim)" stroke-width="2.5" stroke-linecap="round" fill="none" opacity="0.6" />
    <path d="M228 206 Q 238 198 248 206" stroke="var(--text-dim)" stroke-width="2.5" stroke-linecap="round" fill="none" opacity="0.4" />
  </svg>
</template>

<script setup>
// 品牌图形母题：对话气泡 × 上升评分曲线，用于登录/注册侧视觉与品牌位
defineProps({
  size: { type: Number, default: 320 },
})
</script>

<style scoped>
.motif { display: block; }
.bm-float { animation: bm-float 3.6s ease-in-out infinite alternate; }
@keyframes bm-float {
  from { transform: translateY(0); }
  to   { transform: translateY(-5px); }
}
@media (prefers-reduced-motion: reduce) {
  .bm-float { animation: none; }
}
</style>
