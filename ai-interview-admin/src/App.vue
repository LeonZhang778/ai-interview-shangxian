<template>
  <div class="admin-layout" v-if="authStore.isLoggedIn">
    <aside class="sidebar">
      <div class="sidebar-logo">
        <img src="/site-logo.png" class="logo-icon" alt="智面" />
        <span class="logo-text">智面</span>
      </div>
      <div class="sidebar-subtitle">后台管理</div>
      <nav class="sidebar-nav">
        <router-link to="/" exact-active-class="active">
          <img :src="siteIcon('dashboard')" class="nav-icon" alt="" /> 数据概览
        </router-link>
        <router-link v-if="authStore.role === 'superadmin'" to="/users" active-class="active">
          <img :src="siteIcon('users')" class="nav-icon" alt="" /> 用户管理
        </router-link>
        <router-link v-if="authStore.role === 'superadmin'" to="/interviews" active-class="active">
          <img :src="siteIcon('interviews')" class="nav-icon" alt="" /> 面试记录
        </router-link>
        <router-link v-if="authStore.role === 'superadmin'" to="/resumes" active-class="active">
          <img :src="siteIcon('resumes')" class="nav-icon" alt="" /> 简历管理
        </router-link>
        <router-link v-if="authStore.role === 'superadmin'" to="/ai-providers" active-class="active">
          <img :src="siteIcon('ai-providers')" class="nav-icon" alt="" /> AI 服务配置
        </router-link>
        <router-link v-if="authStore.role === 'superadmin'" to="/media-tasks" active-class="active">
          <img :src="siteIcon('media-tasks')" class="nav-icon" alt="" /> 媒体任务
        </router-link>
        <router-link to="/admins" active-class="active">
          <img :src="siteIcon('admins')" class="nav-icon" alt="" /> {{ authStore.role === 'superadmin' ? '管理员管理' : '我的账号' }}
        </router-link>
        <router-link to="/announcements" active-class="active">
          <img :src="siteIcon('announcements')" class="nav-icon" alt="" /> 公告管理
        </router-link>
        <router-link v-if="authStore.role === 'superadmin'" to="/settings" active-class="active">
          <img :src="siteIcon('settings')" class="nav-icon" alt="" /> 系统设置
        </router-link>
        <router-link to="/feedbacks" active-class="active">
          <img :src="siteIcon('feedbacks')" class="nav-icon" alt="" /> 用户反馈
        </router-link>
        <router-link v-if="authStore.role === 'superadmin'" to="/audit-logs" active-class="active">
          <img :src="siteIcon('audit-logs')" class="nav-icon" alt="" /> 操作日志
        </router-link>
        <router-link to="/experiences" active-class="active">
          <img :src="siteIcon('experiences')" class="nav-icon" alt="" /> 面经管理
        </router-link>
        <router-link v-if="authStore.role === 'superadmin'" to="/waiting-list" active-class="active">
          <img :src="siteIcon('waiting-list')" class="nav-icon" alt="" /> 候选名单
        </router-link>
      </nav>
      <div class="sidebar-footer">
        <span class="sidebar-email">{{ authStore.email }}</span>
        <button class="theme-toggle" type="button" @click="toggleTheme">
          {{ isDark ? '浅色模式' : '深色模式' }}
        </button>
        <button class="logout-btn" type="button" @click="logout">退出登录</button>
      </div>
    </aside>
    <main class="main-content">
      <router-view />
    </main>
  </div>
  <router-view v-else />
</template>

<script setup>
import { ref, onMounted } from 'vue'
import { useAuthStore } from './stores/auth'
import { useRouter } from 'vue-router'
import { authApi } from './api'
import { siteIcon } from './utils/siteIcons'
const authStore = useAuthStore()
const router = useRouter()
const isDark = ref(false)

function applyTheme() {
  const theme = isDark.value ? 'dark' : 'light'
  document.documentElement.dataset.theme = theme
  localStorage.setItem('admin-theme', theme)
}

function toggleTheme() {
  isDark.value = !isDark.value
  applyTheme()
}

onMounted(() => {
  isDark.value = localStorage.getItem('admin-theme') === 'dark'
  applyTheme()
  if (authStore.token) {
    authApi.me().then(info => authStore.setAdminInfo(info)).catch(() => {})
  }
})

async function logout() { await authStore.logout(); router.push('/login') }
</script>

