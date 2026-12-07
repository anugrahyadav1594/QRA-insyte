'use client';

import React, { useMemo } from 'react';
import { Providers } from '@/components/Providers';
import { ProgressionGate } from '@/components/ProgressionGate';
import { getApiAdapter } from '@/lib/adapter';

export default function HomePage() {
  const adapter = useMemo(() => getApiAdapter(), []);

  return (
    <Providers isProvisionalMock={adapter.isProvisionalMock}>
      <main className="mx-auto max-w-5xl p-4">
        <ProgressionGate adapter={adapter} />
      </main>
    </Providers>
  );
}
