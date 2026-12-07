'use client';

import React, { useMemo, useState } from 'react';
import type { Candle } from '@insyte/api-client';
import {
  InsyteChart,
  type ChartToolMode,
  type DrawSubMode,
  type PriceZoneDraft,
} from '@insyte/chart';
import { UnavailableState } from '@insyte/ui';

function getDevSyntheticCandles(): { candles: readonly Candle[]; label: string } | null {
  if (
    process.env.NODE_ENV === 'development' &&
    process.env.NEXT_PUBLIC_USE_MOCKS === 'true'
  ) {
    // eslint-disable-next-line @typescript-eslint/no-require-imports
    const mocks = require('@insyte/mocks') as typeof import('@insyte/mocks');
    return {
      candles: mocks.generateSyntheticDevCandles(80, 42),
      label: mocks.SYNTHETIC_DEV_LABEL,
    };
  }
  return null;
}

export default function DevChartSpikePage() {
  const synthetic = useMemo(() => getDevSyntheticCandles(), []);
  const [toolMode, setToolMode] = useState<ChartToolMode>('pan');
  const [drawSubMode, setDrawSubMode] = useState<DrawSubMode>('zone');
  const [zone, setZone] = useState<PriceZoneDraft | null>({ low: 98, high: 102 });
  const [swingMarkers, setSwingMarkers] = useState<readonly number[]>([]);
  const [selectedCandleIndex, setSelectedCandleIndex] = useState<number | null>(null);

  if (!synthetic) {
    return (
      <main className="mx-auto max-w-4xl p-4">
        <UnavailableState
          title="Dev chart spike unavailable"
          message="Synthetic dev candles are excluded from non-mock and production builds."
        />
      </main>
    );
  }

  return (
    <main className="mx-auto max-w-5xl space-y-4 p-4">
      <h1 className="text-lg font-bold text-slate-900">Stage 3 Chart Spike</h1>
      <InsyteChart
        candles={synthetic.candles}
        maxVisibleBars={60}
        toolMode={toolMode}
        onToolModeChange={setToolMode}
        drawSubMode={drawSubMode}
        onDrawSubModeChange={setDrawSubMode}
        zone={zone}
        maxZoneWidth={8}
        onZoneChange={setZone}
        swingMarkers={swingMarkers}
        onSwingMarkersChange={setSwingMarkers}
        selectedCandleIndex={selectedCandleIndex}
        onSelectCandle={setSelectedCandleIndex}
        devBannerLabel={synthetic.label}
      />
      <div
        data-testid="chart-draft-readout"
        className="rounded border border-slate-200 bg-white p-3 text-xs text-slate-800"
      >
        <div>Zone: {zone ? `${zone.low} - ${zone.high}` : 'none'}</div>
        <div>Swings: {swingMarkers.join(', ') || 'none'}</div>
        <div>Selected Candle: {selectedCandleIndex ?? 'none'}</div>
      </div>
      {/* Extra vertical space to verify page scroll works outside chart */}
      <div className="h-[400px] rounded border border-dashed border-slate-300 bg-slate-50 p-4 text-xs text-slate-500">
        Scroll test spacer below chart
      </div>
    </main>
  );
}
