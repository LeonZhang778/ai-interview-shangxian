import { defineStore } from 'pinia'
import { ref, computed } from 'vue'
import { authApi } from '../api'

export const useAuthStore = defineStore('auth', () => {
  const token = ref(localStorage.getItem('admin_token') || '')
  const refreshTokenValue = ref(localStorage.getItem('admin_refresh_token') || '')
  const email = ref(localStorage.getItem('admin_email') || '')
  const adminId = ref(localStorage.getItem('admin_id') || '')
  const role = ref(localStorage.getItem('admin_role') || '')

  const isLoggedIn = computed(() => !!token.value)

  function setAuth(data) {
    token.value = data.access_token
    refreshTokenValue.value = data.refresh_token || ''
    email.value = data.email || ''
    adminId.value = data.id || ''
    role.value = data.role || ''
    localStorage.setItem('admin_token', data.access_token)
    if (data.refresh_token) localStorage.setItem('admin_refresh_token', data.refresh_token)
    localStorage.setItem('admin_email', email.value)
    localStorage.setItem('admin_id', adminId.value)
    localStorage.setItem('admin_role', role.value)
  }

  function setAdminInfo(info) {
    if (info.email) {
      email.value = info.email
      localStorage.setItem('admin_email', info.email)
    }
    if (info.id) {
      adminId.value = info.id
      localStorage.setItem('admin_id', info.id)
    }
    if (info.role) {
      role.value = info.role
      localStorage.setItem('admin_role', info.role)
    }
  }

  function updateToken(newToken) {
    token.value = newToken
    localStorage.setItem('admin_token', newToken)
  }

  async function logout() {
    if (refreshTokenValue.value) {
      try {
        await authApi.logout(refreshTokenValue.value)
      } catch (_) {}
    }
    token.value = ''
    refreshTokenValue.value = ''
    email.value = ''
    adminId.value = ''
    role.value = ''
    localStorage.removeItem('admin_token')
    localStorage.removeItem('admin_refresh_token')
    localStorage.removeItem('admin_email')
    localStorage.removeItem('admin_id')
    localStorage.removeItem('admin_role')
  }

  return { token, refreshToken: refreshTokenValue, email, adminId, role, isLoggedIn, setAuth, setAdminInfo, updateToken, logout }
})
