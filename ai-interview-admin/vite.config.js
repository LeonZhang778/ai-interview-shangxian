import { defineConfig, loadEnv } from 'vite'
import vue from '@vitejs/plugin-vue'
import { cpSync } from 'node:fs'
import { join } from 'node:path'

// PDF.js loads these resources on demand, including CMaps for Chinese PDFs.
const pdfResources = {
  name: 'pdf-resources',
  apply: 'build',
  writeBundle({ dir }) {
    for (const folder of ['cmaps', 'standard_fonts', 'wasm', 'iccs']) {
      cpSync(join('node_modules/pdfjs-dist', folder), join(dir, 'pdfjs', folder), { recursive: true })
    }
  }
}

export default defineConfig(({ mode }) => {
  const { AI_INTERVIEW_DEV_API_PORT = '8006' } = loadEnv(mode, process.cwd(), 'AI_INTERVIEW_DEV_API_PORT')
  const backendTarget = `http://127.0.0.1:${AI_INTERVIEW_DEV_API_PORT}`

  return {
    base: '/admin/',
    plugins: [vue(), pdfResources],
    build: {
      rollupOptions: {
        output: {
          // Production Nginx serves .mjs as binary. Keep the worker module intact but use JS MIME.
          assetFileNames: ({ names }) => names?.includes('pdf.worker.min.mjs')
            ? 'assets/[name]-[hash].js'
            : 'assets/[name]-[hash].[ext]'
        }
      }
    },
    server: {
      port: 3001,
      proxy: {
        '/api': {
          ws: true,
          target: backendTarget,
          changeOrigin: true
        },
        '/uploads': {
          target: backendTarget,
          changeOrigin: true
        }
      }
    }
  }
})
