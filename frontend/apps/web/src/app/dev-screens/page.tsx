import { notFound } from 'next/navigation';

export default function DevScreensPage() {
  if (
    process.env.NODE_ENV !== 'development' ||
    process.env.NEXT_PUBLIC_USE_MOCKS !== 'true'
  ) {
    notFound();
  }

  // eslint-disable-next-line @typescript-eslint/no-require-imports
  const DevScreensClient = require('@/components/dev/DevScreensClient')
    .default as React.ComponentType;
  return <DevScreensClient />;
}
