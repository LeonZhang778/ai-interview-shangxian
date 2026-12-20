<template>
  <div id="app">
    <div v-if="route.name !== 'LiveInterview'" class="top-sticky" :class="{ 'nav-hidden': navHidden, 'landing-nav': route.path === '/', 'nav-focus-mode': inInterview }">
      <AnnouncementBanner />
      <nav class="navbar" v-if="authStore.token">
        <div class="nav-content">
          <router-link to="/" class="nav-logo">
            <img src="/site-logo.png" class="nav-logo-image" alt="智面 AI" />
            <span class="nav-logo-text">智面</span>
          </router-link>
          <button v-if="!inInterview" class="nav-toggle" @click="toggleMobileMenu()" :aria-expanded="mobileMenuOpen" aria-label="菜单">
            <span></span><span></span><span></span>
          </button>
          <span v-if="inInterview" class="nav-focus-tag">面试进行中</span>
          <div v-if="!inInterview" class="nav-links" :class="{ 'mobile-open': mobileMenuOpen }">
            <router-link to="/dashboard" class="nav-primary-link" :class="{ active: route.name !== 'Report' && isNavGroupActive(['/dashboard', '/resume/upload', '/interview']) }">练习</router-link>
            <div class="nav-group review-nav" :class="{ active: activeReview }">
              <router-link to="/analysis" class="nav-primary-link" @click="closeNavigation">复盘</router-link>
              <button ref="reviewToggle" class="review-toggle" aria-label="复盘菜单" aria-controls="review-menu"
                :aria-expanded="openNavMenu === 'review'" @click="toggleNavMenu('review')">
                <BaseIcon name="chevron-down" :size="15" />
              </button>
              <div v-if="openNavMenu === 'review'" id="review-menu" class="nav-menu">
                <router-link v-for="item in reviewLinks" :key="item.path" :to="item.path"
                  :class="{ selected: item === activeReview }" @click="closeNavigation">
                  <BaseIcon :name="item.icon" :size="17" />{{ item.title }}
                </router-link>
              </div>
            </div>
            <details class="nav-group" :open="openNavMenu === 'community'" :class="{ active: isNavGroupActive(['/experiences', '/my/experiences', '/collections']) }">
              <summary @click.prevent="toggleNavMenu('community')">社区</summary>
              <div class="nav-menu">
                <router-link to="/experiences">面经广场</router-link>
                <router-link to="/my/experiences">我的投稿</router-link>
                <router-link to="/collections">我的收藏</router-link>
              </div>
            </details>
            <details class="nav-group" :open="openNavMenu === 'more'" :class="{ active: isNavGroupActive(['/image-studio', '/media-tools']) }">
              <summary @click.prevent="toggleNavMenu('more')">更多</summary>
              <div class="nav-menu">
                <router-link to="/image-studio">AI 绘图</router-link>
                <router-link to="/media-tools">媒体工具</router-link>
              </div>
            </details>
            <div class="nav-utilities">
              <router-link to="/notifications" class="nav-bell-link" :aria-label="unreadCount ? `消息通知，${unreadCount} 条未读` : '消息通知'" title="消息通知">
                <span class="bell-icon"><img :src="siteIcon('notification-bell')" class="bell-icon-img" alt="" /></span>
                <span class="utility-label">消息</span>
                <span v-if="unreadCount > 0" class="bell-badge">{{ unreadCount > 99 ? '99+' : unreadCount }}</span>
              </router-link>
              <ThemeToggle />
              <details class="nav-account" :open="openNavMenu === 'account'">
                <summary @click.prevent="toggleNavMenu('account')">
                  <img v-if="authStore.userAvatar && !avatarError" :src="authStore.userAvatar" class="nav-avatar" alt="" @error="avatarError = true" />
                  <span v-else class="nav-avatar-placeholder"><img :src="siteIcon('user-avatar')" class="nav-avatar-img" alt="" /></span>
                  <span class="account-name">{{ authStore.userName || '个人中心' }}</span>
                </summary>
                <div class="nav-menu account-menu">
                  <router-link to="/profile">个人资料</router-link>
                  <router-link to="/feedbacks">我的反馈</router-link>
                  <button class="btn-logout" @click="logout">退出登录</button>
                </div>
              </details>
            </div>
          </div>
        </div>
      </nav>
      <nav class="navbar" v-else>
        <div class="nav-content">
          <router-link to="/" class="nav-logo">
            <img src="/site-logo.png" class="nav-logo-image" alt="智面 AI" />
            <span class="nav-logo-text">智面</span>
          </router-link>
          <button class="nav-toggle" @click="toggleMobileMenu()" :aria-expanded="mobileMenuOpen" aria-label="菜单">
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

    <div v-if="authStore.isGuest && route.name !== 'LiveInterview'" class="guest-banner">
      <span>游客模式</span>，<router-link to="/register">注册账号</router-link> 可永久保存面试记录
    </div>

    <router-view :key="['Report', 'LiveInterview'].includes(route.name) ? route.path : undefined" />
    <BugReportBanner v-if="showBugReport" />
  </div>
