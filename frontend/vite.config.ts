import { defineConfig } from 'vitest/config';
import { loadEnv } from 'vite';
import react from '@vitejs/plugin-react';

export default defineConfig(({ mode }) => {
  const env = loadEnv(mode, '.', 'VITE_');
  const rootEnv = loadEnv(mode, '..', 'WEB_API_PORT');
  const apiTarget = env.VITE_API_PROXY_TARGET || `http://127.0.0.1:${rootEnv.WEB_API_PORT || '8011'}`;
  return {
    plugins: [react()],
    server: {
      port: 5173,
      proxy: {
        '/api': {
          target: apiTarget,
          changeOrigin: true,
          configure(proxy) {
            proxy.on('error', (error, _request, response) => {
              const code = 'code' in error && typeof error.code === 'string'
                ? error.code
                : error.name;
              console.error(`Sử Việt API proxy failed (${code}).`);
              if (response.headersSent || response.destroyed) return;
              response.writeHead(503, { 'Content-Type': 'application/json' });
              response.end(JSON.stringify({
                error: {
                  code: 'backend_unavailable',
                  status: 503,
                  message: 'Backend API hiện không khả dụng.',
                },
              }));
            });
          },
        },
      },
    },
    test: { environment: 'jsdom' },
  };
});
