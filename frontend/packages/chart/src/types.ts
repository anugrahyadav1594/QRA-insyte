import type { Candle } from '@insyte/api-client';

export type ChartToolMode = 'pan' | 'zoom' | 'draw';
export type DrawSubMode = 'zone' | 'swing';

export interface PriceZoneDraft {
  readonly low: number;
  readonly high: number;
}

export interface InsyteChartProps {
  readonly candles: readonly Candle[];
  readonly maxVisibleBars?: number;
  readonly toolMode: ChartToolMode;
  readonly onToolModeChange: (mode: ChartToolMode) => void;
  readonly drawSubMode?: DrawSubMode;
  readonly onDrawSubModeChange?: (subMode: DrawSubMode) => void;
  readonly zone: PriceZoneDraft | null;
  readonly maxZoneWidth: number;
  readonly onZoneChange: (zone: PriceZoneDraft | null) => void;
  readonly swingMarkers: readonly number[];
  readonly onSwingMarkersChange: (indices: readonly number[]) => void;
  readonly selectedCandleIndex: number | null;
  readonly onSelectCandle: (index: number | null) => void;
  readonly devBannerLabel?: string;
}
