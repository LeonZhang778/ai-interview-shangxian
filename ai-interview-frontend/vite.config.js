import { defineConfig, loadEnv } from 'vite'
import vue from '@vitejs/plugin-vue'

export default defineConfig(({ mode }) => {
  const { AI_INTERVIEW_DEV_API_PORT = '8006' } = loadEnv(mode, process.cwd(), 'AI_INTERVIEW_DEV_API_PORT')
  const backendTarget = `http://127.0.0.1:${AI_INTERVIEW_DEV_API_PORT}`

  return {
    plugins: [vue()],
    server: {
      port: 3000,
      proxy: {
        '/api': {
          ws: true,
          target: backendTarget,
          changeOrigin: true
        },
        '/uploads': {
          target: backendTarget,
          changeOrigin: true
        },
        '/admin': {
          target: 'http://127.0.0.1:3001',
          changeOrigin: true
        }
      }
    }
  }
})
