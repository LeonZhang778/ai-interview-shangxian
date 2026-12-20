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
            {{ error }}
            <router-link to="/forgot-password">重置密码</router-link>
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

        <div class="form-divider">或</div>

        <button class="btn-guest" @click="handleGuest" :disabled="guestLoading">
          {{ guestLoading ? '进入中…' : '游客模式体验' }}
        </button>
      </div>
    </main>
  </div>
</template>

<script setup>
import { ref, onMounted } from 'vue'
import { useRouter, useRoute } from 'vue-router'
import { useAuthStore } from '../stores/auth'
import { login, guestLogin, refreshToken } from '../api/auth'
import { getProfile } from '../api/user'
import { getSiteInfo } from '../api/config'

const router = useRouter()
const route = useRoute()

// 登录成功后跳回被拦截的页面；无 redirect 参数时回工作台
function afterLoginTarget() {
  const target = route.query.redirect
  // 只接受站内相对路径，避免开放重定向
  if (typeof target === 'string' && target.startsWith('/') && !target.startsWith('//')) return target
  return '/dashboard'
}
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
    router.replace(afterLoginTarget())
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
          router.replace(afterLoginTarget())
          return
        } catch { await authStore.logout().catch(() => {}) }
      } else {
        await authStore.logout().catch(() => {})
      }
    }
    const data = await guestLogin()
    authStore.setAuth(data)
    router.replace(afterLoginTarget())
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
/* ============================================================
   登录页 —— 沿用全站暖纸色板（--bg 纸底 / --accent-primary 赭红）
   ============================================================ */
.auth-layout {
  display: flex;
  min-height: 100vh;
  background: var(--bg);
}

/* ---- 右侧表单 ---- */
.auth-form-area {
  display: flex;
  align-items: center;
  justify-content: center;
  flex: 1;
  padding: 60px 40px;
  background: var(--bg);
}

.auth-form-wrap {
  width: 100%;
  max-width: var(--container-form);
}

.form-title {
  font-family: "Noto Serif SC", "Songti SC", "STSong", serif;
  font-size: 30px;
  font-weight: 600;
  color: var(--text-primary);
  margin: 0 0 8px;
  letter-spacing: -0.01em;
}

.form-sub {
  font-size: 14px;
  color: var(--text-secondary);
  margin: 0 0 36px;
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
  font-size: 12px;
  font-weight: 600;
  color: var(--text-secondary);
  letter-spacing: 0.06em;
}

.field input {
  padding: 12px 14px;
  border: 1px solid var(--border-default);
  border-radius: 6px;
  background: var(--bg-input);
  color: var(--text-primary);
  font-size: 15px;
  outline: none;
  transition: border-color 0.2s, box-shadow 0.2s;
  width: 100%;
}

.field input::placeholder { color: var(--text-dim); }

.field input:focus {
  border-color: var(--accent-primary);
  box-shadow: 0 0 0 3px var(--accent-soft);
}

.form-error {
  font-size: 13px;
  color: var(--state-error);
  line-height: 1.5;
  background: var(--red-bg);
  border-left: 3px solid var(--state-error);
  padding: 8px 12px;
  border-radius: 4px;
}
.form-error a { color: var(--state-error); text-decoration: underline; }

.btn-submit {
  width: 100%;
  padding: 14px;
  background: var(--accent-primary);
  color: var(--on-accent);
  border: none;
  border-radius: 999px;
  font-size: 15px;
  font-weight: 600;
  cursor: pointer;
  transition: background 0.15s, transform 0.15s, box-shadow 0.15s;
  margin-top: 4px;
}
.btn-submit:hover:not(:disabled) {
  background: var(--accent-dark);
  transform: translateY(-1px);
  box-shadow: 0 4px 16px var(--accent-glow);
}
.btn-submit:active:not(:disabled) { transform: translateY(0); box-shadow: none; }
.btn-submit:disabled { opacity: 0.5; cursor: not-allowed; }

.form-footer {
  display: flex;
  gap: 20px;
  margin-top: 20px;
  font-size: 13px;
}
.form-footer a {
  color: var(--text-muted);
  text-decoration: none;
  transition: color 0.15s;
}
.form-footer a:hover { color: var(--accent-primary); }

.form-divider {
  display: flex;
  align-items: center;
  gap: 12px;
  margin: 24px 0;
  color: var(--text-dim);
  font-size: 12px;
}
.form-divider::before,
.form-divider::after {
  content: '';
  flex: 1;
  height: 1px;
  background: var(--border-default);
}

.btn-guest {
  width: 100%;
  padding: 12px;
  background: transparent;
  color: var(--text-secondary);
  border: 1px solid var(--border-default);
  border-radius: 999px;
  font-size: 14px;
  cursor: pointer;
  transition: background 0.15s, border-color 0.15s, color 0.15s;
}
.btn-guest:hover:not(:disabled) {
  background: var(--bg-hover);
  border-color: var(--border-hover);
  color: var(--text-primary);
}
.btn-guest:disabled { opacity: 0.5; cursor: not-allowed; }

/* ---- 响应式 ---- */
@media (max-width: 768px) {
  .auth-form-area { padding: 60px 24px; }
}

@media (prefers-reduced-motion: reduce) {
  .field input:focus,
  .btn-submit:hover:not(:disabled),
  .btn-guest:hover:not(:disabled) { transform: none; }
}
</style>
