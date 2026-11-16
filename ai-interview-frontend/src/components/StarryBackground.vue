<template>
  <div class="star-bg" aria-hidden="true">
    <div class="aurora aurora-1"></div>
    <div class="aurora aurora-2"></div>
    <div class="stars stars-1"></div>
    <div class="stars stars-2"></div>
  </div>
</template>

<script setup>
// 纯 CSS 氛围层：极光光斑 + 双层星点，整体透明度由 --star-opacity 控制
// 浅色主题 --star-opacity: 0，自动隐形
</script>

<style scoped>
.star-bg {
  position: fixed;
  inset: 0;
  z-index: -1;
  pointer-events: none;
  overflow: hidden;
  opacity: var(--star-opacity, 0);
}

/* 极光双光斑：左上蓝、右下紫，极低透明度，缓慢漂移 */
.aurora {
  position: absolute;
  border-radius: 50%;
  filter: blur(90px);
}
.aurora-1 {
  width: 56vw;
  height: 42vh;
  left: -12vw;
  top: -14vh;
  background: radial-gradient(closest-side, rgba(126, 162, 255, 0.16), transparent 72%);
  animation: drift-1 26s ease-in-out infinite alternate;
}
.aurora-2 {
  width: 48vw;
  height: 38vh;
  right: -14vw;
  bottom: -12vh;
  background: radial-gradient(closest-side, rgba(167, 139, 250, 0.10), transparent 72%);
  animation: drift-2 32s ease-in-out infinite alternate;
}
@keyframes drift-1 {
  from { transform: translate3d(0, 0, 0) scale(1); }
  to   { transform: translate3d(6vw, 3vh, 0) scale(1.12); }
}
@keyframes drift-2 {
  from { transform: translate3d(0, 0, 0) scale(1.05); }
  to   { transform: translate3d(-5vw, -2vh, 0) scale(1); }
}

/* 星点：单元素 box-shadow 群，两层交错闪烁 */
.stars,
.stars::after {
  position: absolute;
  inset: 0;
}
.stars-1 {
  width: 1px;
  height: 1px;
  background: transparent;
  box-shadow:
    4vw 8vh 0 0 rgba(237, 237, 237, 0.85),
    12vw 22vh 0 0 rgba(237, 237, 237, 0.6),
    21vw 6vh 0 0 rgba(237, 237, 237, 0.75),
    28vw 31vh 0 1px rgba(183, 200, 254, 0.7),
    35vw 12vh 0 0 rgba(237, 237, 237, 0.55),
    44vw 26vh 0 0 rgba(237, 237, 237, 0.8),
    52vw 9vh 0 1px rgba(183, 200, 254, 0.6),
    61vw 18vh 0 0 rgba(237, 237, 237, 0.65),
    68vw 34vh 0 0 rgba(237, 237, 237, 0.8),
    76vw 14vh 0 1px rgba(183, 200, 254, 0.55),
    83vw 40vh 0 0 rgba(237, 237, 237, 0.7),
    91vw 24vh 0 0 rgba(237, 237, 237, 0.6),
    9vw 48vh 0 0 rgba(237, 237, 237, 0.55),
    18vw 62vh 0 1px rgba(183, 200, 254, 0.5),
    31vw 55vh 0 0 rgba(237, 237, 237, 0.75),
    47vw 68vh 0 0 rgba(237, 237, 237, 0.5),
    57vw 59vh 0 1px rgba(183, 200, 254, 0.6),
    72vw 74vh 0 0 rgba(237, 237, 237, 0.65),
    86vw 66vh 0 0 rgba(237, 237, 237, 0.55),
    95vw 52vh 0 1px rgba(183, 200, 254, 0.5);
  animation: twinkle-1 5s ease-in-out infinite alternate;
}
.stars-2 {
  width: 2px;
  height: 2px;
  background: transparent;
  box-shadow:
    7vw 16vh 0 0 rgba(237, 237, 237, 0.9),
    16vw 42vh 0 0 rgba(183, 200, 254, 0.8),
    25vw 78vh 0 0 rgba(237, 237, 237, 0.7),
    38vw 88vh 0 0 rgba(183, 200, 254, 0.6),
    49vw 44vh 0 0 rgba(237, 237, 237, 0.85),
    58vw 82vh 0 0 rgba(237, 237, 237, 0.6),
    65vw 28vh 0 0 rgba(183, 200, 254, 0.7),
    79vw 58vh 0 0 rgba(237, 237, 237, 0.8),
    88vw 86vh 0 0 rgba(237, 237, 237, 0.65),
    97vw 10vh 0 0 rgba(183, 200, 254, 0.75);
  animation: twinkle-2 7s ease-in-out infinite alternate;
}
.stars-2::after {
  content: "";
  width: 2px;
  height: 2px;
  background: transparent;
  box-shadow:
    11vw 33vh 0 0 rgba(237, 237, 237, 0.7),
    40vw 5vh 0 0 rgba(183, 200, 254, 0.8),
    54vw 37vh 0 0 rgba(237, 237, 237, 0.6),
    74vw 6vh 0 0 rgba(237, 237, 237, 0.75),
    93vw 38vh 0 0 rgba(183, 200, 254, 0.6);
  animation: twinkle-1 9s ease-in-out infinite alternate-reverse;
}
@keyframes twinkle-1 {
  from { opacity: 0.55; }
  to   { opacity: 1; }
}
@keyframes twinkle-2 {
  from { opacity: 1; }
  to   { opacity: 0.4; }
}

@media (prefers-reduced-motion: reduce) {
  .aurora, .stars-1, .stars-2, .stars-2::after {
    animation: none;
  }
}
</style>
