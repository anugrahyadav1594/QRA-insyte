'use client';

import React, { useMemo } from 'react';
import { useRouter } from 'next/navigation';
import { TutorialShell } from '@insyte/features-tutorial';
import { Providers, useReconnectContext } from '@/components/Providers';
import { getApiAdapter } from '@/lib/adapter';

function TutorialPageContent() {
  const adapter = useMemo(() => getApiAdapter(), []);
  const router = useRouter();
  const { reconnectRevision, reportDraftReplaced } = useReconnectContext();

  return (
    <main className="mx-auto max-w-6xl p-4">
      <TutorialShell
        adapter={adapter}
        reconnectRevision={reconnectRevision}
        onDraftReplaced={reportDraftReplaced}
        onBackToEntry={() => router.push('/')}
        onOpenComplete={() => router.push('/tutorial/complete')}
      />
    </main>
  );
}

export default function TutorialPage() {
  const adapter = useMemo(() => getApiAdapter(), []);

  return (
    <Providers isProvisionalMock={adapter.isProvisionalMock}>
      <TutorialPageContent />
    </Providers>
  );
}
