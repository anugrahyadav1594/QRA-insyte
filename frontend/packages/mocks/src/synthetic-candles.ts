import type { Candle } from '@insyte/api-client';

export const SYNTHETIC_DEV_LABEL = 'SYNTHETIC-DEV-ONLY';

/**
 * SYNTHETIC-DEV-ONLY seeded OHLCV generator for chart library development.
 * - Not historical data, not a real instrument, never used as a scenario.
 * - Contains NO answers, NO zones, NO swings, and NO grading logic.
 */
export function generateSyntheticDevCandles(count = 60, seed = 42): readonly Candle[] {
  let state = seed >>> 0;
  const nextRand = () => {
    state = (1664525 * state + 1013904223) >>> 0;
    return state / 0xffffffff;
  };

  const candles: Candle[] = [];
  let prevClose = 100;
  const baseEpochMs = Date.UTC(2024, 0, 1, 9, 15, 0);

  for (let i = 0; i < count; i += 1) {
    const drift = (nextRand() - 0.48) * 3.2;
    const openNum = Number(prevClose.toFixed(2));
    const closeNum = Number(Math.max(10, openNum + drift).toFixed(2));
    const upperWick = Number((nextRand() * 2.1).toFixed(2));
    const lowerWick = Number((nextRand() * 2.1).toFixed(2));
    const highNum = Number((Math.max(openNum, closeNum) + upperWick).toFixed(2));
    const lowNum = Number(Math.max(1, Math.min(openNum, closeNum) - lowerWick).toFixed(2));
    const volNum = Math.floor(1000 + nextRand() * 5000);

    candles.push({
      index: i,
      timestamp: new Date(baseEpochMs + i * 15 * 60 * 1000).toISOString(),
      open: openNum.toFixed(2),
      high: highNum.toFixed(2),
      low: lowNum.toFixed(2),
      close: closeNum.toFixed(2),
      volume: String(volNum),
    });
    prevClose = closeNum;
  }

  return candles;
}
