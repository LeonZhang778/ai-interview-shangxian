<template>
  <div class="auth-layout">
    <main class="auth-form-area">
      <div class="auth-form-wrap">
        <h1 class="form-title">创建账号</h1>
        <p class="form-sub">注册后永久保存面试记录</p>

        <!-- 注册关闭 -->
        <div v-if="!regCheckLoading && !registerEnabled" class="reg-closed">
          <p>注册暂时关闭，可加入候选名单等待体验资格。</p>
          <router-link to="/waiting-list" class="btn-submit" style="display:block;text-align:center;text-decoration:none;margin-bottom:12px">加入候选名单</router-link>
          <router-link to="/login" class="back-link">已有账号，去登录</router-link>
        </div>

        <form v-if="registerEnabled" @submit.prevent="handleRegister" class="auth-form">
          <div class="field">
            <label for="full_name">姓名</label>
            <input
              id="full_name"
              v-model="form.full_name"
              placeholder="如：张三"
              autocomplete="name"
              required
            />
          </div>

          <div class="field">
            <label for="email">邮箱</label>
            <div class="email-row">
              <input id="email" v-model="form.email" type="email" placeholder="your@email.com" autocomplete="email" required />
              <button type="button" class="btn-code" :disabled="sendCooldown > 0 || sendingCode" @click="handleSendCode">
                {{ sendCooldown > 0 ? sendCooldown + 's' : sendingCode ? '发送中…' : '发送验证码' }}
              </button>
            </div>
          </div>

          <div class="field">
            <label for="code">验证码</label>
            <input id="code" v-model="form.code" type="text" inputmode="numeric" autocomplete="one-time-code" placeholder="6 位验证码" maxlength="6" required class="code-input" />
          </div>

          <div class="field">
            <label for="password">密码</label>
            <input id="password" v-model="form.password" type="password" placeholder="至少 8 位，含字母和数字" autocomplete="new-password" minlength="8" required />
            <p class="field-hint">至少 8 位，需包含字母和数字</p>
          </div>

          <div v-if="error" class="form-error" role="alert">{{ error }}</div>
          <p v-if="success" class="form-success" role="status">{{ success }}</p>

          <button type="submit" class="btn-submit" :disabled="loading">
            {{ loading ? '注册中…' : '注册' }}
          </button>
        </form>

        <div class="form-footer" v-if="registerEnabled">
          <router-link to="/login">已有账号，去登录</router-link>
        </div>
      </div>
    </main>
  </div>
</template>

<script setup>
import { ref, reactive, onMounted, onUnmounted } from 'vue'
import { useRouter } from 'vue-router'
import { useAuthStore } from '../stores/auth'
import { sendVerificationCode, register } from '../api/auth'
import { getSiteInfo } from '../api/config'

const router = useRouter()
const authStore = useAuthStore()
const form = reactive({ full_name: '', email: '', password: '', code: '' })
const error = ref('')
const success = ref('')
const loading = ref(false)
const sendingCode = ref(false)
const sendCooldown = ref(0)
const registerEnabled = ref(true)
const regCheckLoading = ref(true)
let cooldownTimer = null

function startCooldown(seconds = 60) {
  sendCooldown.value = seconds
  cooldownTimer = setInterval(() => {
    sendCooldown.value--
    if (sendCooldown.value <= 0) clearInterval(cooldownTimer)
  }, 1000)
}

async function handleSendCode() {
  if (!form.email) { error.value = '请先填写邮箱'; return }
  error.value = ''; success.value = ''; sendingCode.value = true
  try {
    await sendVerificationCode(form.email, 'registration')
    success.value = '验证码已发送至邮箱'
    startCooldown(60)
  } catch (e) {
    error.value = e.message
  } finally {
    sendingCode.value = false
  }
}

