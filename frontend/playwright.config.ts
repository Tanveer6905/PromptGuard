import { defineConfig } from '@playwright/test'
import { mkdirSync } from 'node:fs'
import { resolve } from 'node:path'

const backend = 'http://127.0.0.1:18120'
const baseURL = 'http://127.0.0.1:15173'
const directory = resolve('.e2e')
mkdirSync(directory, { recursive: true })
const database = resolve(directory, 'replay-' + process.pid + '.db').replaceAll('\\', '/')

export default defineConfig({
  testDir: './e2e',
  workers: 1,
  use: { baseURL, trace: 'retain-on-failure', viewport: { width: 1440, height: 960 } },
  webServer: [
    {
      command: 'uv run uvicorn promptguard.api:app --host 127.0.0.1 --port 18120',
      cwd: '../backend',
      env: {
        DATABASE_URL: 'sqlite:///' + database,
        OPENAI_API_KEY: '',
        GEMINI_API_KEY: '',
        GOOGLE_API_KEY: '',
      },
      url: backend + '/health',
      timeout: 90000,
    },
    {
      command: 'npm run dev -- --port 15173 --strictPort',
      env: { PROMPTGUARD_API: backend },
      url: baseURL,
    },
  ],
})
