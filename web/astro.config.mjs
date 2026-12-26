import { defineConfig } from 'astro/config';

export default defineConfig({
  site: process.env.SITE_URL || 'https://precall.example',
  base: process.env.SITE_BASE || '/',
  build: { format: 'file', inlineStylesheets: 'never' },
  trailingSlash: 'never',
  devToolbar: { enabled: false },
  vite: { worker: { format: 'es' } },
});
