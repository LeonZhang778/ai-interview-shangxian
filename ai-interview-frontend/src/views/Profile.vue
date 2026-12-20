<template>
  <main class="profile-shell">
    <section v-if="authStore.isGuest" class="guest-state card">
      <div class="guest-icon"><BaseIcon name="user" :size="28" /></div>
      <h1>创建你的个人资料</h1>
      <p>注册后即可保存个人信息，让每一次面试练习都更贴合你的目标。</p>
      <router-link to="/register" class="btn-primary guest-action">注册账号 <BaseIcon name="arrow-right" :size="16" /></router-link>
    </section>

    <div v-else class="profile-page">
      <header class="page-heading">
        <div>
          <p class="eyebrow">ACCOUNT SETTINGS</p>
          <h1>个人资料</h1>
          <p class="page-subtitle">管理你的个人信息与账号安全设置</p>
        </div>
        <span class="heading-tag"><BaseIcon name="user" :size="15" /> 账户设置</span>
      </header>

      <section class="profile-hero card" aria-label="账号概览">
        <div class="avatar-area">
          <button
            class="avatar-button"
            type="button"
            :aria-label="profile.avatar ? '更换头像' : '上传头像'"
            :disabled="avatarUploading"
            @click="avatarInput?.click()"
          >
            <img v-if="profile.avatar" :src="avatarUrl" class="avatar-img" alt="个人头像" />
            <span v-else class="avatar-placeholder">{{ initials }}</span>
            <span class="avatar-camera"><BaseIcon name="camera" :size="15" /></span>
          </button>
          <input ref="avatarInput" class="visually-hidden" type="file" accept="image/*" @change="handleAvatarChange" />
        </div>

        <div class="hero-copy">
          <p class="hero-overline">欢迎回来</p>
          <h2>{{ displayName }}</h2>
          <p class="hero-email"><BaseIcon name="mail" :size="15" /> {{ profile.email || '尚未设置邮箱' }}</p>
        </div>

        <div class="hero-action">
          <span class="account-badge"><BaseIcon name="user" :size="13" /> 个人账户</span>
          <button class="btn-secondary avatar-action" type="button" :disabled="avatarUploading" @click="avatarInput?.click()">
            <BaseIcon name="camera" :size="15" /> {{ avatarUploading ? '上传中…' : '更换头像' }}
          </button>
        </div>
        <p v-if="avatarMsg" class="avatar-message" :class="avatarMsgType" role="status">{{ avatarMsg }}</p>
      </section>

      <div class="profile-layout">
        <section class="profile-card card" aria-labelledby="personal-heading">
          <div class="section-heading">
            <div class="section-icon"><BaseIcon name="user" :size="18" /></div>
            <div>
              <h2 id="personal-heading">基本信息</h2>
              <p>完善资料，让个人档案更完整</p>
            </div>
          </div>

          <div v-if="profileLoadError" class="inline-message error" role="alert">{{ profileLoadError }}</div>

          <div class="form-grid">
            <div class="form-group">
              <label for="profile-last-name">姓</label>
              <input id="profile-last-name" v-model="form.last_name" autocomplete="family-name" placeholder="请输入姓氏" />
            </div>
            <div class="form-group">
              <label for="profile-first-name">名</label>
              <input id="profile-first-name" v-model="form.first_name" autocomplete="given-name" placeholder="请输入名字" />
            </div>
            <div class="form-group">
              <label for="profile-gender">性别</label>
              <select id="profile-gender" v-model="form.gender">
                <option value="">暂不设置</option>
                <option value="male">男</option>
                <option value="female">女</option>
              </select>
            </div>
            <div class="form-group">
              <label for="profile-phone">手机号</label>
              <input id="profile-phone" v-model="form.phone" type="tel" inputmode="tel" autocomplete="tel" placeholder="用于账号联系" />
            </div>
            <div class="form-group">
              <label for="profile-school">学校</label>
              <input id="profile-school" v-model="form.university" autocomplete="organization" placeholder="请输入学校名称" />
            </div>
            <div class="form-group">
              <label for="profile-location">所在城市</label>
              <input id="profile-location" v-model="form.location" autocomplete="address-level2" placeholder="例如：上海" />
            </div>
            <div class="form-group form-group-wide">
              <label for="profile-career">求职目标</label>
              <input id="profile-career" v-model="form.career_goal" placeholder="例如：Python 后端开发工程师" />
            </div>
          </div>

          <footer class="form-footer">
            <p v-if="profileMsg" class="inline-message" :class="profileMsg === '保存成功' ? 'success' : 'error'" role="status">
              <BaseIcon :name="profileMsg === '保存成功' ? 'check-circle' : 'info'" :size="16" /> {{ profileMsg }}
            </p>
            <button class="btn-primary save-button" type="button" :disabled="saving || profileLoading" @click="handleSaveProfile">
              <BaseIcon v-if="!saving && !profileLoading" name="check" :size="16" />
              {{ profileLoading ? '加载中…' : saving ? '保存中…' : '保存资料' }}
            </button>
          </footer>
        </section>

        <aside class="security-column">
          <section class="security-card card" aria-labelledby="security-heading">
            <div class="section-heading">
              <div class="section-icon security-icon"><img :src="siteIcon('security-lock')" class="security-icon-img" alt="" /></div>
              <div>
                <h2 id="security-heading">修改密码</h2>
                <p>定期更新密码，保护账号安全</p>
              </div>
            </div>

            <div class="form-group">
              <label for="profile-old-password">当前密码</label>
              <input id="profile-old-password" v-model="pwForm.old_password" type="password" autocomplete="current-password" placeholder="输入当前密码" />
            </div>
            <div class="form-group">
              <label for="profile-new-password">新密码</label>
              <input id="profile-new-password" v-model="pwForm.new_password" type="password" autocomplete="new-password" placeholder="至少 6 位字符" />
            </div>
            <div class="form-group">
              <label for="profile-confirm-password">确认新密码</label>
              <input id="profile-confirm-password" v-model="pwForm.confirm_password" type="password" autocomplete="new-password" placeholder="再次输入新密码" />
            </div>

            <p v-if="pwMsg" class="inline-message" :class="pwMsg === '密码修改成功' ? 'success' : 'error'" role="status">
              <BaseIcon :name="pwMsg === '密码修改成功' ? 'check-circle' : 'info'" :size="16" /> {{ pwMsg }}
            </p>
            <button class="btn-secondary password-button" type="button" :disabled="changingPw" @click="handleChangePassword">
              <BaseIcon name="lock" :size="15" /> {{ changingPw ? '更新中…' : '更新密码' }}
            </button>
          </section>

          <div class="privacy-note">
            <div class="privacy-icon"><BaseIcon name="shield" :size="17" /></div>
            <p><strong>密码安全提示</strong><span>避免重复使用旧密码，并妥善保管当前密码。</span></p>
          </div>

          <section class="danger-card card" aria-labelledby="delete-account-heading">
            <div class="section-heading">
              <div class="section-icon danger-section-icon"><BaseIcon name="alert-triangle" :size="18" /></div>
              <div>
                <h2 id="delete-account-heading">注销账号</h2>
                <p>注销后账号、简历、面试记录和投稿将永久删除</p>
              </div>
            </div>
            <p class="danger-copy">该操作无法撤销。请输入当前密码确认注销账号。</p>
            <label for="delete-account-password">当前密码</label>
            <input id="delete-account-password" v-model="deletePassword" type="password" autocomplete="current-password" placeholder="当前密码" :disabled="deletingAccount" />
            <p v-if="deleteMsg" class="inline-message error" role="alert"><BaseIcon name="info" :size="16" /> {{ deleteMsg }}</p>
            <button class="danger-button" type="button" :disabled="deletingAccount || !deletePassword" @click="handleDeleteAccount">
              {{ deletingAccount ? '注销中…' : '永久注销账号' }}
            </button>
          </section>
        </aside>
      </div>
    </div>
  </main>
