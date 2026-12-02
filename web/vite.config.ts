import process from 'node:process';
import { URL, fileURLToPath } from 'node:url';
import tailwindcss from '@tailwindcss/vite';
import react from '@vitejs/plugin-react';
import { defineConfig } from 'vite';

export default defineConfig({
  server: {
    host: '127.0.0.1',
    proxy: {
      '/api': process.env.GATEWAY_DEV_UPSTREAM || 'http://127.0.0.1:9180',
    },
  },
  plugins: [react(), tailwindcss()],
  build: { license: { fileName: 'notices/bundle.md' } },
  resolve: { alias: { '@': fileURLToPath(new URL('./src', import.meta.url)) } },
});
