import { existsSync, readFileSync } from 'node:fs'
import { fileURLToPath } from 'node:url'
import { resolve } from 'node:path'
import { defineConfig } from '@playwright/test'

const root = fileURLToPath(new URL('.', import.meta.url))

// Secrets + ports stay local: read the untracked .env without printing its values.
try {
  const envFile = resolve(root, '../.env')
  for (const line of readFileSync(envFile, 'utf8').split(/\r?\n/)) {
    const match = line.match(/^(ADMIN_USERNAME|ADMIN_PASSWORD|BACKEND_PORT|FRONTEND_PORT)=(.*)$/)
    if (match && !process.env[`E2E_${match[1]}`]) process.env[`E2E_${match[1]}`] = match[2]
  }
} catch {
  // No .env — the spec will skip login-dependent checks and use default ports.
}

// Ports the launcher actually picked (written by `start.py`, default or --auto-ports).
let runtimePorts: { backend: number; frontend: number } | null = null
try {
  const stateFile = resolve(root, '../../drafts/runtime-ports.json')
  if (existsSync(stateFile)) runtimePorts = JSON.parse(readFileSync(stateFile, 'utf8'))
} catch {
  // Missing or malformed state — fall back to defaults below.
}

const backendPort = Number(process.env.E2E_BACKEND_PORT ?? runtimePorts?.backend ?? 8000)
const frontendPort = Number(process.env.E2E_FRONTEND_PORT ?? runtimePorts?.frontend ?? 5173)
const corsOrigins = `http://localhost:${frontendPort}`

export default defineConfig({
  testDir: './tests/e2e',
  timeout: 300_000, // cold start scans ~25k image stats + text FTS rebuild
  use: {
    baseURL: `http://localhost:${frontendPort}`,
    channel: 'chrome',
    headless: true,
  },
  webServer: [
    {
      command: 'npm run dev',
      url: `http://localhost:${frontendPort}`,
      reuseExistingServer: true,
      timeout: 60_000,
      env: { FRONTEND_PORT: String(frontendPort), BACKEND_PORT: String(backendPort), CORS_ORIGINS: corsOrigins },
    },
    {
      command: `cmd /c "..\\backend\\.venv\\Scripts\\python.exe -m uvicorn app.main:app --port ${backendPort}"`,
      cwd: resolve(root, '../backend'),
      url: `http://localhost:${backendPort}/api/novels`,
      reuseExistingServer: true,
      timeout: 180_000,
      env: { BACKEND_PORT: String(backendPort), FRONTEND_PORT: String(frontendPort), CORS_ORIGINS: corsOrigins },
    },
  ],
})