</template>

<script setup>
import BaseIcon from './components/BaseIcon.vue'
import { computed, onMounted, ref, onUnmounted, watch } from 'vue'
import { useAuthStore } from './stores/auth'
import BugReportBanner from './components/BugReportBanner.vue'
import AnnouncementBanner from './components/AnnouncementBanner.vue'
import ThemeToggle from './components/ThemeToggle.vue'
import { useTheme } from './composables/useTheme'
import { useRouter, useRoute } from 'vue-router'
import { getProfile } from './api/user'
import { getUnreadCount } from './api/notification'
import { siteIcon } from './utils/siteIcons'

const authStore = useAuthStore()
const router = useRouter()
const route = useRoute()
const avatarError = ref(false)
const unreadCount = ref(0)
let unreadTimer = null

// 导航栏滚动收起 / 手机端汉堡菜单
const navHidden = ref(false)
const mobileMenuOpen = ref(false)
const openNavMenu = ref(null)
const reviewToggle = ref(null)
const reviewLinks = [
  { path: '/analysis', title: '复盘总览', icon: 'dashboard' },
  { path: '/analysis/history', title: '面试记录', icon: 'history' },
  { path: '/analysis/weaknesses', title: '薄弱知识点', icon: 'target' },
  { path: '/mistakes', title: '我的错题', icon: 'clipboard' },
  { path: '/learning-notes', title: '学习笔记', icon: 'notebook' },
  { path: '/flashcards', title: '闪卡复习', icon: 'repeat' },
]
const activeReview = computed(() => {
  if (route.name === 'Report') return reviewLinks[1]
  if (route.name === 'LearningNoteEdit' && route.query.type === 'mistake') return reviewLinks[3]
  return reviewLinks.find(({ path }) => path === '/analysis' ? route.path === path : isNavGroupActive([path]))
})
function closeNavigation() {
  mobileMenuOpen.value = false
  openNavMenu.value = null
}
function toggleMobileMenu() {
  mobileMenuOpen.value = !mobileMenuOpen.value
  openNavMenu.value = mobileMenuOpen.value && reviewToggle.value ? 'review' : null
}
function dismissNavigation(event) {
  if (!event.target.closest('.nav-links, .nav-toggle')) closeNavigation()
  // 移动菜单中的子项会占据布局空间，按下时折叠会让目标移出点击位置。
  else if (!mobileMenuOpen.value && !event.target.closest('.review-nav') && openNavMenu.value === 'review') openNavMenu.value = null
}
function handleEscape(event) {
  if (event.key !== 'Escape') return
  if (openNavMenu.value === 'review' && !mobileMenuOpen.value) reviewToggle.value?.focus()
  closeNavigation()
}
let lastScrollY = 0

function handleScroll() {
  const y = window.scrollY
  // 顶部区域：始终显示
  if (y < 80) {
    navHidden.value = false
  } else if (y > lastScrollY + 8) {
    // 向下滚动：收起
    navHidden.value = true
    closeNavigation()
  } else if (y < lastScrollY - 8) {
    // 向上滚动：展开
    navHidden.value = false
  }
  lastScrollY = y
}

// 路由切换时关闭导航菜单
watch(() => route.path, () => {
  mobileMenuOpen.value = false
  openNavMenu.value = null
})

function toggleNavMenu(menu) {
  openNavMenu.value = openNavMenu.value === menu ? null : menu
}

useTheme()

