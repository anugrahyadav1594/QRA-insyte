import { describe, expect, it } from 'vitest';
import { clampZoneInterval, windowCandles } from '../InsyteChart';

describe('packages/chart utilities', () => {
  it('windows long candle arrays to maxVisibleBars', () => {
    const candles = Array.from({ length: 300 }, (_, i) => ({
      index: i,
      timestamp: new Date(Date.UTC(2024, 0, 1) + i * 60_000).toISOString(),
      open: '100.00',
      high: '102.00',
      low: '99.00',
      close: '101.00',
      volume: '1000',
    }));

    const windowed = windowCandles(candles, 120);
    expect(windowed).toHaveLength(120);
    expect(windowed[0]?.index).toBe(180);
    expect(windowed[119]?.index).toBe(299);
  });

  it('enforces maxZoneWidth when clamping zone intervals', () => {
    const clampedHigh = clampZoneInterval(100, 120, 5, 'high');
    expect(clampedHigh).toEqual({ low: 100, high: 105 });

    const clampedLow = clampZoneInterval(80, 110, 5, 'low');
    expect(clampedLow).toEqual({ low: 105, high: 110 });
  });
});
