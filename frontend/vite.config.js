import { defineConfig } from 'vite'
import vue from '@vitejs/plugin-vue'

// https://vite.dev/config/
export default defineConfig({
  plugins: [vue()],
  server: {
    proxy: {
      '/folders': 'http://localhost:8080',
      '/emails': 'http://localhost:8080',
      '/ai': 'http://localhost:8080',
      '/config': 'http://localhost:8080',
    }
  }
})
