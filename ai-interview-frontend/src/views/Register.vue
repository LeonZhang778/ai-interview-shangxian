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
          <div class="field-row">
            <div class="field">
              <label for="last_name">姓</label>
              <input id="last_name" v-model="form.last_name" placeholder="姓" required />
            </div>
            <div class="field">
              <label for="first_name">名</label>
              <input id="first_name" v-model="form.first_name" placeholder="名" required />
            </div>
          </div>

          <div class="field">
            <label for="email">邮箱</label>
            <div class="email-row">
              <input id="email" v-model="form.email" type="email" placeholder="your@email.com" required />
              <button type="button" class="btn-code" :disabled="sendCooldown > 0 || sendingCode" @click="handleSendCode">
                {{ sendCooldown > 0 ? sendCooldown + 's' : sendingCode ? '发送中…' : '发送验证码' }}
              </button>
            </div>
          </div>

          <div class="field">
            <label for="code">验证码</label>
            <input id="code" v-model="form.code" type="text" placeholder="6 位验证码" maxlength="6" required class="code-input" />
          </div>

          <div class="field">
            <label for="password">密码</label>
            <input id="password" v-model="form.password" type="password" placeholder="设置密码" autocomplete="new-password" required />
          </div>

          <div v-if="error" class="form-error" role="alert">
            {{ error }}<span v-if="error.includes('验证码') || error.includes('参数')"
              >，若有疑问请 <a href="mailto:1448203623@qq.com">反馈</a></span>
          </div>
          <p v-if="success" class="form-success">{{ success }}</p>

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
const form = reactive({ first_name: '', last_name: '', email: '', password: '', code: '' })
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
  if (!form.first_name || !form.last_name) { error.value = '请填写姓名'; return }
  if (!form.email) { error.value = '请填写邮箱'; return }
  if (!form.code || form.code.length !== 6) { error.value = '请输入 6 位验证码'; return }
  if (!form.password) { error.value = '请填写密码'; return }
  error.value = ''; success.value = ''; loading.value = true
  try {
    const data = await register({
      first_name: form.first_name,
      last_name: form.last_name,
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
@import url('https://fonts.googleapis.com/css2?family=Noto+Serif+SC:wght@700&display=swap');

/* ---- 局部变量 — 深色模式 ---- */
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

/* ---- 浅色主题覆盖 ---- */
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
  right: -60px; bottom: -60px;
  width: 200px; height: 200px;
  border-radius: 50%;
  border: 1px solid var(--auth-brand-border);
  opacity: 0.6;
}

.brand-inner { max-width: 280px; position: relative; z-index: 1; }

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
  border: 1px solid rgba(200, 144, 42, 0.35);
  border-radius: 3px;
}

.brand-tagline {
  font-family: 'Noto Serif SC', 'Songti SC', serif;
  font-size: 44px;
  font-weight: 700;
  line-height: 1.12;
  color: var(--auth-title);
  margin: 0 0 24px;
  letter-spacing: -0.025em;
}

.brand-divider {
  width: 32px; height: 2px;
  background: #C8902A;
  margin: 0 0 28px;
}

.brand-points { list-style: none; display: grid; gap: 16px; padding: 0; }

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
  left: 0; top: 9px;
  width: 6px; height: 1px;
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

.auth-form-wrap { width: 100%; max-width: 380px; }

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
  margin: 0 0 28px;
  font-family: Inter, sans-serif;
}

.auth-form { display: grid; gap: 16px; }

.field-row { display: grid; grid-template-columns: 1fr 1fr; gap: 12px; }

.field { display: grid; gap: 7px; }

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

.code-input { font-size: 20px; letter-spacing: 6px; font-weight: 700; text-align: center; }

.email-row { display: flex; gap: 10px; }
.email-row input { flex: 1; }

.btn-code {
  flex-shrink: 0;
  padding: 0 14px;
  border: 1px solid var(--auth-input-border);
  border-radius: 6px;
  background: var(--auth-input-bg);
  color: var(--auth-muted);
  font-size: 12px;
  font-weight: 500;
  cursor: pointer;
  transition: background 0.15s, border-color 0.15s, color 0.15s;
  white-space: nowrap;
  font-family: Inter, sans-serif;
}
.btn-code:hover:not(:disabled) {
  border-color: #C8902A;
  color: var(--auth-form-text);
}
.btn-code:disabled { opacity: 0.45; cursor: not-allowed; }

.form-error {
  font-size: 13px;
  color: #E07A5A;
  line-height: 1.5;
  font-family: Inter, sans-serif;
}
.form-error a { color: #E07A5A; text-decoration: underline; }

.form-success { font-size: 13px; color: #5A9A70; font-family: Inter, sans-serif; }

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

.form-footer { margin-top: 18px; font-size: 13px; font-family: Inter, sans-serif; }
.form-footer a {
  color: var(--auth-link);
  text-decoration: none;
  transition: color 0.15s;
}
.form-footer a:hover { color: var(--auth-form-text); }

.reg-closed { text-align: center; padding: 12px 0; }
.reg-closed p { font-size: 14px; color: var(--auth-form-sub); line-height: 1.6; margin-bottom: 24px; }
.back-link { display: block; margin-top: 12px; font-size: 13px; color: var(--auth-link); text-decoration: none; }
.back-link:hover { color: var(--auth-form-text); }

@media (max-width: 768px) {
  .auth-layout { grid-template-columns: 1fr; }
  .auth-brand { display: none; }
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
