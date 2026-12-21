import { defineConfig } from '@playwright/test'
import { resolve } from 'node:path'

export default defineConfig({
  testDir: './e2e',
  testMatch: '**/*.spec.js',
  workers: 1,
  fullyParallel: false,
  retries: 0,
  timeout: 180_000,
  expect: { timeout: 15_000 },
  outputDir: resolve('../storage/datasets/phase15a-baseline/playwright-results'),
  reporter: [['list'], ['json', { outputFile: resolve('../storage/datasets/phase15a-baseline/playwright-results/results.json') }]],
  use: {
    browserName: 'chromium',
    channel: process.env.PIPELINEX_E2E_BROWSER || 'msedge',
    viewport: { width: 1440, height: 900 },
    actionTimeout: 12_000,
    screenshot: 'only-on-failure',
    trace: 'retain-on-failure',
    acceptDownloads: true,
  },
})
