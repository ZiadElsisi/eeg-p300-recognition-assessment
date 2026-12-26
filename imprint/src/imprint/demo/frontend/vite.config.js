import react from '@vitejs/plugin-react'
import { defineConfig, loadEnv } from 'vite'
import { mockApi } from './mock/mockApi.js'

/** Sends the page's requests to the real Python program, at the address in .env.api. */
function realApi(target) {
  return {
    '/api': {
      target,
      changeOrigin: true,
      configure(proxy) {
        proxy.on('error', (_error, _request, response) => {
          response.writeHead(502, { 'Content-Type': 'application/json' })
          response.end(JSON.stringify({ error: `The demo program is not responding at ${target}.` }))
        })
      },
    },
  }
}

export default defineConfig(({ mode }) => {
  if (mode !== 'api') return { plugins: [react(), mockApi()] }
  const { API_URL } = loadEnv(mode, import.meta.dirname, 'API_')
  return { plugins: [react()], server: { proxy: realApi(API_URL) } }
})
