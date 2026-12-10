import { defineConfig, loadEnv } from 'vite';
import react from '@vitejs/plugin-react';

// Each container listens on its own localhost port (set in its .env). The dev server serves the UI and proxies
// every /api prefix to the container that owns it, so the browser only ever talks to one origin.
export default defineConfig(({ mode }) => {
  const env = { ...loadEnv(mode, process.cwd(), ''), ...process.env };
  const port = (name, fallback) => Number(env[name] || fallback);
  const target = (name, fallback) => `http://127.0.0.1:${port(name, fallback)}`;
  const proxy = {
    '/api/platform': { target: target('PLATFORM_PORT', 8100), changeOrigin: true },
    '/api/strategy': { target: target('STRATEGY_PORT', 8101), changeOrigin: true },
    '/api/optimization': { target: target('OPTIMIZATION_PORT', 8102), changeOrigin: true },
  };
  const uiPort = port('FRONTEND_PORT', 5190);
  return {
    plugins: [react()],
    server: { host: '127.0.0.1', port: uiPort, strictPort: true, proxy },
    preview: { host: '127.0.0.1', port: uiPort, strictPort: true, proxy },
  };
});
