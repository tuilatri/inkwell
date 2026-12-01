import path from 'node:path'
import { defineConfig } from 'vitest/config'
import react from '@vitejs/plugin-react'
import tailwindcss from '@tailwindcss/vite'

export default defineConfig({
  plugins: [react(), tailwindcss()],
  resolve: {
    alias: {
      '@': path.resolve(__dirname, './src'),
    },
  },
  server: {
    // Ports are per-checkout config (.env BACKEND_PORT/FRONTEND_PORT). The launcher
    // and Playwright pass these env vars so several projects can run side by side.
    port: Number(process.env.FRONTEND_PORT ?? 5173),
    strictPort: true, // fail loudly instead of silently shifting to another port
    proxy: {
      '/api': `http://localhost:${process.env.BACKEND_PORT ?? 8000}`,
    },
  },
  test: {
    environment: 'jsdom',
    globals: true,
    setupFiles: ['./src/test-setup.ts'],
    exclude: ['tests/e2e/**', 'node_modules/**'],
  },
})
