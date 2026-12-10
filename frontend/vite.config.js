import { defineConfig } from 'vite'
import vue from '@vitejs/plugin-vue'

const proxyTarget = process.env.VITE_API_PROXY_TARGET || 'http://127.0.0.1:8000'

export default defineConfig({
  plugins: [vue()],
  server: {
    port: 5173,
    proxy: {
      '/api': { target: proxyTarget, changeOrigin: true }
    }
  },
  test: {
    environment: 'jsdom',
    globals: true,
    css: false,
    // 组件测试文件之间共享 Element Plus 全局注册，串行执行更稳定
    fileParallelism: false,
    setupFiles: ['./tests/setup.js'],
    include: ['tests/**/*.spec.js']
  }
})
