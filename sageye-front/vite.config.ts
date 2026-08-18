import { defineConfig } from 'vite'
import react from '@vitejs/plugin-react'

export default defineConfig({
  plugins: [react()],
  base: './',
  server: {
    port: 2730,
    host: '0.0.0.0',
    proxy: {
      '/api': {
        target: 'http://127.0.0.1:2731',
        changeOrigin: true,
      },
    },
  },
  preview: {
    port: 2730,
    host: '0.0.0.0',
  },
})
