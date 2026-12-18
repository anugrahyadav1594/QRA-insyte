'use client';

import React, { useMemo, useState } from 'react';
import { useRouter } from 'next/navigation';
import { InsyteChart, type ChartToolMode, type DrawSubMode, type PriceZoneDraft } from '@insyte/chart';
import { TutorialShell } from '@insyte/features-tutorial';
import { Providers, useReconnectContext } from '@/components/Providers';
import { getApiAdapter } from '@/lib/adapter';

function TutorialPageContent() {
  const adapter = useMemo(() => getApiAdapter(), []);
  const router = useRouter();
  const { reconnectRevision, reportDraftReplaced } = useReconnectContext();

  const [toolMode, setToolMode] = useState<ChartToolMode>('pan');
  const [drawSubMode, setDrawSubMode] = useState<DrawSubMode>('zone');
  const [zone, setZone] = useState<PriceZoneDraft | null>(null);
  const [swingMarkers, setSwingMarkers] = useState<readonly number[]>([]);
  const [selectedCandleIndex, setSelectedCandleIndex] = useState<number | null>(null);

  return (
    <main className="mx-auto max-w-6xl p-2 sm:p-4">
      <TutorialShell
        adapter={adapter}
        reconnectRevision={reconnectRevision}
        onDraftReplaced={reportDraftReplaced}
        onBackToEntry={() => router.push('/')}
        onOpenComplete={() => router.push('/tutorial/complete')}
        renderChart={(tutorial) => (
          <InsyteChart
            candles={tutorial.visibleCandles}
            toolMode={toolMode}
            onToolModeChange={setToolMode}
            drawSubMode={drawSubMode}
            onDrawSubModeChange={setDrawSubMode}
            zone={zone}
            maxZoneWidth={25}
            onZoneChange={setZone}
            swingMarkers={swingMarkers}
            onSwingMarkersChange={setSwingMarkers}
            selectedCandleIndex={selectedCandleIndex}
            onSelectCandle={setSelectedCandleIndex}
          />
        )}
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
