<template>
  <div class="auth-layout">
    <main class="auth-form-area">
      <div class="auth-form-wrap">
        <h1 class="form-title">欢迎回来</h1>
        <p class="form-sub">登录继续练习</p>

        <form @submit.prevent="handleLogin" class="auth-form">
          <div class="field">
            <label for="email">邮箱</label>
            <input id="email" v-model="email" type="email" placeholder="your@email.com" autocomplete="email" required />
          </div>
          <div class="field">
            <label for="password">密码</label>
            <input id="password" v-model="password" type="password" placeholder="输入密码" autocomplete="current-password" required />
          </div>

          <div v-if="error" class="form-error" role="alert">
            {{ error }}，若确认无误请
            <a href="mailto:1448203623@qq.com">反馈</a>
          </div>

          <button type="submit" class="btn-submit" :disabled="loading">
            {{ loading ? '登录中…' : '登录' }}
          </button>
        </form>

        <div class="form-footer">
          <router-link to="/forgot-password">忘记密码</router-link>
          <router-link v-if="registerEnabled" to="/register">注册账号</router-link>
          <router-link v-else to="/waiting-list">加入候选名单</router-link>
        </div>

        <div class="form-divider"><span>或</span></div>

        <button class="btn-guest" @click="handleGuest" :disabled="guestLoading">
          {{ guestLoading ? '进入中…' : '游客模式体验' }}
        </button>
      </div>
    </main>
  </div>
</template>

<script setup>
import { ref, onMounted } from 'vue'
import { useRouter } from 'vue-router'
import { useAuthStore } from '../stores/auth'
import { login, guestLogin, refreshToken } from '../api/auth'
import { getProfile } from '../api/user'
import { getSiteInfo } from '../api/config'

const router = useRouter()
const authStore = useAuthStore()
const email = ref('')
const password = ref('')
const error = ref('')
const loading = ref(false)
const guestLoading = ref(false)
const registerEnabled = ref(true)

async function handleLogin() {
  error.value = ''
  loading.value = true
  try {
    const data = await login(email.value, password.value)
    authStore.setAuth(data)
    try { const profile = await getProfile(); authStore.setUserInfo(profile) } catch {}
    router.push('/dashboard')
  } catch (e) {
    error.value = e.message
  } finally {
    loading.value = false
  }
}

async function handleGuest() {
  guestLoading.value = true
  try {
    if (authStore.isLoggedIn && authStore.isGuest) {
      if (authStore.refreshToken) {
        try {
          const r = await refreshToken(authStore.refreshToken)
          authStore.updateToken(r.access_token)
          router.push('/dashboard')
          return
        } catch { await authStore.logout().catch(() => {}) }
      } else {
        await authStore.logout().catch(() => {})
      }
    }
    const data = await guestLogin()
    authStore.setAuth(data)
    router.push('/dashboard')
  } catch (e) {
    error.value = e.message
  } finally {
    guestLoading.value = false
  }
}

onMounted(async () => {
  try {
    const info = await getSiteInfo()
    registerEnabled.value = info.register_enabled !== false
  } catch {}
})
</script>

<style scoped>
@import url('https://fonts.googleapis.com/css2?family=Noto+Serif+SC:wght@700&display=swap');

/* ============================================================
   局部变量 — 深色模式（默认）
   ============================================================ */
.auth-layout {
  --auth-brand-bg: #131620;
  --auth-brand-border: #252836;
  --auth-title: #E8E4DC;
  --auth-subtitle: #C8C0B4;
  --auth-muted: #9A9080;
  --auth-form-bg: #0D0F14;
  --auth-input-bg: #141620;
  --auth-input-border: #2A2D3A;
  --auth-input-text: #E8E4DC;
  --auth-input-placeholder: #3E3E50;
  --auth-form-text: #E8E4DC;
  --auth-form-sub: #7A7268;
  --auth-link: #9A9080;
  --auth-divider: #252836;

  display: flex;
  min-height: 100vh;
  background: var(--auth-form-bg);
}

/* 浅色主题覆盖 */
:root[data-theme="light"] .auth-layout {
  --auth-brand-bg: #1C1612;
  --auth-brand-border: #2A2520;
  --auth-title: #F0EDE8;
  --auth-subtitle: #C8B89A;
  --auth-muted: #8A7868;
  --auth-form-bg: #F5F3EE;
  --auth-input-bg: #FFFFFF;
  --auth-input-border: #DDD9D2;
  --auth-input-text: #1C1612;
  --auth-input-placeholder: #B0AAA4;
  --auth-form-text: #1C1612;
  --auth-form-sub: #7A6E64;
  --auth-link: #8A8480;
  --auth-divider: #DDD9D2;
}

/* ---- 左侧品牌 ---- */
.auth-brand {
  background: var(--auth-brand-bg);
  border-right: 1px solid var(--auth-brand-border);
  display: flex;
  align-items: center;
  padding: 60px 48px;
  position: relative;
  overflow: hidden;
}

/* 右下角装饰圆圈 */
.auth-brand::after {
  content: '';
  position: absolute;
  right: -60px;
  bottom: -60px;
  width: 200px;
  height: 200px;
  border-radius: 50%;
  border: 1px solid var(--auth-brand-border);
  opacity: 0.6;
}

.brand-inner {
  max-width: 280px;
  position: relative;
  z-index: 1;
}

/* 顶部小标签 */
.brand-name {
  display: inline-block;
  font-size: 11px;
  font-weight: 600;
  color: #C8902A;
  letter-spacing: 0.16em;
  margin: 0 0 28px;
  font-family: Inter, sans-serif;
  text-transform: uppercase;
  padding: 4px 10px;
  border: 1px solid rgba(200, 144, 42, 0.3);
  border-radius: 3px;
}

