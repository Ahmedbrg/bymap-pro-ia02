import { defineConfig } from '@playwright/test'

const windows = process.platform === 'win32'
const python = windows ? '.venv\\Scripts\\python.exe' : '.venv/bin/python'
const baseURL = 'http://127.0.0.1:8020'

export default defineConfig({
  testDir: './tests',
  workers: 1,
  use: {
    baseURL,
    launchOptions: { args: ['--use-fake-device-for-media-stream', '--use-fake-ui-for-media-stream'] },
    channel: windows ? 'msedge' : 'chromium',
    viewport: { width: 1440, height: 920 },
    locale: 'fr-FR',
    screenshot: 'only-on-failure',
  },
  webServer: {
    cwd: '..',
    command: `${python} -m uvicorn app.main:app --app-dir backend --host 127.0.0.1 --port 8020`,
    env: { ENGINE: 'rules', GEMINI_API_KEY: '', DB_PATH: '.venv/e2e.sqlite3' },
    url: baseURL + '/api/health',
    reuseExistingServer: false,
  },
})
