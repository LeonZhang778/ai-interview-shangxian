<template>
  <div class="auth-page">
    <div class="auth-card">
      <!-- Step 1: 填写信息 -->
      <template v-if="step === 1">
        <h2>等候名单</h2>
        <p class="subtitle">留下您的信息，开放后我们会第一时间通知您</p>
        <form @submit.prevent="handleSubmit">
          <div class="form-group">
            <label for="wl-name">姓名</label>
            <input id="wl-name" v-model="form.full_name" autocomplete="name" placeholder="如：张三" required />
          </div>
          <div class="form-group">
            <label for="wl-email">邮箱</label>
            <input id="wl-email" v-model="form.email" type="email" autocomplete="email" placeholder="请输入邮箱" required />
          </div>
          <div class="form-group">
            <label for="wl-school">学校 <span class="optional">(选填)</span></label>
            <input id="wl-school" v-model="form.university" autocomplete="organization" placeholder="请输入学校名称" />
          </div>
          <p v-if="error" class="error" role="alert">{{ error }}</p>
          <button type="submit" class="btn-solid" :disabled="loading">
            {{ loading ? '提交中…' : '提交申请' }}
          </button>
        </form>
        <p class="auth-link"><router-link to="/login">返回登录</router-link></p>
      </template>

      <!-- Step 2: 等待验证 -->
      <template v-else-if="step === 2">
        <h2>查收邮件</h2>
        <p class="subtitle">验证邮件已发送至 <strong>{{ form.email }}</strong></p>
        <p class="hint">请点击邮件中的链接完成验证，验证后您将加入等候名单。</p>
        <p v-if="error" class="error" role="alert">{{ error }}</p>
        <p v-if="success" class="success" role="status">{{ success }}</p>
        <div class="actions">
          <button class="btn-solid" :disabled="resendCooldown > 0" @click="handleResend">
            {{ resendCooldown > 0 ? `${resendCooldown}s 后可重新发送` : '重新发送验证邮件' }}
          </button>
        </div>
        <p class="auth-link"><router-link to="/login">返回登录</router-link></p>
      </template>

      <!-- Step 3: 验证成功 -->
      <template v-else-if="step === 3">
        <h2>验证成功</h2>
        <p class="subtitle">您已成功加入等候名单</p>
        <p class="hint">开放后我们会通过邮件通知您，请留意邮箱。</p>
        <router-link to="/login" class="btn-solid btn-block">返回登录</router-link>
      </template>
    </div>
  </div>
</template>

<script setup>
import { ref, reactive, onMounted, onUnmounted } from 'vue'
import { useRoute } from 'vue-router'
import { submitWaitingList, verifyWaitingListEmail, resendWaitingListVerification } from '../api/waitingList'

const route = useRoute()
const step = ref(1)
const form = reactive({ full_name: '', email: '', university: '' })
const error = ref('')
const success = ref('')
const loading = ref(false)
const resendCooldown = ref(0)
let cooldownTimer = null

function startCooldown(seconds = 60) {
  resendCooldown.value = seconds
  cooldownTimer = setInterval(() => {
    resendCooldown.value--
    if (resendCooldown.value <= 0) clearInterval(cooldownTimer)
  }, 1000)
}

async function handleSubmit() {
  error.value = ''
  const name = form.full_name.trim()
  if (!name) { error.value = '请填写姓名'; return }
  loading.value = true
  // 单字段「姓名」→ 后端 first_name / last_name 约定同上（首字为姓）
  const last_name = name.slice(0, 1)
  const first_name = name.slice(1) || name.slice(0, 1)
  try {
    await submitWaitingList({
      first_name,
      last_name,
      email: form.email,
      university: form.university || null
    })
    step.value = 2
    startCooldown(60)
  } catch (e) { error.value = e.message }
  finally { loading.value = false }
}

async function handleResend() {
  error.value = ''; success.value = ''
  try {
    await resendWaitingListVerification(form.email)
    success.value = '验证邮件已重新发送'
    startCooldown(60)
  } catch (e) { error.value = e.message }
}

onMounted(async () => {
  const token = route.query.token
  if (token) {
    try {
      await verifyWaitingListEmail(token)
      step.value = 3
    } catch (e) {
      error.value = e.message
      step.value = 1
    }
  }
})

onUnmounted(() => { if (cooldownTimer) clearInterval(cooldownTimer) })
</script>

<style scoped>
/* ============================================================
   等候名单 —— 与登录/注册共用暖纸色板
   ============================================================ */
.auth-page {
  display: flex;
  align-items: center;
  justify-content: center;
  min-height: 100vh;
  padding: 40px 20px;
  background: var(--bg);
}
.auth-card {
  width: 100%;
  max-width: var(--container-form);
  text-align: left;
}
.auth-card h2 {
  font-family: "Noto Serif SC", "Songti SC", "STSong", serif;
  font-size: 30px;
  font-weight: 600;
  color: var(--text-primary);
  margin: 0 0 8px;
  letter-spacing: -0.01em;
}
.subtitle { color: var(--text-secondary); margin-bottom: 28px; font-size: 14px; }
.subtitle strong { color: var(--accent-primary); font-weight: 600; }
.hint { color: var(--text-dim); font-size: 13px; margin-bottom: 16px; line-height: 1.6; }
.optional { color: var(--text-dim); font-weight: 400; }

.form-group { margin-bottom: 16px; text-align: left; }
.form-group label {
  display: block;
  margin-bottom: 7px;
  font-size: 12px;
  font-weight: 600;
  letter-spacing: 0.06em;
  color: var(--text-secondary);
}
.form-group input {
  width: 100%;
  padding: 12px 14px;
  border: 1px solid var(--border-default);
  border-radius: 6px;
  font-size: 15px;
  outline: none;
  transition: border-color 0.2s, box-shadow 0.2s;
  background: var(--bg-input);
  color: var(--text-primary);
}
.form-group input::placeholder { color: var(--text-dim); }
.form-group input:focus {
  border-color: var(--accent-primary);
  box-shadow: 0 0 0 3px var(--accent-soft);
}

.error {
  color: var(--state-error);
  font-size: 13px;
  background: var(--red-bg);
  border-left: 3px solid var(--state-error);
  padding: 8px 12px;
  border-radius: 4px;
  margin-bottom: 12px;
  text-align: left;
}
.success { color: var(--state-success); font-size: 13px; margin-bottom: 12px; }

.btn-solid {
  width: 100%;
  padding: 14px;
  border: none;
  border-radius: 999px;
  font-size: 15px;
  font-weight: 600;
  color: var(--on-accent);
  background: var(--accent-primary);
  cursor: pointer;
  transition: background 0.15s, transform 0.15s, box-shadow 0.15s;
}
.btn-solid:hover:not(:disabled) {
  background: var(--accent-dark);
  transform: translateY(-1px);
  box-shadow: 0 4px 16px var(--accent-glow);
}
.btn-solid:disabled { opacity: 0.5; cursor: not-allowed; }
.btn-block { display: block; text-align: center; text-decoration: none; margin-top: 16px; }

.auth-link { margin-top: 18px; font-size: 14px; color: var(--text-muted); }
.auth-link a { color: var(--accent-primary); font-weight: 500; }
.actions { margin: 16px 0; }
</style>
