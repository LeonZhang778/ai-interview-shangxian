<template>
  <div class="auth-page">
    <main class="auth-form-area">
      <div class="auth-form-wrap">
        <!-- 步骤指示 -->
        <ol class="steps" :class="{ 'is-done': step === 4 }" aria-label="重置密码进度">
          <li v-for="(label, i) in stepLabels" :key="label" :class="{ done: step > i + 1, current: step === i + 1 }">
            <span class="step-dot" aria-hidden="true">
              <BaseIcon v-if="step > i + 1" name="check" :size="12" />
              <template v-else>{{ i + 1 }}</template>
            </span>
            <span class="step-label">{{ label }}</span>
          </li>
        </ol>

        <!-- Step 1: 输入邮箱 -->
        <template v-if="step === 1">
          <h1 class="form-title">重置密码</h1>
          <p class="form-sub">输入注册邮箱，我们会发送 6 位验证码</p>
          <form @submit.prevent="handleSendCode" class="auth-form">
            <div class="field">
              <label for="fp-email">邮箱</label>
              <input id="fp-email" v-model="email" type="email" autocomplete="email" placeholder="your@email.com" required />
            </div>
            <div v-if="error" class="form-error" role="alert">{{ error }}</div>
            <button type="submit" class="btn-submit" :disabled="loading">
              {{ loading ? '发送中…' : '发送验证码' }}
            </button>
          </form>
        </template>

        <!-- Step 2: 输入验证码 -->
        <template v-else-if="step === 2">
          <h1 class="form-title">验证邮箱</h1>
          <p class="form-sub">验证码已发送至 <strong>{{ email }}</strong></p>
          <form @submit.prevent="handleVerifyCode" class="auth-form">
            <div class="field">
              <label for="fp-code">验证码</label>
              <input
                id="fp-code"
                v-model="code"
                type="text"
                inputmode="numeric"
                autocomplete="one-time-code"
                placeholder="6 位验证码"
                maxlength="6"
                required
                class="code-input"
              />
            </div>
            <div v-if="error" class="form-error" role="alert">{{ error }}</div>
            <button type="submit" class="btn-submit" :disabled="loading">
              {{ loading ? '验证中…' : '验证' }}
            </button>
          </form>
          <div class="resend">
            <span v-if="resendCountdown > 0">{{ resendCountdown }}s 后可重新发送</span>
            <button v-else type="button" class="link-btn" @click="handleResend">重新发送验证码</button>
          </div>
        </template>

        <!-- Step 3: 设置新密码 -->
        <template v-else-if="step === 3">
          <h1 class="form-title">设置新密码</h1>
          <p class="form-sub">密码至少 8 位，需包含字母和数字</p>
          <form @submit.prevent="handleReset" class="auth-form">
            <div class="field">
              <label for="fp-pwd">新密码</label>
              <input
                id="fp-pwd"
                v-model="newPassword"
                type="password"
                placeholder="至少 8 位，含字母和数字"
                autocomplete="new-password"
                minlength="8"
                required
              />
            </div>
            <div class="field">
              <label for="fp-pwd2">确认密码</label>
              <input
                id="fp-pwd2"
                v-model="confirmPassword"
                type="password"
                placeholder="再次输入新密码"
                autocomplete="new-password"
                minlength="8"
                required
              />
            </div>
            <div v-if="error" class="form-error" role="alert">{{ error }}</div>
            <button type="submit" class="btn-submit" :disabled="loading">
              {{ loading ? '重置中…' : '重置密码' }}
            </button>
          </form>
        </template>

        <!-- Step 4: 成功 -->
        <template v-else-if="step === 4">
          <div class="success-mark" aria-hidden="true">
            <BaseIcon name="check-circle" :size="44" />
          </div>
          <h1 class="form-title center">重置成功</h1>
          <p class="form-sub center">请使用新密码登录</p>
          <router-link to="/login" class="btn-submit btn-block">去登录</router-link>
        </template>

        <div class="form-footer" v-if="step !== 4">
          <router-link to="/login">返回登录</router-link>
        </div>
      </div>
    </main>
  </div>
</template>

<script setup>
import { ref, onUnmounted } from 'vue'
import { sendPasswordResetCode, verifyPasswordResetCode, resetPassword } from '../api/auth'
import BaseIcon from '../components/BaseIcon.vue'

const step = ref(1)
const email = ref('')
const code = ref('')
const resetToken = ref('')
const newPassword = ref('')
const confirmPassword = ref('')
const error = ref('')
const loading = ref(false)
const resendCountdown = ref(0)
let countdownTimer = null

const stepLabels = ['填写邮箱', '验证邮箱', '设置密码']

function startCountdown(seconds = 60) {
  resendCountdown.value = seconds
  countdownTimer = setInterval(() => {
    resendCountdown.value--
    if (resendCountdown.value <= 0) clearInterval(countdownTimer)
  }, 1000)
}

async function handleSendCode() {
  error.value = ''; loading.value = true
  try {
    await sendPasswordResetCode(email.value)
    step.value = 2
    startCountdown(60)
  } catch (e) { error.value = e.message }
  finally { loading.value = false }
}

