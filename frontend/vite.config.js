import { defineConfig } from 'vite';
import tailwindcss from '@tailwindcss/vite';
import vue from '@vitejs/plugin-vue';
import en from '../locales/en.json' with { type: 'json' };
import { actionNames, pageNames, sections } from './src/lib/commandNames';

// Index only navigation and actions at build time. A Chinese session can
// search for "Plate archive" without fetching the complete English catalog.
const keys = [
  ...Object.values(pageNames),
  ...Object.values(actionNames),
  ...sections.map((s) => s.name),
];
const searchLabels = Object.fromEntries(
  keys.map((key) => {
    if (!en[key]) throw new Error('Missing search translation for ' + key);
    return [key, en[key]];
  }),
);

export default defineConfig({
  plugins: [vue(), tailwindcss()],
  define: { __ROADLENS_SEARCH_LABELS__: JSON.stringify(searchLabels) },
  // Keep the stable Vue runtime reusable across UI-only updates.
  build: { rollupOptions: { output: { manualChunks: { vue: ['vue'] } } } },
  server: { port: 8080, host: '127.0.0.1', proxy: { '/api': 'http://127.0.0.1:5026' } },
});
