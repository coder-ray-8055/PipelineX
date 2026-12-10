import { defineConfig } from 'vite'
import react from '@vitejs/plugin-react'
import tailwindcss from '@tailwindcss/vite'

export default defineConfig({
  plugins: [react(), tailwindcss()],
  // Keep the single root .env.example useful to both the API and Vite.
  envDir: '..',
  server: {
    host: '127.0.0.1',
    port: 5173,
    strictPort: true,
  },
})
