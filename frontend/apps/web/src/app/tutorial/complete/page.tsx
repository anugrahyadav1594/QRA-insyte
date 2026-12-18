'use client';

import React, { useMemo } from 'react';
import { useRouter } from 'next/navigation';
import { TutorialCompleteScreen } from '@insyte/features-tutorial';
import { Providers } from '@/components/Providers';
import { getApiAdapter } from '@/lib/adapter';

export default function TutorialCompletePage() {
  const adapter = useMemo(() => getApiAdapter(), []);
  const router = useRouter();

  return (
    <Providers isProvisionalMock={adapter.isProvisionalMock}>
      <main className="mx-auto max-w-6xl p-4">
        <TutorialCompleteScreen
          adapter={adapter}
          onBackToEntry={() => router.push('/')}
          onEnterAssessment={() => router.push('/assessment')}
        />
      </main>
    </Providers>
  );
}
