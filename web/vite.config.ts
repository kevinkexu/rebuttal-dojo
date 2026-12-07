import tailwindcss from '@tailwindcss/vite'
import react from '@vitejs/plugin-react'
import { defineConfig } from 'vite'

// The Python server (dojo/server.py) serves dist/ and the /api/* endpoints.
export default defineConfig({
  plugins: [tailwindcss(), react()],
  resolve: { alias: { '@': '/src' } },
  server: { host: '127.0.0.1', port: 5173, proxy: { '/api': 'http://127.0.0.1:8501' } },
  build: { outDir: 'dist', emptyOutDir: true },
})