const showBugReport = computed(() => route.path !== '/' && !route.path.startsWith('/interview/') && route.name !== 'MistakePractice')
// 面试进行中进入专注模式：收起全局导航与离开入口，只保留品牌与进度，
// 避免 50 分钟面试流程里始终暴露 5 个离开入口（其余页面照常显示导航）。
const inInterview = computed(() => /^\/interview\/[^/]+$/.test(route.path) && route.path !== '/interview')

function isNavGroupActive(paths) {
  return paths.some(path => route.path === path || route.path.startsWith(`${path}/`))
}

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
  document.addEventListener('pointerdown', dismissNavigation)
  document.addEventListener('keydown', handleEscape)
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
  document.removeEventListener('pointerdown', dismissNavigation)
  document.removeEventListener('keydown', handleEscape)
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
  /* 与 --bg(#fafafa) 同色的半透明版本，保持中性 */
  background: rgba(250, 250, 250, 0.88);
}

/* 首页专属导航：配色由全局 token 统一提供（中性底 / 近黑字），
   这里只保留首页独有的排版与浮层细节，避免与全局 token 重复维护、两处漂移。 */
.top-sticky.landing-nav .navbar {
  border-bottom-color: var(--border-default);
}
.top-sticky.landing-nav .nav-logo-text {
  font-family: "Noto Serif SC", "Songti SC", "STSong", serif;
  font-weight: 600;
  letter-spacing: 0.02em;
}
.top-sticky.landing-nav .nav-menu {
  background: var(--bg);
  border-color: var(--border-default);
  box-shadow: var(--shadow-lg);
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
  gap: clamp(4px, 0.7vw, 12px);
  flex: 1 1 auto;
  min-width: 0;
  font-size: 14px;
  flex-wrap: nowrap;
  justify-content: flex-end;
}

.nav-group,
.nav-account {
  position: relative;
  flex: 0 0 auto;
}

.nav-primary-link {
  display: flex;
  min-height: 36px;
  align-items: center;
  padding: 0 12px;
  border-radius: var(--radius-md);
  color: var(--text-secondary);
  font-weight: 500;
  white-space: nowrap;
}
.nav-primary-link:hover,
.nav-primary-link.active {
  color: var(--accent-primary);
  background: var(--accent-tint);
  font-weight: 600;
  box-shadow: inset 0 -2px 0 var(--accent-primary);
}

/* 面试进行中：收起全局导航与离开入口，只保留品牌 + 状态标签 */
.top-sticky.nav-focus-mode .navbar {
  background: color-mix(in srgb, var(--bg-card) 92%, transparent);
}
.nav-focus-tag {
  margin-left: auto;
  display: inline-flex;
  align-items: center;
  gap: 6px;
  padding: 5px 12px;
  border: 1px solid color-mix(in srgb, var(--accent-primary) 26%, transparent);
  border-radius: 999px;
  background: var(--accent-tint);
  color: var(--accent-primary);
  font-size: 12px;
  font-weight: 600;
  white-space: nowrap;
}
.nav-focus-tag::before {
  content: '';
  width: 6px;
  height: 6px;
  border-radius: 50%;
  background: var(--accent-primary);
}

.nav-group summary,
.nav-account summary {
  display: flex;
  min-height: 36px;
  align-items: center;
  gap: 7px;
  padding: 0 10px;
  border-radius: var(--radius-md);
  color: var(--text-secondary);
  cursor: pointer;
  list-style: none;
  white-space: nowrap;
  transition: color 0.2s ease, background-color 0.2s ease;
}

.nav-group summary::-webkit-details-marker,
.nav-account summary::-webkit-details-marker {
  display: none;
}

.nav-group summary::after,
.nav-account summary::after {
  width: 6px;
  height: 6px;
  border-right: 1.5px solid currentColor;
  border-bottom: 1.5px solid currentColor;
  content: "";
  transform: rotate(45deg) translateY(-2px);
  transition: transform 0.18s ease;
}

.nav-group[open] summary::after,
.nav-account[open] summary::after {
  transform: rotate(225deg) translate(-1px, -1px);
}

.nav-group summary:hover,
.nav-group.active summary,
.nav-account summary:hover {
  color: var(--accent-primary);
  background: var(--bg-hover);
}

