import { notFound } from 'next/navigation';

/**
 * Build/route-level exclusion: in production builds (NODE_ENV !== 'development')
 * or when NEXT_PUBLIC_USE_MOCKS !== 'true', this route returns 404 and the
 * dev spike client is dead-code-eliminated.
 */
export default function DevChartSpikePage() {
  if (
    process.env.NODE_ENV !== 'development' ||
    process.env.NEXT_PUBLIC_USE_MOCKS !== 'true'
  ) {
    notFound();
  }

  // eslint-disable-next-line @typescript-eslint/no-require-imports
  const DevChartSpikeClient = require('@/components/dev/DevChartSpikeClient')
    .default as React.ComponentType;
  return <DevChartSpikeClient />;
}
