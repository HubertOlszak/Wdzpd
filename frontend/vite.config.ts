import react from '@vitejs/plugin-react'
import { defineConfig } from 'vitest/config'

// Backend z Docker Compose. Dzięki proxy przeglądarka widzi jeden adres i nie potrzeba CORS;
// w obrazie produkcyjnym to samo robi nginx.conf.
const backend = 'http://localhost:8000'

export default defineConfig({
  plugins: [react()],
  server: {
    proxy: { '/api': backend, '/media': backend, '/health': backend },
  },
  test: {
    environment: 'jsdom',
    setupFiles: './src/setupTests.ts',
  },
})
