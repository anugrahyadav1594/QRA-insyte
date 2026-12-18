import path from 'node:path';
import react from '@vitejs/plugin-react';
import { defineConfig } from 'vitest/config';

export default defineConfig({
  plugins: [react()],
  resolve: {
    alias: {
      '@': path.resolve(import.meta.dirname, 'apps/web/src'),
      '@insyte/api-client': path.resolve(import.meta.dirname, 'packages/api-client/src/index.ts'),
      '@insyte/chart': path.resolve(import.meta.dirname, 'packages/chart/src/index.ts'),
      '@insyte/features-assessment': path.resolve(
        import.meta.dirname,
        'packages/features-assessment/src/index.ts',
      ),
      '@insyte/features-codex': path.resolve(
        import.meta.dirname,
        'packages/features-codex/src/index.ts',
      ),
      '@insyte/features-profile': path.resolve(
        import.meta.dirname,
        'packages/features-profile/src/index.ts',
      ),
      '@insyte/features-tutorial': path.resolve(
        import.meta.dirname,
        'packages/features-tutorial/src/index.ts',
      ),
      '@insyte/ui': path.resolve(import.meta.dirname, 'packages/ui/src/index.ts'),
      '@insyte/mocks': path.resolve(import.meta.dirname, 'packages/mocks/src/index.ts'),
    },
  },
  test: {
    environment: 'jsdom',
    globals: true,
    setupFiles: ['./packages/config/vitest.setup.ts'],
    include: ['**/*.test.ts', '**/*.test.tsx'],
    exclude: ['**/node_modules/**', '**/.next/**'],
  },
});