async function handleVerifyCode() {
  error.value = ''; loading.value = true
  try {
    const data = await verifyPasswordResetCode(email.value, code.value)
    resetToken.value = data.reset_token
    step.value = 3
  } catch (e) { error.value = e.message }
  finally { loading.value = false }
}

async function handleResend() {
  error.value = ''
  try {
    await sendPasswordResetCode(email.value)
    startCountdown(60)
  } catch (e) { error.value = e.message }
}

async function handleReset() {
  error.value = ''
  if (newPassword.value.length < 8) {
    error.value = '密码至少 8 位'
    return
  }
  if (newPassword.value !== confirmPassword.value) {
    error.value = '两次输入的密码不一致'
    return
  }
  loading.value = true
  try {
    await resetPassword(resetToken.value, newPassword.value, confirmPassword.value)
    step.value = 4
  } catch (e) { error.value = e.message }
  finally { loading.value = false }
}

onUnmounted(() => { if (countdownTimer) clearInterval(countdownTimer) })
</script>

<style scoped>
/* ============================================================
   忘记密码 —— 与登录/注册/等候名单共用同一套表单骨架与暖纸色板
   ============================================================ */
.auth-page {
  display: flex;
  min-height: 100vh;
  background: var(--bg);
}

.auth-form-area {
  display: flex;
  align-items: center;
  justify-content: center;
  flex: 1;
  padding: 60px 40px;
}

.auth-form-wrap {
  width: 100%;
  max-width: var(--container-form);
}

/* ---- 步骤指示 ---- */
.steps {
  list-style: none;
  display: flex;
  align-items: center;
  gap: 8px;
  padding: 0;
  margin: 0 0 32px;
  font-size: 12px;
  color: var(--text-dim);
}
.steps li {
  display: flex;
  align-items: center;
  gap: 6px;
  min-width: 0;
}
.steps li + li::before {
  content: '';
  width: 16px;
  height: 1px;
  background: var(--border-default);
  margin-right: 2px;
  flex: none;
}
.step-dot {
  display: inline-flex;
  align-items: center;
  justify-content: center;
  width: 20px;
  height: 20px;
  border-radius: 50%;
  border: 1px solid var(--border-hover);
  font-size: 11px;
  font-weight: 600;
  flex: none;
  transition: background 0.2s, border-color 0.2s, color 0.2s;
}
.steps li.current .step-dot {
  background: var(--accent-primary);
  border-color: var(--accent-primary);
  color: var(--on-accent);
}
.steps li.done .step-dot {
  background: var(--accent-soft);
  border-color: var(--accent-primary);
  color: var(--accent-primary);
}
.steps li.current,
.steps li.done { color: var(--text-secondary); }
.step-label { white-space: nowrap; }
@media (max-width: 480px) {
  .step-label { display: none; }
  .steps { margin-bottom: 24px; }
}

/* ---- 标题 ---- */
.form-title {
  font-family: "Noto Serif SC", "Songti SC", "STSong", serif;
  font-size: 30px;
  font-weight: 600;
  color: var(--text-primary);
  margin: 0 0 8px;
  letter-spacing: -0.01em;
}
.form-title.center { text-align: center; }

.form-sub {
  font-size: 14px;
  color: var(--text-secondary);
  margin: 0 0 28px;
  line-height: 1.6;
}
.form-sub.center { text-align: center; margin-bottom: 32px; }
.form-sub strong { color: var(--text-primary); font-weight: 600; }

/* ---- 表单 ---- */
.auth-form { display: grid; gap: 18px; }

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
.field input:focus {
  border-color: var(--accent-primary);
  box-shadow: 0 0 0 3px var(--accent-soft);
}

.code-input { font-size: 18px; letter-spacing: 4px; font-weight: 600; text-align: center; }

/* ---- 错误 ---- */
.form-error {
  font-size: 13px;
  color: var(--state-error);
  line-height: 1.5;
  background: var(--red-bg);
  border-left: 3px solid var(--state-error);
  padding: 8px 12px;
  border-radius: 4px;
}

/* ---- 按钮 ---- */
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
.btn-submit:disabled { opacity: 0.5; cursor: not-allowed; }
.btn-block {
  display: block;
  text-align: center;
  text-decoration: none;
  line-height: 1.4;
}

.link-btn {
  border: 0;
  background: none;
  padding: 0;
  font-size: 13px;
  color: var(--accent-primary);
  text-decoration: underline;
  cursor: pointer;
}

.resend {
  margin-top: 18px;
  text-align: center;
  font-size: 13px;
  color: var(--text-dim);
}

/* ---- 成功 ---- */
.success-mark {
  display: flex;
  justify-content: center;
  color: var(--state-success);
  margin-bottom: 16px;
}

.form-footer {
  margin-top: 20px;
  font-size: 13px;
}
.form-footer a {
  color: var(--text-muted);
  text-decoration: none;
  transition: color 0.15s;
}
.form-footer a:hover { color: var(--accent-primary); }

@media (max-width: 768px) {
  .auth-form-area { padding: 48px 24px; }
}

@media (prefers-reduced-motion: reduce) {
  .btn-submit:hover:not(:disabled) { transform: none; }
}
</style>