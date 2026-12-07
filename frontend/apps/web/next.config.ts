import type { NextConfig } from 'next';

const isProdOrUserTest =
  process.env.NODE_ENV === 'production' || process.env.INSYTE_USER_TEST === 'true';

const nextConfig: NextConfig = {
  productionBrowserSourceMaps: false,
  transpilePackages: isProdOrUserTest
    ? ['@insyte/api-client', '@insyte/ui']
    : ['@insyte/api-client', '@insyte/ui', '@insyte/mocks'],
  turbopack: isProdOrUserTest
    ? {
        resolveAlias: {
          '@insyte/mocks': './src/lib/mocks-disabled.ts',
        },
      }
    : {},
  webpack: (config) => {
    if (isProdOrUserTest) {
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
