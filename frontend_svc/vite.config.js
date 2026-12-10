import { defineConfig, loadEnv } from 'vite';
import react from '@vitejs/plugin-react';

// The dev server host and port are fixed by the V1 spec (section 4).
// The API proxy target comes from VITE_API_PROXY_TARGET and defaults to the local platform API.
export default defineConfig(({ mode }) => {
  const env = loadEnv(mode, process.cwd(), 'VITE_');
  const apiTarget = env.VITE_API_PROXY_TARGET || 'http://127.0.0.1:8000';
  const proxy = {
    '/api': { target: apiTarget, changeOrigin: true },
  };

  return {
    plugins: [react()],
    server: {
      host: '127.0.0.1',
      port: 5190,
      strictPort: true,
      proxy,
    },
    preview: {
      proxy,
    },
  };
});
