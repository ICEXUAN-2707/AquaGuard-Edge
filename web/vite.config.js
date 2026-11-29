import { defineConfig } from 'vite'
import react from '@vitejs/plugin-react'
import { readFileSync } from 'node:fs'
import { createHash } from 'node:crypto'

export default defineConfig({
  plugins: [react()],
  define: { __REPORT_SHA256__: JSON.stringify(createHash('sha256').update(readFileSync(new URL('../spikes/SP-04/evidence/r07/report.json',import.meta.url))).digest('hex')) },
  server: {
    proxy: {
      '/health': `http://127.0.0.1:${process.env.AQUAGUARD_PORT || '8000'}`,
      '/api': `http://127.0.0.1:${process.env.AQUAGUARD_C_PORT || process.env.AQUAGUARD_PORT || '8000'}`,
    },
  },
  build: { rollupOptions: { input: { baseline: 'index.html', business: 'c.html', showcase: 'showcase.html' } } },
})
