<template>
  <div id="app">
    <div class="top-sticky" :class="{ 'nav-hidden': navHidden }">
      <AnnouncementBanner />
      <nav class="navbar" v-if="authStore.token">
        <div class="nav-content">
          <router-link to="/dashboard" class="nav-logo">
            <img src="/site-logo.png" class="nav-logo-image" alt="智面 AI" />
            <span class="nav-logo-text">智面</span>
          </router-link>
          <button class="nav-toggle" @click="mobileMenuOpen = !mobileMenuOpen" aria-label="菜单">
            <span></span><span></span><span></span>
          </button>
          <div class="nav-links" :class="{ 'mobile-open': mobileMenuOpen }">
            <router-link to="/experiences">面经广场</router-link>
            <router-link to="/learning-notes">学习笔记</router-link>
            <router-link to="/my/experiences">我的投稿</router-link>
            <router-link to="/collections">我的收藏</router-link>
            <router-link to="/image-studio">AI 绘图</router-link>
            <router-link to="/media-tools">媒体工具</router-link>
            <router-link to="/dashboard">面试记录</router-link>
            <router-link to="/analysis">面试分析</router-link>
            <router-link to="/resume/upload">上传简历</router-link>
            <router-link to="/feedbacks" title="我的反馈">我的反馈</router-link>
            <router-link to="/notifications" class="nav-bell-link" title="消息通知">
              <span class="bell-icon"><BaseIcon name="bell" :size="16" /></span>
              <span v-if="unreadCount > 0" class="bell-badge">{{ unreadCount > 99 ? '99+' : unreadCount }}</span>
            </router-link>
            <router-link to="/profile" class="nav-user-link">
              <img v-if="authStore.userAvatar && !avatarError" :src="authStore.userAvatar" class="nav-avatar" alt="avatar" @error="avatarError = true" />
              <span v-else class="nav-avatar-placeholder"><BaseIcon name="user" :size="16" /></span>
              <span>{{ authStore.userName || '个人中心' }}</span>
            </router-link>
            <ThemeToggle />
            <button class="btn-logout" @click="logout">退出</button>
          </div>
        </div>
      </nav>
      <nav class="navbar" v-else>
        <div class="nav-content">
          <router-link to="/" class="nav-logo">
            <img src="/site-logo.png" class="nav-logo-image" alt="智面 AI" />
            <span class="nav-logo-text">智面</span>
          </router-link>
          <button class="nav-toggle" @click="mobileMenuOpen = !mobileMenuOpen" aria-label="菜单">
            <span></span><span></span><span></span>
          </button>
          <div class="nav-links" :class="{ 'mobile-open': mobileMenuOpen }">
            <router-link to="/experiences">面经广场</router-link>
            <router-link to="/learning-notes">学习笔记</router-link>
            <router-link to="/login">登录</router-link>
            <router-link to="/register">注册</router-link>
            <ThemeToggle />
          </div>
        </div>
      </nav>
    </div>

    <div v-if="authStore.isGuest" class="guest-banner">
      <span>游客模式</span>，<router-link to="/register">注册账号</router-link> 可永久保存面试记录
    </div>

    <router-view />
    <BugReportBanner v-if="showBugReport" />
  </div>
</template>

<script setup>
import { computed, onMounted, ref, onUnmounted, watch } from 'vue'
import { useAuthStore } from './stores/auth'
import BugReportBanner from './components/BugReportBanner.vue'
import AnnouncementBanner from './components/AnnouncementBanner.vue'
import ThemeToggle from './components/ThemeToggle.vue'
import { useTheme } from './composables/useTheme'
import { useRouter, useRoute } from 'vue-router'
import { getProfile } from './api/user'
import { getUnreadCount } from './api/notification'
import BaseIcon from './components/BaseIcon.vue'

const authStore = useAuthStore()
const router = useRouter()
const route = useRoute()
const avatarError = ref(false)
const unreadCount = ref(0)
let unreadTimer = null

// 导航栏滚动收起 / 手机端汉堡菜单
const navHidden = ref(false)
const mobileMenuOpen = ref(false)
let lastScrollY = 0

function handleScroll() {
  const y = window.scrollY
  // 顶部区域：始终显示
  if (y < 80) {
    navHidden.value = false
  } else if (y > lastScrollY + 8) {
    // 向下滚动：收起
    navHidden.value = true
    mobileMenuOpen.value = false
  } else if (y < lastScrollY - 8) {
    // 向上滚动：展开
    navHidden.value = false
  }
  lastScrollY = y
}

// 路由切换时关闭手机端菜单
watch(() => route.path, () => {
  mobileMenuOpen.value = false
})

useTheme()

const showBugReport = computed(() => !route.path.startsWith('/interview/'))

async function fetchUnreadCount() {
  if (!authStore.token) return
  try {
    const data = await getUnreadCount()
    unreadCount.value = data.count
  } catch {
    // ignore
  }
}

onMounted(async () => {
  window.addEventListener('notifications-updated', fetchUnreadCount)
  window.addEventListener('scroll', handleScroll, { passive: true })
  if (authStore.token) {
    try {
      const data = await getProfile()
      authStore.setUserInfo(data)
      avatarError.value = false
    } catch {
      // ignore
    }
    fetchUnreadCount()
    unreadTimer = setInterval(fetchUnreadCount, 60000)
  }
})

onUnmounted(() => {
  if (unreadTimer) clearInterval(unreadTimer)
  window.removeEventListener('notifications-updated', fetchUnreadCount)
  window.removeEventListener('scroll', handleScroll)
})