.nav-menu {
  position: absolute;
  z-index: 120;
  top: calc(100% + 8px);
  left: 0;
  min-width: 176px;
  padding: 6px;
  border: 1px solid var(--border-default);
  border-radius: var(--radius-md);
  background: var(--bg-surface);
  box-shadow: var(--shadow-md);
}

.nav-menu a {
  display: block;
  padding: 9px 10px;
  border-radius: var(--radius-sm);
  color: var(--text-secondary);
  white-space: nowrap;
  transition: color 0.18s ease, background-color 0.18s ease;
}

.nav-menu a:hover,
.nav-menu a.router-link-active {
  color: var(--accent-primary);
  background: var(--bg-hover);
}

.nav-utilities {
  display: flex;
  align-items: center;
  gap: clamp(6px, 0.6vw, 10px);
  flex: 0 0 auto;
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
  overflow: hidden;
  font-size: 14px;
}

.nav-avatar-img {
  width: 100%;
  height: 100%;
  object-fit: cover;
}

.nav-account summary { gap: 6px; padding-inline: 7px; }
.account-name { max-width: 110px; overflow: hidden; text-overflow: ellipsis; font-size: 13px; }
.account-menu { right: 0; left: auto; min-width: 150px; }
.account-menu .btn-logout { width: 100%; margin-top: 3px; text-align: left; }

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
  gap: 5px;
  padding: 7px 8px;
  border-radius: var(--radius-md);
  color: var(--text-secondary);
  text-decoration: none;
}
.nav-bell-link:hover { color: var(--text-primary); background: var(--bg-hover); }
.utility-label { font-size: 12px; }

.bell-icon {
  display: flex;
  align-items: center;
  font-size: 18px;
}

.bell-icon-img {
  width: 18px;
  height: 18px;
  object-fit: contain;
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
  transition: color 0.2s ease, background-color 0.2s ease, border-color 0.2s ease;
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
    max-height: calc(100vh - 72px);
    padding: 10px 14px 16px;
    overflow-y: auto;
    overscroll-behavior: contain;
    pointer-events: auto;
  }
  .nav-group,
  .nav-account { width: 100%; }
  .nav-primary-link { min-height: 42px; width: 100%; padding-inline: 8px; border-bottom: 1px solid var(--border-default); border-radius: 0; }
  .nav-group summary,
  .nav-account summary { min-height: 42px; width: 100%; padding-inline: 8px; border-bottom: 1px solid var(--border-default); border-radius: 0; }
  .nav-menu,
  .account-menu { position: static; min-width: 0; padding: 2px 0 6px 10px; border: 0; border-radius: 0; background: transparent; box-shadow: none; }
  .nav-menu a { padding: 9px 10px; }
  .nav-utilities { flex-direction: column; align-items: stretch; gap: 0; }
  .nav-utilities > .nav-bell-link,
  .nav-utilities > .theme-toggle { min-height: 42px; width: 100%; padding: 9px 8px; border-bottom: 1px solid var(--border-default); }
  .nav-utilities > .theme-toggle { justify-content: flex-start; }
  .nav-utilities .nav-account summary { border-bottom: 0; }
  .account-menu .btn-logout { width: 100%; padding: 9px 10px; }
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
.review-nav { display:flex; flex-wrap:wrap; align-items:center; border-radius:var(--radius-md); }
.review-nav .nav-primary-link { box-shadow:none; padding-right:3px; flex:1; }
.review-toggle { display:grid; place-items:center; width:30px; height:36px; background:none; color:var(--text-secondary); border:0; cursor:pointer; }
.review-toggle[aria-expanded=true] svg { transform:rotate(180deg); }
.review-nav.active, .review-nav:hover { background:var(--accent-tint); }
.review-nav.active > :is(a, button), .review-toggle:hover { color:var(--accent-primary); }
#review-menu a { display:flex; align-items:center; gap:11px; color:var(--text-secondary); background:none; }
#review-menu a:hover { background:var(--bg-hover); }
#review-menu a.selected { color:var(--accent-primary); background:var(--accent-tint); font-weight:600; }
@media (max-width:900px) {
  .review-nav.active, .review-nav:hover { background:none; }
  .review-toggle { width:44px; height:44px; }
  #review-menu { width:100%; }
  #review-menu a { min-height:42px; }
}
</style>
