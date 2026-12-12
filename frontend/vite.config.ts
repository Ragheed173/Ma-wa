import { defineConfig } from 'vite';
import react from '@vitejs/plugin-react';

const legacyProxy = { '/api': { target: 'http://127.0.0.1:3000', changeOrigin: true } };
export default defineConfig({
  plugins: [react()],
  css: { postcss: { plugins: [] } },
  server: { host: '127.0.0.1', port: 5173, strictPort: true, proxy: {
    '/api/v2': { target: 'http://127.0.0.1:3001', changeOrigin: true },
    ...legacyProxy,
  } },
  // Production/preview deliberately expose only the frozen V1 API.
  preview: { host: '127.0.0.1', port: 4173, strictPort: true, proxy: legacyProxy },
});
