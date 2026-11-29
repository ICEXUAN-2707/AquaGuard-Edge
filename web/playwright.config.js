import {defineConfig} from '@playwright/test'

export default defineConfig({
  testDir: './tests',
  testMatch: 'showcase.spec.js',
  timeout: 60000,
  workers: 1,
  retries: 0,
  reporter: [['list'], ['html', {open: 'never'}]],
  use: {
    baseURL: process.env.SHOWCASE_URL || 'http://127.0.0.1:4173/AquaGuard-Edge/',
    trace: 'retain-on-failure',
    launchOptions: process.env.SHOWCASE_CHROMIUM ? {executablePath: process.env.SHOWCASE_CHROMIUM} : {},
  },
  webServer: process.env.SHOWCASE_URL ? undefined : {
    command: 'npm run preview -- --base=/AquaGuard-Edge/ --port 4173 --strictPort',
    url: 'http://127.0.0.1:4173/AquaGuard-Edge/showcase.html',
    reuseExistingServer: false,
  },
})
