import { defineConfig } from '@playwright/test';

export default defineConfig({
  testDir: './e2e',
  fullyParallel: false,
  workers: 1,
  retries: 0,
  reporter: 'list',
  use: {
    baseURL: 'http://localhost:3106',
    trace: 'off',
  },
  webServer: {
    command: 'NEXT_PUBLIC_USE_MOCKS=true npm run dev --workspace=@insyte/web -- --port 3106',
    url: 'http://localhost:3106',
    reuseExistingServer: false,
    timeout: 60_000,
  },
});
