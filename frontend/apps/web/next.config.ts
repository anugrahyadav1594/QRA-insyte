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
    ? [
        '@insyte/api-client',
        '@insyte/chart',
        '@insyte/ui',
        '@insyte/features-tutorial',
        '@insyte/features-assessment',
        '@insyte/features-profile',
        '@insyte/features-codex',
        '@insyte/mocks',
      ]
    : [
        '@insyte/api-client',
        '@insyte/chart',
        '@insyte/ui',
        '@insyte/features-tutorial',
        '@insyte/features-assessment',
        '@insyte/features-profile',
        '@insyte/features-codex',
      ],
  turbopack: includeMocks
    ? {}
    : {
        resolveAlias: {
          '@insyte/mocks': './src/lib/mocks-disabled.ts',
          '@/components/dev/DevChartSpikeClient': './src/lib/mocks-disabled.ts',
          '@/components/dev/DevScreensClient': './src/lib/mocks-disabled.ts',
        },
      },
  webpack: (config) => {
    if (!includeMocks) {
      config.resolve = config.resolve ?? {};
      config.resolve.alias = {
        ...config.resolve.alias,
        '@insyte/mocks': false,
        '@/components/dev/DevChartSpikeClient': false,
        '@/components/dev/DevScreensClient': false,
      };
    }
    return config;
  },
};

export default nextConfig;