async function logout() {
  await authStore.logout()
  router.push('/login')
}
</script>

<style scoped>
.top-sticky {
  position: sticky;
  top: 0;
  z-index: 100;
  transition: transform 0.2s ease;
}
.top-sticky.nav-hidden {
  transform: translateY(-100%);
}

.navbar {
  background: rgba(17, 17, 17, 0.82);
  backdrop-filter: blur(14px);
  -webkit-backdrop-filter: blur(14px);
  border-bottom: 1px solid var(--border-default);
  padding: 0 20px;
}
:root[data-theme="light"] .navbar {
  background: rgba(250, 250, 250, 0.85);
}

.nav-content {
  max-width: 1320px;
  margin: 0 auto;
  display: flex;
  align-items: center;
  justify-content: space-between;
  gap: 20px;
  height: 56px;
}

.nav-logo {
  display: flex;
  align-items: center;
  gap: 8px;
  flex: 0 0 auto;
  font-size: 18px;
  font-weight: 700;
}

.nav-logo-image {
  width: 34px;
  height: 34px;
  border-radius: 50%;
  object-fit: cover;
}

.nav-logo-text {
  white-space: nowrap;
  line-height: 1;
  color: var(--text-primary);
  font-weight: 600;
}

.nav-links {
  display: flex;
  align-items: center;
  gap: clamp(8px, 1vw, 16px);
  flex: 1 1 auto;
  min-width: 0;
  font-size: 14px;
  flex-wrap: nowrap;
  justify-content: flex-end;
}

.nav-links a {
  flex: 0 0 auto;
  white-space: nowrap;
  color: var(--text-secondary);
  transition: color 0.2s;
}

.nav-links a:hover {
  color: var(--text-primary);
  background: var(--bg-hover);
}

.nav-links a.router-link-active {
  color: var(--accent-primary);
  font-weight: 600;
}

.nav-user-link {
  color: var(--text-secondary);
  font-size: 13px;
  transition: color 0.2s;
  display: flex;
  align-items: center;
  gap: 6px;
}

.nav-user-link:hover {
  color: var(--text-primary);
}

.nav-avatar {
  width: 28px;
  height: 28px;
  border-radius: 50%;
  object-fit: cover;
}

.nav-avatar-placeholder {
  width: 28px;
  height: 28px;
  border-radius: 50%;
  background: var(--bg-hover);
  border: 1px solid var(--border-default);
  display: flex;
  align-items: center;
  justify-content: center;
  font-size: 14px;
}

.guest-banner {
  background: var(--bg-surface);
  color: var(--text-secondary);
  text-align: center;
  padding: 8px 16px;
  font-size: 13px;
  border-bottom: 1px solid var(--border-default);
}

.guest-banner a {
  color: var(--accent-primary);
  font-weight: 600;
  text-decoration: underline;
}

.nav-bell-link {
  position: relative;
  display: flex;
  align-items: center;
  text-decoration: none;
}

.bell-icon {
  font-size: 18px;
}

.bell-badge {
  position: absolute;
  top: -6px;
  right: -10px;
  min-width: 18px;
  height: 18px;
  padding: 0 5px;
  border-radius: var(--radius-sm);
  background: var(--text-primary);
  color: var(--bg-base);
  border: 1px solid var(--border-default);
  font-size: 11px;
  font-weight: 700;
  display: flex;
  align-items: center;
  justify-content: center;
  line-height: 1;
}

.btn-logout {
  flex: 0 0 auto;
  white-space: nowrap;
  padding: 6px 14px;
  font-size: 13px;
  background: var(--bg-hover);
  color: var(--text-secondary);
  border: 1px solid var(--border-default);
  border-radius: 6px;
  cursor: pointer;
  transition: all 0.2s;
}

.btn-logout:hover {
  background: var(--bg-hover);
  color: var(--text-primary);
  border-color: var(--border-hover);
}

.nav-toggle {
  display: none;
  flex-direction: column;
  gap: 4px;
  background: none;
  border: none;
  cursor: pointer;
  padding: 6px;
}
.nav-toggle span {
  width: 22px;
  height: 2px;
  background: var(--text-primary);
  border-radius: 2px;
  transition: transform 0.3s, opacity 0.2s;
}
.nav-toggle:hover span {
  background: var(--accent-light);
}

@media (max-width: 900px) {
  .navbar {
    padding: 8px 14px;
  }

  .nav-content {
    height: 48px;
    flex-direction: row;
    align-items: center;
  }

  .nav-toggle {
    display: flex;
    margin-left: auto;
  }

  .nav-links {
    position: absolute;
    top: 100%;
    left: 0;
    right: 0;
    flex-direction: column;
    align-items: stretch;
    gap: 0;
    background: var(--bg-surface);
    border-bottom: 1px solid var(--border-default);
    padding: 0 14px;
    max-height: 0;
    overflow: hidden;
    transition: max-height 0.3s ease, padding 0.3s ease;
    pointer-events: none;
  }
  .nav-links.mobile-open {
    max-height: 520px;
    padding: 10px 14px 16px;
    pointer-events: auto;
  }
  .nav-links a,
  .nav-links .btn-logout {
    padding: 10px 4px;
    border-bottom: 1px solid var(--border-default);
    width: 100%;
    text-align: left;
  }
  .nav-links a:last-of-type,
  .nav-links .btn-logout {
    border-bottom: none;
  }
}
</style>
