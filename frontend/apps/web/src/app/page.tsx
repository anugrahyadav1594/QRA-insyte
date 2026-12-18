'use client';

import React, { useMemo } from 'react';
import { useRouter } from 'next/navigation';
import { Level1EntryScreen } from '@insyte/features-tutorial';
import { Providers } from '@/components/Providers';
import { getApiAdapter } from '@/lib/adapter';

export default function HomePage() {
  const adapter = useMemo(() => getApiAdapter(), []);
  const router = useRouter();

  return (
    <Providers isProvisionalMock={adapter.isProvisionalMock}>
      <main className="mx-auto max-w-6xl p-4">
        <Level1EntryScreen
          adapter={adapter}
          onStartOrResumeTutorial={() => router.push('/tutorial')}
          onOpenTutorialComplete={() => router.push('/tutorial/complete')}
          onOpenAssessment={() => router.push('/assessment')}
        />
      </main>
    </Providers>
  );
}
