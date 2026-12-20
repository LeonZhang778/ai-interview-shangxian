import { createRouter, createWebHistory } from 'vue-router'
import { useAuthStore } from '../stores/auth'
import { trackPageView } from '../utils/tracker'

const routes = [
  { path: '/', name: 'Landing', component: () => import('../views/Landing.vue') },
  { path: '/login', name: 'Login', component: () => import('../views/Login.vue') },
  { path: '/register', name: 'Register', component: () => import('../views/Register.vue') },
  { path: '/forgot-password', name: 'ForgotPassword', component: () => import('../views/ForgotPassword.vue') },
  { path: '/waiting-list', name: 'WaitingList', component: () => import('../views/WaitingList.vue') },
  { path: '/waiting-list/verify', redirect: to => ({ path: '/waiting-list', query: to.query }) },
  { path: '/dashboard', name: 'Dashboard', component: () => import('../views/Dashboard.vue'), meta: { auth: true } },
  { path: '/resume/upload', name: 'ResumeUpload', component: () => import('../views/ResumeUpload.vue'), meta: { auth: true } },
  { path: '/interview/:id', name: 'Interview', component: () => import('../views/Interview.vue'), meta: { auth: true } },
  { path: '/interview/:id/live', name: 'LiveInterview', component: () => import('../views/LiveInterview.vue'), meta: { auth: true } },
  { path: '/interview/:id/report', name: 'Report', component: () => import('../views/Report.vue'), meta: { auth: true } },
  { path: '/profile', name: 'Profile', component: () => import('../views/Profile.vue'), meta: { auth: true } },
  { path: '/experiences', name: 'Experiences', component: () => import('../views/Experiences.vue') },
  { path: '/experiences/submit', name: 'ExperienceSubmit', component: () => import('../views/ExperienceSubmit.vue'), meta: { auth: true } },
  { path: '/my/experiences', name: 'MyExperiences', component: () => import('../views/MyExperiences.vue'), meta: { auth: true } },
  { path: '/my/experiences/:id/edit', name: 'EditExperience', component: () => import('../views/ExperienceSubmit.vue'), meta: { auth: true } },
  { path: '/experiences/:id', name: 'ExperienceDetail', component: () => import('../views/ExperienceDetail.vue') },
  { path: '/image-studio', name: 'ImageStudio', component: () => import('../views/ImageStudio.vue'), meta: { auth: true } },
  {
    path: '/media-tools',
    component: () => import('../views/MediaTools.vue'),
    meta: { auth: true },
    redirect: '/media-tools/convert',
    children: [
      { path: 'convert', name: 'MediaConvert', component: () => import('../views/media/ConvertTool.vue'), meta: { auth: true } },
      { path: 'compress', name: 'MediaCompress', component: () => import('../views/media/CompressTool.vue'), meta: { auth: true } },
      { path: 'trim', name: 'MediaTrim', component: () => import('../views/media/TrimTool.vue'), meta: { auth: true } },
      { path: 'extract-audio', name: 'MediaExtractAudio', component: () => import('../views/media/ExtractAudioTool.vue'), meta: { auth: true } },
      { path: 'audio-convert', name: 'MediaAudioConvert', component: () => import('../views/media/AudioConvertTool.vue'), meta: { auth: true } },
      { path: 'gif', name: 'MediaGif', component: () => import('../views/media/GifTool.vue'), meta: { auth: true } },
      { path: 'merge', name: 'MediaMerge', component: () => import('../views/media/MergeTool.vue'), meta: { auth: true } },
{ path: 'watermark', name: 'MediaWatermark', component: () => import('../views/media/WatermarkTool.vue'), meta: { auth: true } },
      { path: 'redact', name: 'MediaRedact', component: () => import('../views/media/RedactTool.vue'), meta: { auth: true } },
    ]
  },
  { path: '/announcements', name: 'Announcements', component: () => import('../views/Announcements.vue') },
  { path: '/announcements/:id', name: 'AnnouncementDetail', component: () => import('../views/AnnouncementDetail.vue') },
  { path: '/feedbacks', name: 'MyFeedbacks', component: () => import('../views/MyFeedbacks.vue'), meta: { auth: true } },
  { path: '/collections', name: 'MyCollections', component: () => import('../views/MyCollections.vue'), meta: { auth: true } },
  { path: '/learning-notes', name: 'LearningNotes', component: () => import('../views/LearningNotes.vue') },
  { path: '/learning-notes/edit/:id?', name: 'LearningNoteEdit', component: () => import('../views/LearningNoteEdit.vue'), meta: { auth: true } },
  { path: '/learning-notes/:id', name: 'LearningNoteDetail', component: () => import('../views/LearningNoteDetail.vue') },
  { path: '/flashcards', name: 'FlashcardReview', component: () => import('../views/FlashcardReview.vue'), meta: { auth: true } },
  { path: '/mistakes/:messageId(\\d+)/practice', name: 'MistakePractice', component: () => import('../views/MistakePractice.vue'), meta: { auth: true } },
  { path: '/mistakes', name: 'MistakeDashboard', component: () => import('../views/MistakeDashboard.vue'), meta: { auth: true } },
  { path: '/notifications', name: 'Notifications', component: () => import('../views/Notifications.vue'), meta: { auth: true } },
  { path: '/analysis/history', name: 'ReviewHistory', component: () => import('../views/Analysis.vue'), meta: { auth: true } },
  { path: '/analysis/weaknesses', name: 'ReviewWeaknesses', component: () => import('../views/Analysis.vue'), meta: { auth: true } },
  { path: '/analysis', name: 'Analysis', component: () => import('../views/Analysis.vue'), meta: { auth: true } },
  { path: '/privacy', name: 'Privacy', component: () => import('../views/Privacy.vue') },
  { path: '/terms', name: 'Terms', component: () => import('../views/Terms.vue') },
  { path: '/shared/:token', name: 'SharedReport', component: () => import('../views/SharedReport.vue') },
  { path: '/:pathMatch(.*)*', name: 'NotFound', component: () => import('../views/NotFound.vue') }
]

const router = createRouter({
  history: createWebHistory(),
  scrollBehavior(to, from, savedPosition) {
    const reviewRoutes = ['Analysis', 'ReviewHistory', 'ReviewWeaknesses', 'Report', 'MistakeDashboard', 'MistakePractice']
    if (to.path !== from.path && [to.name, from.name].some(name => reviewRoutes.includes(name))) {
      return savedPosition || { top: 0 }
    }
  },
  routes
})

// 需要登录才能访问的页面：未登录时跳转登录页，并记住来源以便登录后跳回。
// 注意：游客模式（/auth/guest）同样会拿到 token，因此 isLoggedIn 为 true，
// 游客不会被这里拦截；如需限制游客访问，应另用 to.meta.guestBlocked 标记。
router.beforeEach((to) => {
  const authStore = useAuthStore()
  if (to.meta.auth && !authStore.isLoggedIn) {
    return {
      path: '/login',
      query: to.fullPath === '/' ? {} : { redirect: to.fullPath }
    }
  }
  return true
})

router.afterEach((to, from, failure) => {
  if (!failure) trackPageView(to.matched.at(-1)?.path || '/unknown')
})

export default router
