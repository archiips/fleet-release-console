import { defineConfig } from 'vite';

export default defineConfig(({ mode }) => ({
  base: './',
  build: { rollupOptions: { input: mode === 'showcase' ? 'project.html' : { console: 'index.html', project: 'project.html' } } },
  server: { proxy: { '/api': process.env.FLEET_API_URL ?? 'http://127.0.0.1:8000' } },
}));