<style scoped>
.admin-layout { display: flex; min-height: 100vh; }

.sidebar {
  width: 230px;
  background: var(--admin-bg-sidebar);
  color: var(--admin-text-sidebar-active);
  padding: 24px 16px;
  display: flex;
  flex-direction: column;
  position: fixed;
  top: 0; left: 0; bottom: 0;
  overflow: hidden;
}

.sidebar-logo {
  font-size: 22px;
  font-weight: 700;
  position: relative;
  display: flex;
  align-items: center;
  gap: 6px;
}

.logo-icon {
  width: 34px;
  height: 34px;
  border-radius: 50%;
  object-fit: cover;
  -webkit-text-fill-color: initial;
}

.logo-text {
  color: var(--admin-text-sidebar-active);
}

.sidebar-subtitle {
  font-size: 12px;
  color: var(--admin-text-sidebar);
  margin-bottom: 32px;
  position: relative;
}

.sidebar-nav {
  display: flex;
  flex-direction: column;
  gap: 4px;
  flex: 1;
  position: relative;
}

.sidebar-nav a {
  padding: 11px 14px;
  border-radius: var(--admin-radius-md);
  color: var(--admin-text-sidebar);
  font-size: 14px;
  transition: background 0.15s, color 0.15s;
  display: flex;
  align-items: center;
  gap: 10px;
}

.sidebar-nav a:hover {
  background: var(--admin-bg-sidebar-hover);
  color: var(--admin-text-sidebar-active);
}

.sidebar-nav a.active {
  background: var(--admin-bg-sidebar-active);
  color: var(--admin-text-sidebar-active);
}

.nav-icon {
  width: 18px;
  height: 18px;
  flex: 0 0 auto;
  object-fit: contain;
}

.sidebar-footer {
  font-size: 12px;
  color: var(--admin-text-sidebar);
  border-top: 1px solid var(--admin-border);
  padding-top: 16px;
  position: relative;
}

.sidebar-email {
  display: block;
  overflow: hidden;
  text-overflow: ellipsis;
  white-space: nowrap;
}

.theme-toggle {
  display: flex;
  align-items: center;
  justify-content: center;
  gap: 6px;
  width: 100%;
  margin-top: 10px;
  padding: 8px;
  border-radius: var(--admin-radius-md);
  background: var(--admin-primary-soft);
  color: var(--admin-primary);
  border: 1px solid var(--admin-primary);
}

.theme-toggle:hover {
  background: var(--admin-primary);
  color: var(--admin-primary-contrast);
  border-color: var(--admin-primary);
}

.logout-btn {
  display: block;
  width: 100%;
  margin-top: 8px;
  padding: 8px;
  border-radius: var(--admin-radius-md);
  font-size: 13px;
  background: var(--admin-primary-soft);
  color: var(--admin-primary);
  border: 1px solid var(--admin-primary);
  cursor: pointer;
  transition: background 0.15s, color 0.15s, border-color 0.15s;
}

.logout-btn:hover {
  background: var(--admin-primary);
  color: var(--admin-primary-contrast);
  border-color: var(--admin-primary);
}

.main-content {
  margin-left: 230px;
  flex: 1;
  padding: 28px;
  background: var(--admin-bg-page);
}

@media (max-width: 768px) {
  .admin-layout {
    display: block;
  }

  .sidebar {
    position: relative;
    top: auto;
    left: auto;
    bottom: auto;
    width: 100%;
    min-height: 0;
    height: auto;
    padding: 16px;
    overflow: visible;
  }

  .sidebar-logo {
    justify-content: center;
  }

  .sidebar-subtitle {
    margin-bottom: 16px;
    text-align: center;
  }

  .sidebar-nav {
    display: grid;
    grid-template-columns: repeat(2, minmax(0, 1fr));
    gap: 4px;
    flex: none;
  }

  .sidebar-nav a {
    padding: 9px 10px;
    font-size: 12px;
  }

  .sidebar-footer {
    display: grid;
    grid-template-columns: 1fr 1fr;
    gap: 8px;
    margin-top: 16px;
  }

  .sidebar-email {
    grid-column: 1 / -1;
  }

  .theme-toggle,
  .logout-btn {
    margin-top: 0;
  }

  .main-content {
    width: 100%;
    min-width: 0;
    margin-left: 0;
    padding: 16px;
    overflow-x: hidden;
  }
}
</style>