</template>

<script setup>
import { ref, computed, onMounted } from 'vue'
import { getProfile, updateProfile, uploadAvatar, changePassword } from '../api/user'
import { useAuthStore } from '../stores/auth'
import { deleteAccount } from '../api/user'
import { useRouter } from 'vue-router'
import BaseIcon from '../components/BaseIcon.vue'
import { siteIcon } from '../utils/siteIcons'

const authStore = useAuthStore()
const router = useRouter()

const profile = ref({})
const form = ref({ first_name: '', last_name: '', gender: '', phone: '', university: '', career_goal: '', location: '' })
const pwForm = ref({ old_password: '', new_password: '', confirm_password: '' })
const avatarInput = ref(null)
const saving = ref(false)
const changingPw = ref(false)
const avatarUploading = ref(false)
const profileLoading = ref(true)
const profileLoadError = ref('')
const profileMsg = ref('')
const pwMsg = ref('')
const avatarMsg = ref('')
const avatarMsgType = ref('error')
const deletePassword = ref('')
const deletingAccount = ref(false)
const deleteMsg = ref('')

const avatarUrl = computed(() => profile.value.avatar || '')

const displayName = computed(() => {
  const name = `${profile.value.last_name || ''} ${profile.value.first_name || ''}`.trim()
  return name || '你的个人资料'
})

