import type { NextConfig } from 'next';

/**
 * Mock exclusion defaults to ON.
 * Mocks are ONLY included when NODE_ENV === 'development' AND NEXT_PUBLIC_USE_MOCKS === 'true'.
 */
const includeMocks =
  process.env.NODE_ENV === 'development' && process.env.NEXT_PUBLIC_USE_MOCKS === 'true';

const nextConfig: NextConfig = {
  productionBrowserSourceMaps: false,
  transpilePackages: includeMocks
    ? ['@insyte/api-client', '@insyte/ui', '@insyte/features-tutorial', '@insyte/mocks']
    : ['@insyte/api-client', '@insyte/ui', '@insyte/features-tutorial'],
  turbopack: includeMocks
    ? {}
    : {
        resolveAlias: {
          '@insyte/mocks': './src/lib/mocks-disabled.ts',
        },
      },
  webpack: (config) => {
    if (!includeMocks) {
      config.resolve = config.resolve ?? {};
      config.resolve.alias = {
        ...config.resolve.alias,
        '@insyte/mocks': false,
      };
    }
    return config;
  },
};

export default nextConfig;