async function handleRegister() {
  if (!form.full_name.trim()) { error.value = '请填写姓名'; return }
  if (!form.email) { error.value = '请填写邮箱'; return }
  if (!form.code || form.code.length !== 6) { error.value = '请输入 6 位验证码'; return }
  if (!form.password) { error.value = '请填写密码'; return }
  if (form.password.length < 8) { error.value = '密码至少 8 位'; return }
  error.value = ''; success.value = ''; loading.value = true
  // 单字段「姓名」→ 后端仍收 first_name / last_name：
  // 中文姓名习惯为「姓+名」，首字为姓，其余为名（复姓无法从前端无歧义拆分，故首字取姓）。
  const name = form.full_name.trim()
  const last_name = name.slice(0, 1)
  const first_name = name.slice(1) || name.slice(0, 1)
  try {
    const data = await register({
      first_name,
      last_name,
      email: form.email,
      password: form.password,
      code: form.code
    })
    authStore.setAuth(data)
    success.value = '注册成功，正在跳转…'
    setTimeout(() => router.push('/dashboard'), 800)
  } catch (e) {
    error.value = e.message
  } finally {
    loading.value = false
  }
}

onMounted(async () => {
  try {
    const info = await getSiteInfo()
    registerEnabled.value = info.register_enabled !== false
  } catch {}
  regCheckLoading.value = false
})

onUnmounted(() => { if (cooldownTimer) clearInterval(cooldownTimer) })
</script>

<style scoped>
/* ============================================================
   注册页 —— 与登录页共用同一套暖纸色板与表单规格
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

.auth-form-wrap { width: 100%; max-width: var(--container-form); }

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
  margin: 0 0 28px;
}

.auth-form { display: grid; gap: 16px; }

.field-row { display: grid; grid-template-columns: 1fr 1fr; gap: 12px; }

.field { display: grid; gap: 7px; }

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

.field-hint {
  font-size: 12px;
  color: var(--text-dim);
  margin: 0;
  line-height: 1.5;
}

.field input:focus {
  border-color: var(--accent-primary);
  box-shadow: 0 0 0 3px var(--accent-soft);
}

.code-input { font-size: 20px; letter-spacing: 6px; font-weight: 700; text-align: center; }

.email-row { display: flex; gap: 10px; }
.email-row input { flex: 1; }

.btn-code {
  flex-shrink: 0;
  padding: 0 14px;
  border: 1px solid var(--border-default);
  border-radius: 6px;
  background: var(--bg-input);
  color: var(--text-secondary);
  font-size: 12px;
  font-weight: 500;
  cursor: pointer;
  transition: background 0.15s, border-color 0.15s, color 0.15s;
  white-space: nowrap;
}
.btn-code:hover:not(:disabled) {
  border-color: var(--accent-primary);
  color: var(--accent-primary);
}
.btn-code:disabled { opacity: 0.45; cursor: not-allowed; }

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

.form-success { font-size: 13px; color: var(--state-success); }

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

.form-footer { margin-top: 18px; font-size: 13px; }
.form-footer a {
  color: var(--text-muted);
  text-decoration: none;
  transition: color 0.15s;
}
.form-footer a:hover { color: var(--accent-primary); }

.reg-closed { text-align: center; padding: 12px 0; }
.reg-closed p { font-size: 14px; color: var(--text-secondary); line-height: 1.6; margin-bottom: 24px; }
.back-link { display: block; margin-top: 12px; font-size: 13px; color: var(--text-muted); text-decoration: none; }
.back-link:hover { color: var(--accent-primary); }

@media (max-width: 768px) {
  .auth-form-area { padding: 60px 24px; }
}

@media (max-width: 480px) {
  .field-row { grid-template-columns: 1fr; }
  .email-row { flex-direction: column; }
  .btn-code { padding: 11px 14px; }
}

@media (prefers-reduced-motion: reduce) {
  .field input:focus,
  .btn-submit:hover:not(:disabled) { transform: none; }
}
</style>