const initials = computed(() => {
  const f = profile.value.first_name || ''
  const l = profile.value.last_name || ''
  return (l.charAt(0) + f.charAt(0)).toUpperCase() || 'U'
})

onMounted(async () => {
  try {
    const data = await getProfile()
    profile.value = data
    form.value = {
      first_name: data.first_name || '',
      last_name: data.last_name || '',
      gender: data.gender || '',
      phone: data.phone || '',
      university: data.university || '',
      career_goal: data.career_goal || '',
      location: data.location || ''
    }
  } catch (e) {
    console.error(e)
    profileLoadError.value = '个人资料加载失败，请检查网络后重试。'
  } finally {
    profileLoading.value = false
  }
})

async function handleAvatarChange(e) {
  const file = e.target.files[0]
  if (!file) return
  avatarMsg.value = ''
  avatarUploading.value = true
  try {
    const data = await uploadAvatar(file)
    profile.value.avatar = data.avatar
    avatarMsgType.value = 'success'
    avatarMsg.value = '头像更新成功'
  } catch (e) {
    avatarMsgType.value = 'error'
    avatarMsg.value = '头像上传失败：' + e.message
  } finally {
    avatarUploading.value = false
    e.target.value = ''
  }
}

async function handleSaveProfile() {
  profileMsg.value = ''
  saving.value = true
  try {
    await updateProfile(form.value)
    profile.value = { ...profile.value, ...form.value }
    profileMsg.value = '保存成功'
  } catch (e) {
    profileMsg.value = e.message
  } finally {
    saving.value = false
  }
}

async function handleDeleteAccount() {
  deleteMsg.value = ''
  if (!window.confirm('注销后所有账号数据将永久删除，确定继续吗？')) return
  deletingAccount.value = true
  try {
    await deleteAccount(deletePassword.value)
    for (const key of Object.keys(localStorage)) {
      if (key === 'experience-draft' || key.startsWith('interview-answer-draft:')) localStorage.removeItem(key)
    }
    authStore.clearLocalAuth()
    await router.replace('/login')
  } catch (e) {
    deleteMsg.value = e?.message || '账号注销失败，请稍后重试'
  } finally {
    deletingAccount.value = false
  }
}

