import api from './request'

export const authApi = {
  login: (email, password) => api.post('/auth/login', { email, password }),
  me: () => api.get('/auth/me'),
  refresh: (refreshToken) => api.post('/auth/refresh', { refresh_token: refreshToken }),
  logout: (refreshToken) => api.post('/auth/logout', { refresh_token: refreshToken })
}

export const userApi = {
  list: (params) => api.get('/users', { params }),
  stats: () => api.get('/users/stats'),
  toggleActive: (id) => api.put(`/users/${id}/toggle-active`),
  cleanupGuests: (days) => api.delete('/users/guests/cleanup', { params: { days } })
}

export const resumeApi = {
  list: (params) => api.get('/resumes', { params }),
  detail: (id) => api.get(`/resumes/${id}`),
  original: (id, signal) => api.get(`/resumes/${id}/original`, { responseType: 'blob', signal })
}

export const aiProviderApi = {
  list: (params) => api.get('/ai-providers', { params }),
  detail: (id) => api.get(`/ai-providers/${id}`),
  create: (data) => api.post('/ai-providers', data),
  update: (id, data) => api.put(`/ai-providers/${id}`, data),
  delete: (id) => api.delete(`/ai-providers/${id}`),
  testConnection: (data) => api.post('/ai-providers/test-connection', data),
  fetchModels: (data) => api.post('/ai-providers/fetch-models', data),
  addModel: (id, data) => api.post(`/ai-providers/${id}/add-model`, data),
  deactivateVoice: (id) => api.post(`/ai-providers/${id}/voice/deactivate`),
  checkVoice: (id) => api.post(`/ai-providers/${id}/voice/check`),
  testVoice: (id) => api.post(`/ai-providers/${id}/voice/test`),
  voiceTicket: (id) => api.post(`/ai-providers/${id}/voice/ticket`),
  activate: (id) => api.post(`/ai-providers/${id}/activate`)
}

export const mediaTaskApi = {
  list: (params) => api.get('/media/tasks', { params }),
  retry: (id) => api.post(`/media/tasks/${id}/retry`),
  terminate: (id) => api.post(`/media/tasks/${id}/terminate`)
}

export const interviewApi = {
  list: (params) => api.get('/interviews', { params }),
  detail: (id) => api.get(`/interviews/${id}`),
  delete: (id) => api.delete(`/interviews/${id}`)
}

export const adminApi = {
  list: (params) => api.get('/admins', { params }),
  detail: (id) => api.get(`/admins/${id}`),
  create: (data) => api.post('/admins', data),
  update: (id, data) => api.put(`/admins/${id}`, data),
  delete: (id) => api.delete(`/admins/${id}`),
  changePassword: (id, data) => api.post(`/admins/${id}/change-password`, data),
  resetPassword: (id, data) => api.post(`/admins/${id}/reset-password`, data)
}

export const waitingListApi = {
  list: (params) => api.get('/waiting-list', { params })
}

export const announcementApi = {
  list: (params) => api.get('/announcements', { params }),
  create: (data) => api.post('/announcements', null, { params: data }),
  update: (id, data) => api.put(`/announcements/${id}`, null, { params: data }),
  delete: (id) => api.delete(`/announcements/${id}`),
  togglePin: (id) => api.put(`/announcements/${id}/pin`),
  toggleStatus: (id, isActive) => api.put(`/announcements/${id}/status`, null, { params: { is_active: isActive } })
}

export const settingsApi = {
  list: () => api.get('/settings'),
  batchUpdate: (data) => api.put('/settings', data),
  updateSingle: (key, data) => api.put(`/settings/${key}`, data)
}

export const feedbackApi = {
  list: (params) => api.get('/feedbacks', { params }),
  stats: () => api.get('/feedbacks/stats'),
  updateStatus: (id, status) => api.put(`/feedbacks/${id}/status`, null, { params: { status } }),
  reply: (id, adminReply) => api.put(`/feedbacks/${id}/reply`, null, { params: { admin_reply: adminReply } })
}

export const auditLogApi = {
  list: (params) => api.get('/audit-logs', { params }),
  export: (params) => api.get('/audit-logs/export', { params, responseType: 'blob' })
}

export const analyticsApi = {
  overview: () => api.get('/analytics/overview'),
  userTrend: (days) => api.get('/analytics/user-trend', { params: { days } }),
  interviewTrend: (days) => api.get('/analytics/interview-trend', { params: { days } }),
  pageviewTrend: (days) => api.get('/analytics/pv-trend', { params: { days } }),
  geoDistribution: () => api.get('/analytics/geo-distribution'),
  activeUsers: () => api.get('/analytics/active-users')
}

export const experienceApi = {
  list: (params) => api.get('/experiences', { params }),
  detail: (id) => api.get(`/experiences/${id}`),
  review: (id, action) => api.put(`/experiences/${id}/review`, null, { params: { action } }),
  delete: (id) => api.delete(`/experiences/${id}`),
  batchReview: (ids, action) => api.post('/experiences/batch-review', { ids, action })
}
