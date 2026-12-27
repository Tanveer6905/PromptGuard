import { defineConfig } from 'vite'
import react from '@vitejs/plugin-react'

const backend = process.env.PROMPTGUARD_API ?? 'http://127.0.0.1:8000'
const proxy = { '/api': backend, '/health': backend }

export default defineConfig({
  plugins: [react()],
  server: { host: '127.0.0.1', proxy },
  preview: { host: '127.0.0.1', proxy },
})