async function handleChangePassword() {
  pwMsg.value = ''
  if (pwForm.value.new_password !== pwForm.value.confirm_password) {
    pwMsg.value = '两次密码不一致'
    return
  }
  if (pwForm.value.new_password.length < 6) {
    pwMsg.value = '新密码至少6位'
    return
  }
  changingPw.value = true
  try {
    await changePassword(pwForm.value.old_password, pwForm.value.new_password)
    pwMsg.value = '密码修改成功'
    pwForm.value = { old_password: '', new_password: '', confirm_password: '' }
  } catch (e) {
    pwMsg.value = e.message
  } finally {
    changingPw.value = false
  }
}
</script>

<style scoped>
.profile-shell {
  width: min(1120px, 100%);
  margin: 0 auto;
  padding: 36px 28px 64px;
}
.profile-page { display: grid; gap: 24px; }
.page-heading { display: flex; align-items: flex-end; justify-content: space-between; gap: 20px; }
.eyebrow {
  margin: 0 0 7px;
  color: var(--accent-primary);
  font-size: 10px;
  font-weight: 750;
  letter-spacing: .16em;
}
.page-heading h1 { margin: 0; color: var(--text-primary); font-size: clamp(25px, 3vw, 31px); line-height: 1.25; letter-spacing: -.035em; }
.page-subtitle { margin: 8px 0 0; color: var(--text-muted); font-size: 14px; line-height: 1.6; }
.heading-tag, .account-badge {
  display: inline-flex;
  align-items: center;
  gap: 7px;
  flex: 0 0 auto;
  color: var(--text-secondary);
  font-size: 12px;
}
.heading-tag { padding: 8px 12px; border: 1px solid var(--border-default); border-radius: var(--radius-pill); background: var(--bg-card); }
.profile-hero {
  position: relative;
  display: flex;
  align-items: center;
  gap: 20px;
  min-height: 148px;
  padding: 25px 28px;
  border-radius: var(--radius-xl);
  overflow: hidden;
  background: radial-gradient(ellipse at 90% 0%, var(--accent-soft), transparent 42%), var(--bg-card);
}
.avatar-area { position: relative; flex: 0 0 auto; }
.avatar-button {
  position: relative;
  display: block;
  width: 88px;
  height: 88px;
  padding: 0;
  overflow: hidden;
  border: 3px solid var(--bg-card);
  border-radius: 50%;
  background: var(--accent-soft);
  box-shadow: 0 0 0 1px var(--border-default), var(--shadow-sm);
  cursor: pointer;
}
.avatar-img, .avatar-placeholder { display: grid; width: 100%; height: 100%; object-fit: cover; place-items: center; }
.avatar-placeholder { background: var(--accent-gradient); color: white; font-size: 27px; font-weight: 700; letter-spacing: .02em; }
.avatar-camera {
  position: absolute;
  right: 1px;
  bottom: 1px;
  display: grid;
  width: 27px;
  height: 27px;
  place-items: center;
  border: 2px solid var(--bg-card);
  border-radius: 50%;
  background: var(--accent-primary);
  color: var(--on-accent);
}
.visually-hidden { position: absolute; width: 1px; height: 1px; padding: 0; overflow: hidden; clip: rect(0, 0, 0, 0); white-space: nowrap; clip-path: inset(50%); }
.hero-copy { min-width: 0; flex: 1; }
.hero-overline { margin: 0 0 5px; color: var(--text-muted); font-size: 12px; }
.hero-copy h2 { margin: 0; overflow: hidden; color: var(--text-primary); font-size: 21px; font-weight: 680; text-overflow: ellipsis; white-space: nowrap; }
.hero-email { display: flex; align-items: center; gap: 7px; margin: 8px 0 0; overflow: hidden; color: var(--text-secondary); font-size: 13px; text-overflow: ellipsis; white-space: nowrap; }
.hero-action { display: flex; flex-direction: column; align-items: flex-end; gap: 12px; flex: 0 0 auto; }
.account-badge { padding: 6px 10px; border: 1px solid var(--border-default); border-radius: var(--radius-pill); background: var(--bg-card); }
.avatar-action { min-height: 36px; padding: 0 13px; font-size: 12px; }
.avatar-message { position: absolute; right: 28px; bottom: 7px; margin: 0; font-size: 11px; }
.avatar-message.success { color: var(--green); }
.avatar-message.error { color: var(--red); }
.profile-layout { display: grid; grid-template-columns: minmax(0, 1.55fr) minmax(290px, .85fr); align-items: start; gap: 20px; }
.profile-card, .security-card { padding: 25px; border-radius: var(--radius-xl); }
.section-heading { display: flex; align-items: center; gap: 12px; margin-bottom: 24px; }
.section-icon, .privacy-icon, .guest-icon { display: grid; flex: 0 0 auto; place-items: center; color: var(--accent-primary); background: var(--accent-soft); }
.section-icon { width: 40px; height: 40px; border-radius: 12px; }
.security-icon { color: var(--state-success); background: var(--green-bg); }
.security-icon-img {
  display: block;
  width: 26px;
  height: 26px;
  object-fit: contain;
}
.section-heading h2 { margin: 0; color: var(--text-primary); font-size: 16px; font-weight: 680; }
.section-heading p { margin: 4px 0 0; color: var(--text-muted); font-size: 12px; }
.form-grid { display: grid; grid-template-columns: repeat(2, minmax(0, 1fr)); column-gap: 16px; row-gap: 17px; }
.form-group { min-width: 0; margin: 0; }
.form-group-wide { grid-column: 1 / -1; }
.form-group label { display: block; margin: 0 0 7px; color: var(--text-secondary); font-size: 12px; font-weight: 600; }
.form-group input, .form-group select {
  width: 100%;
  min-width: 0;
  height: 43px;
  padding: 0 12px;
  border-radius: var(--radius-md);
  color: var(--text-primary);
  font-size: 13px;
  transition: border-color .16s ease, box-shadow .16s ease, background .16s ease;
}
.form-group input:hover, .form-group select:hover { border-color: var(--border-hover); }
.form-group input:focus, .form-group select:focus { border-color: var(--accent-primary); box-shadow: 0 0 0 3px var(--accent-soft); outline: 0; }
.form-group input::placeholder { color: var(--text-muted); opacity: .8; }
.form-footer { display: flex; align-items: center; justify-content: space-between; gap: 12px; margin-top: 24px; padding-top: 18px; border-top: 1px solid var(--border-default); }
.inline-message { display: flex; align-items: center; gap: 6px; margin: 0; font-size: 12px; line-height: 1.5; }
.inline-message.success { color: var(--green); }
.inline-message.error { color: var(--red); }
.save-button { min-height: 42px; padding: 0 19px; border-radius: var(--radius-md); font-size: 13px; }
.security-column { display: grid; gap: 14px; }
.security-card .section-heading { margin-bottom: 24px; }
.security-card .form-group + .form-group { margin-top: 17px; }
.password-button { width: 100%; margin-top: 20px; border-radius: var(--radius-md); font-size: 13px; }
.privacy-note { display: flex; align-items: flex-start; gap: 12px; padding: 15px; border: 1px solid var(--border-default); border-radius: var(--radius-lg); background: var(--bg-surface); }
.privacy-icon { width: 34px; height: 34px; border-radius: 10px; }
.privacy-note p { display: grid; gap: 4px; margin: 0; }
.privacy-note strong { color: var(--text-primary); font-size: 12px; font-weight: 650; }
.privacy-note p span { color: var(--text-muted); font-size: 11px; line-height: 1.55; }
.inline-message.error { overflow-wrap: anywhere; }
.guest-state { display: flex; min-height: 340px; flex-direction: column; align-items: center; justify-content: center; padding: 40px 24px; text-align: center; }
.guest-icon { width: 58px; height: 58px; margin-bottom: 17px; border-radius: 18px; }
.guest-state h1 { margin: 0; color: var(--text-primary); font-size: 21px; }
.guest-state > p { max-width: 390px; margin: 10px 0 22px; color: var(--text-muted); font-size: 14px; line-height: 1.7; }
.guest-action { gap: 9px; padding-inline: 18px; text-decoration: none; }

