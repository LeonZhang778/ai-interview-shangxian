<template>
  <div class="nf-page">
    <div class="nf-inner">
      <p class="nf-code" aria-hidden="true">404</p>
      <h1 class="nf-title">这个页面不存在</h1>
      <p class="nf-desc">
        链接可能已失效，或者地址输错了。你可以回到首页，或返回上一页继续。
      </p>
      <div class="nf-actions">
        <router-link to="/" class="nf-btn nf-btn--primary">返回首页</router-link>
        <button type="button" class="nf-btn nf-btn--ghost" @click="goBack">返回上一页</button>
      </div>
      <nav class="nf-links" aria-label="常用入口">
        <router-link to="/experiences">面经广场</router-link>
        <span aria-hidden="true">·</span>
        <router-link to="/learning-notes">学习笔记</router-link>
        <span aria-hidden="true">·</span>
        <router-link to="/announcements">公告中心</router-link>
      </nav>
    </div>
  </div>
</template>

<script setup>
import { useRouter } from 'vue-router'

const router = useRouter()

function goBack() {
  // 直接打开该地址时无浏览历史，退回首页
  if (window.history.length > 1) {
    router.back()
  } else {
    router.push('/')
  }
}
</script>

<style scoped>
.nf-page {
  min-height: 100vh;
  display: flex;
  align-items: center;
  justify-content: center;
  padding: 64px 20px;
  background: var(--bg);
  color: var(--text-primary);
}

.nf-inner {
  max-width: 460px;
  text-align: center;
}

.nf-code {
  margin: 0 0 8px;
  font-family: var(--serif);
  font-size: clamp(64px, 12vw, 104px);
  font-weight: 600;
  line-height: 1;
  letter-spacing: -.02em;
  color: var(--accent-primary);
  opacity: .28;
}

.nf-title {
  margin: 0 0 14px;
  font-family: var(--serif);
  font-size: clamp(22px, 3.4vw, 30px);
  font-weight: 600;
  line-height: 1.35;
}

.nf-desc {
  margin: 0 0 30px;
  font-size: 15px;
  line-height: 1.75;
  color: var(--text-muted);
}

.nf-actions {
  display: flex;
  gap: 12px;
  justify-content: center;
  flex-wrap: wrap;
  margin-bottom: 32px;
}

.nf-btn {
  display: inline-flex;
  align-items: center;
  justify-content: center;
  padding: 11px 22px;
  border-radius: var(--radius-pill);
  font-size: 14px;
  font-weight: 700;
  text-decoration: none;
  cursor: pointer;
  transition: background-color .18s, border-color .18s, color .18s;
}

.nf-btn--primary {
  background: var(--accent-primary);
  color: var(--on-accent);
  border: 1px solid var(--accent-primary);
}
.nf-btn--primary:hover { background: var(--accent-dark); border-color: var(--accent-dark); }

.nf-btn--ghost {
  background: transparent;
  color: var(--text-secondary);
  border: 1px solid var(--border-default);
  font-family: inherit;
}
.nf-btn--ghost:hover {
  border-color: var(--border-hover);
  background: var(--bg-hover);
}

.nf-links {
  display: flex;
  gap: 10px;
  justify-content: center;
  flex-wrap: wrap;
  padding-top: 24px;
  border-top: 1px solid var(--border-default);
  font-size: 13px;
  color: var(--text-muted);
}
.nf-links a { color: var(--text-muted); text-decoration: none; }
.nf-links a:hover { color: var(--accent-primary); }

.nf-btn:focus-visible,
.nf-links a:focus-visible {
  outline: 2px solid var(--accent-primary);
  outline-offset: 2px;
}

@media (max-width: 480px) {
  .nf-actions { flex-direction: column; }
  .nf-btn { width: 100%; }
}
</style>