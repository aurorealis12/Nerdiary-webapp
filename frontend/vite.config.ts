/// <reference types="vitest/config" />
import { fileURLToPath } from 'node:url'
import tailwindcss from '@tailwindcss/vite'
import react from '@vitejs/plugin-react'
import { defineConfig } from 'vite'

// https://vite.dev/config/
export default defineConfig({
  plugins: [react(), tailwindcss()],
  resolve: {
    alias: {
      // An ES module has no __dirname; the path comes from this file's URL.
      '@': fileURLToPath(new URL('./src', import.meta.url)),
    }
  },
  test: {
    // Tests run in a browser-like DOM (window, document, history, cookies).
    environment: 'jsdom',
  },
  server: {
    host: '0.0.0.0',
    allowedHosts: [
      'roundish-illusion-livable.ngrok-free.dev',
    ],
    proxy: {
      '/api': {
        target: 'http://localhost:8000',
        changeOrigin: true,
      },
    },
  },
})