/* 主标题：最亮，衬线体 */
.brand-tagline {
  font-family: 'Noto Serif SC', 'Songti SC', serif;
  font-size: 44px;
  font-weight: 700;
  line-height: 1.12;
  color: var(--auth-title);
  margin: 0 0 24px;
  letter-spacing: -0.025em;
}

/* 分割线 */
.brand-divider {
  width: 32px;
  height: 2px;
  background: #C8902A;
  margin: 0 0 28px;
}

.brand-points {
  list-style: none;
  display: grid;
  gap: 16px;
  padding: 0;
}

.brand-points li {
  font-size: 13px;
  color: var(--auth-subtitle);
  line-height: 1.6;
  padding-left: 16px;
  position: relative;
  font-family: Inter, sans-serif;
}

.brand-points li::before {
  content: '';
  position: absolute;
  left: 0;
  top: 9px;
  width: 6px;
  height: 1px;
  background: #C8902A;
}

/* ---- 右侧表单 ---- */
.auth-form-area {
  display: flex;
  align-items: center;
  justify-content: center;
  flex: 1;
  padding: 60px 40px;
  background: var(--auth-form-bg);
}

.auth-form-wrap {
  width: 100%;
  max-width: 340px;
}

.form-title {
  font-family: 'Noto Serif SC', 'Songti SC', serif;
  font-size: 30px;
  font-weight: 700;
  color: var(--auth-form-text);
  margin: 0 0 8px;
  letter-spacing: -0.02em;
}

.form-sub {
  font-size: 14px;
  color: var(--auth-form-sub);
  margin: 0 0 36px;
  font-family: Inter, sans-serif;
}

.auth-form {
  display: grid;
  gap: 20px;
}

.field {
  display: grid;
  gap: 7px;
}

.field label {
  font-size: 11px;
  font-weight: 600;
  color: var(--auth-muted);
  letter-spacing: 0.08em;
  font-family: Inter, sans-serif;
  text-transform: uppercase;
}

.field input {
  padding: 12px 14px;
  border: 1px solid var(--auth-input-border);
  border-radius: 6px;
  background: var(--auth-input-bg);
  color: var(--auth-input-text);
  font-size: 15px;
  outline: none;
  transition: border-color 0.2s, box-shadow 0.2s, transform 0.15s;
  width: 100%;
  font-family: Inter, sans-serif;
}

.field input::placeholder { color: var(--auth-input-placeholder); }

.field input:focus {
  border-color: #C8902A;
  box-shadow: 0 0 0 3px rgba(200, 144, 42, 0.14);
  transform: translateY(-1px);
}

.form-error {
  font-size: 13px;
  color: #E07A5A;
  line-height: 1.5;
  font-family: Inter, sans-serif;
}
.form-error a { color: #E07A5A; text-decoration: underline; }

.btn-submit {
  width: 100%;
  padding: 14px;
  background: #C8902A;
  color: #FFFFFF;
  border: none;
  border-radius: 6px;
  font-size: 15px;
  font-weight: 600;
  cursor: pointer;
  transition: background 0.15s, transform 0.15s, box-shadow 0.15s;
  margin-top: 4px;
  font-family: Inter, sans-serif;
}
.btn-submit:hover:not(:disabled) {
  background: #B07A20;
  transform: translateY(-1px);
  box-shadow: 0 4px 16px rgba(200, 144, 42, 0.3);
}
.btn-submit:active:not(:disabled) { transform: translateY(0); box-shadow: none; }
.btn-submit:disabled { opacity: 0.5; cursor: not-allowed; }

.form-footer {
  display: flex;
  gap: 20px;
  margin-top: 20px;
  font-size: 13px;
  font-family: Inter, sans-serif;
}
.form-footer a {
  color: var(--auth-link);
  text-decoration: none;
  transition: color 0.15s;
}
.form-footer a:hover { color: var(--auth-form-text); }

.form-divider {
  display: flex;
  align-items: center;
  gap: 12px;
  margin: 24px 0;
  color: var(--auth-muted);
  font-size: 12px;
  font-family: Inter, sans-serif;
}
.form-divider::before,
.form-divider::after {
  content: '';
  flex: 1;
  height: 1px;
  background: var(--auth-divider);
}

.btn-guest {
  width: 100%;
  padding: 12px;
  background: transparent;
  color: var(--auth-link);
  border: 1px solid var(--auth-input-border);
  border-radius: 6px;
  font-size: 14px;
  cursor: pointer;
  transition: background 0.15s, border-color 0.15s, color 0.15s, transform 0.15s;
  font-family: Inter, sans-serif;
}
.btn-guest:hover:not(:disabled) {
  background: var(--auth-input-bg);
  border-color: var(--auth-brand-border);
  color: var(--auth-form-text);
  transform: translateY(-1px);
}
.btn-guest:active:not(:disabled) { transform: translateY(0); }
.btn-guest:disabled { opacity: 0.5; cursor: not-allowed; }

/* ---- 响应式 ---- */
@media (max-width: 768px) {
  .auth-layout { grid-template-columns: 1fr; }
  .auth-brand { display: none; }
  .auth-form-area { padding: 60px 24px; }
}

@media (prefers-reduced-motion: reduce) {
  .field input:focus,
  .btn-submit:hover:not(:disabled),
  .btn-guest:hover:not(:disabled) { transform: none; }
}
</style>
