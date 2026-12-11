import react from '@vitejs/plugin-react'
import { defineConfig } from 'vite'

// Under udvikling (npm run dev) sender Vite /api videre til API'et.
// I Docker er det nginx, der gør det samme (se nginx.conf).
export default defineConfig({
  plugins: [react()],
  server: { proxy: { '/api': 'http://127.0.0.1:8000' } },
})
