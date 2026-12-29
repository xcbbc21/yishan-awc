import { defineConfig } from 'vite';
import vue from '@vitejs/plugin-vue';

// 开发/预览时把 /api 和 /health 代理到只提供 API 的服务端；生产同源部署由反向代理接管。
const apiTarget = process.env.YISHAN_AWC_API_PROXY || 'http://127.0.0.1:8765';

const proxy = {
  '/api': { target: apiTarget, changeOrigin: true },
  '/health': { target: apiTarget, changeOrigin: true },
  '/agent-onboarding.md': { target: apiTarget, changeOrigin: true },
  '/docs': { target: apiTarget, changeOrigin: true },
  '/openapi.json': { target: apiTarget, changeOrigin: true },
};

export default defineConfig({
  plugins: [vue()],
  server: { host: '127.0.0.1', port: 5173, proxy },
  preview: { host: '127.0.0.1', port: 4173, proxy },
});