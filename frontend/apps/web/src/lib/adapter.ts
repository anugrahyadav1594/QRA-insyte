import { createHttpAdapter, type InsyteApiAdapter } from '@insyte/api-client';

let cachedAdapter: InsyteApiAdapter | null = null;

export function getApiAdapter(): InsyteApiAdapter {
  if (cachedAdapter) return cachedAdapter;

  if (
    process.env.NODE_ENV === 'development' &&
    process.env.NEXT_PUBLIC_USE_MOCKS === 'true'
  ) {
    // eslint-disable-next-line @typescript-eslint/no-require-imports
    const mocks = require('@insyte/mocks') as typeof import('@insyte/mocks');
    cachedAdapter = mocks.createProvisionalMockAdapter();
    return cachedAdapter;
  }

  cachedAdapter = createHttpAdapter(process.env.NEXT_PUBLIC_API_BASE_URL ?? '');
  return cachedAdapter;
}
