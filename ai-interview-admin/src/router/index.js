import { createRouter, createWebHistory } from 'vue-router'
import { useAuthStore } from '../stores/auth'
import { trackPageView } from '../utils/tracker'

const routes = [
  { path: '/login', name: 'Login', component: () => import('../views/Login.vue') },
  { path: '/', name: 'Dashboard', component: () => import('../views/Dashboard.vue'), meta: { auth: true } },
  { path: '/users', name: 'Users', component: () => import('../views/Users.vue'), meta: { auth: true, superadmin: true } },
  { path: '/interviews', name: 'Interviews', component: () => import('../views/Interviews.vue'), meta: { auth: true, superadmin: true } },
  { path: '/interviews/:id', name: 'InterviewDetail', component: () => import('../views/InterviewDetail.vue'), meta: { auth: true, superadmin: true } },
  { path: '/resumes', name: 'Resumes', component: () => import('../views/Resumes.vue'), meta: { auth: true, superadmin: true } },
  { path: '/ai-providers', name: 'AIProviders', component: () => import('../views/AIProviders.vue'), meta: { auth: true, superadmin: true } },
  { path: '/media-tasks', name: 'MediaTasks', component: () => import('../views/MediaTasks.vue'), meta: { auth: true, superadmin: true } },
  { path: '/admins', name: 'Admins', component: () => import('../views/Admins.vue'), meta: { auth: true } },
  { path: '/waiting-list', name: 'WaitingList', component: () => import('../views/WaitingList.vue'), meta: { auth: true, superadmin: true } },
  { path: '/announcements', name: 'Announcements', component: () => import('../views/Announcements.vue'), meta: { auth: true } },
  { path: '/settings', name: 'Settings', component: () => import('../views/Settings.vue'), meta: { auth: true, superadmin: true } },
  { path: '/feedbacks', name: 'Feedbacks', component: () => import('../views/Feedbacks.vue'), meta: { auth: true } },
  { path: '/audit-logs', name: 'AuditLogs', component: () => import('../views/AuditLogs.vue'), meta: { auth: true, superadmin: true } },
  { path: '/experiences', name: 'Experiences', component: () => import('../views/Experiences.vue'), meta: { auth: true } }
]

const router = createRouter({ history: createWebHistory('/admin/'), routes })

router.beforeEach((to, from, next) => {
  const authStore = useAuthStore()
  if (to.meta.auth && !authStore.isLoggedIn) next('/login')
  else if (to.meta.superadmin && authStore.role !== 'superadmin') next('/')
  else next()
})

router.afterEach((to, from, failure) => {
  if (!failure) trackPageView(to.matched.at(-1)?.path || '/unknown')
})

export default router