.danger-card {
  padding: 21px;
  border: 1px solid color-mix(in srgb, var(--state-error) 35%, var(--border-default));
  border-radius: var(--radius-xl);
  background: var(--bg-card);
}
.danger-section-icon { color: var(--state-error); background: var(--red-bg); }
.danger-copy { margin: -8px 0 14px; color: var(--text-muted); font-size: 12px; line-height: 1.6; }
.danger-card label { display: block; margin-bottom: 7px; color: var(--text-secondary); font-size: 12px; font-weight: 600; }
.danger-card input { width: 100%; height: 42px; padding: 0 12px; border-radius: var(--radius-md); }
.danger-button { width: 100%; min-height: 40px; margin-top: 14px; border: 1px solid var(--state-error); border-radius: var(--radius-md); background: transparent; color: var(--state-error); font-size: 13px; font-weight: 650; cursor: pointer; }
.danger-button:hover:not(:disabled) { background: var(--red-bg); }
.danger-button:disabled { opacity: .55; cursor: not-allowed; }

@media (max-width: 820px) {
  .profile-shell { padding: 28px 22px 48px; }
  .profile-layout { grid-template-columns: minmax(0, 1.15fr) minmax(270px, .85fr); gap: 14px; }
  .profile-card, .security-card { padding: 20px; }
  .form-grid { column-gap: 12px; }
}
@media (max-width: 680px) {
  .profile-shell { padding: 24px 16px 40px; }
  .profile-page { gap: 18px; }
  .page-heading { align-items: flex-start; }
  .heading-tag { margin-top: 5px; }
  .profile-hero { min-height: 128px; gap: 14px; padding: 20px 17px; }
  .avatar-button { width: 72px; height: 72px; }
  .avatar-placeholder { font-size: 23px; }
  .hero-copy h2 { font-size: 17px; }
  .hero-email { font-size: 11px; }
  .hero-action { gap: 8px; }
  .account-badge { padding: 5px 8px; font-size: 10px; }
  .avatar-action { min-height: 32px; padding: 0 9px; font-size: 11px; }
  .profile-layout { grid-template-columns: 1fr; }
  .profile-card, .security-card { padding: 21px 18px; }
  .security-column { gap: 12px; }
}
@media (max-width: 430px) {
  .profile-shell { padding: 21px 13px 32px; }
  .page-heading { gap: 8px; }
  .eyebrow { font-size: 9px; }
  .page-heading h1 { font-size: 25px; }
  .page-subtitle { max-width: 245px; font-size: 12px; }
  .heading-tag { gap: 5px; padding: 7px 8px; font-size: 10px; }
  .profile-hero { flex-wrap: wrap; gap: 11px; padding: 16px 14px 21px; }
  .avatar-button { width: 64px; height: 64px; }
  .avatar-camera { width: 24px; height: 24px; }
  .hero-copy { flex-basis: calc(100% - 84px); }
  .hero-copy h2 { font-size: 16px; }
  .hero-action { width: 100%; flex-direction: row; align-items: center; justify-content: space-between; padding-left: 75px; }
  .avatar-message { right: 14px; bottom: 2px; font-size: 10px; }
  .form-grid { grid-template-columns: 1fr; row-gap: 15px; }
  .form-group-wide { grid-column: auto; }
  .form-footer { align-items: stretch; flex-direction: column-reverse; }
  .save-button { width: 100%; }
}
</style>
