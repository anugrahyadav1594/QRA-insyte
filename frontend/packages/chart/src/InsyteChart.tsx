'use client';

import React, { useCallback, useEffect, useMemo, useRef, useState } from 'react';
import {
  CandlestickSeries,
  CrosshairMode,
  HistogramSeries,
  LineStyle,
  createChart,
  createSeriesMarkers,
  type IChartApi,
  type ISeriesApi,
  type ISeriesMarkersPluginApi,
  type Time,
  type UTCTimestamp,
} from 'lightweight-charts';
import type { Candle } from '@insyte/api-client';
import type { ChartToolMode, InsyteChartProps, PriceZoneDraft } from './types';

function toUtcTimestamp(iso: string): UTCTimestamp {
  return Math.floor(Date.parse(iso) / 1000) as UTCTimestamp;
}

function AnimatedSubToolbar({
  mode,
  renderContent,
}: {
  mode: 'zoom' | 'draw' | null;
  renderContent: (activeMode: 'zoom' | 'draw') => React.ReactNode;
}) {
  const [displayedMode, setDisplayedMode] = useState<'zoom' | 'draw' | null>(mode);
  const [visible, setVisible] = useState(mode !== null);

  useEffect(() => {
    const reduced =
      typeof window !== 'undefined' &&
      window.matchMedia?.('(prefers-reduced-motion: reduce)').matches;

    if (reduced) {
      setDisplayedMode(mode);
      setVisible(mode !== null);
      return;
    }

    if (mode === displayedMode) {
      if (mode !== null) {
        const frame = requestAnimationFrame(() => setVisible(true));
        return () => cancelAnimationFrame(frame);
      }
      setVisible(false);
      return;
    }

    // Switching from null -> zoom/draw: enter immediately
    if (displayedMode === null && mode !== null) {
      setDisplayedMode(mode);
      setVisible(false);
      const frame = requestAnimationFrame(() => setVisible(true));
      return () => cancelAnimationFrame(frame);
    }

    // Closing or switching zoom <-> draw: exit current first, then swap
    setVisible(false);
    const timer = window.setTimeout(() => {
      setDisplayedMode(mode);
      if (mode !== null) {
        requestAnimationFrame(() => setVisible(true));
      }
    }, 150);
    return () => window.clearTimeout(timer);
  }, [mode, displayedMode]);

  if (!displayedMode) return null;

  return (
    <div
      className={`flex origin-left flex-wrap items-center gap-1.5 border-l-2 border-slate-200 pl-2 transition-[opacity,transform] duration-150 ease-out motion-reduce:transition-none ${
        visible
          ? 'translate-x-0 scale-100 opacity-100'
          : 'pointer-events-none -translate-x-1.5 scale-95 opacity-0'
      }`}
    >
      {renderContent(displayedMode)}
    </div>
  );
}

function AnimatedSubItem({
  open,
  children,
}: {
  open: boolean;
  children: React.ReactNode;
}) {
  const [rendered, setRendered] = useState(open);
  const [visible, setVisible] = useState(open);

  useEffect(() => {
    const reduced =
      typeof window !== 'undefined' &&
      window.matchMedia?.('(prefers-reduced-motion: reduce)').matches;
    if (reduced) {
      setRendered(open);
      setVisible(open);
      return;
    }

    if (open) {
      setRendered(true);
      const frame = requestAnimationFrame(() => setVisible(true));
      return () => cancelAnimationFrame(frame);
    }

    setVisible(false);
    const timer = window.setTimeout(() => setRendered(false), 150);
    return () => window.clearTimeout(timer);
  }, [open]);

  if (!rendered) return null;

  return (
    <div
      className={`inline-flex origin-left transition-[opacity,transform] duration-150 ease-out motion-reduce:transition-none ${
        visible
          ? 'translate-x-0 scale-100 opacity-100'
          : 'pointer-events-none -translate-x-1.5 scale-95 opacity-0'
      }`}
    >
      {children}
    </div>
  );
}

export function windowCandles(candles: readonly Candle[], maxVisibleBars: number): readonly Candle[] {
  if (candles.length <= maxVisibleBars) return candles;
  return candles.slice(candles.length - maxVisibleBars);
}

export function clampZoneInterval(
  nextLow: number,
  nextHigh: number,
  maxZoneWidth: number,
  anchor: 'low' | 'high',
): PriceZoneDraft {
  const minStep = 0.01;
  let low = Math.min(nextLow, nextHigh);
  let high = Math.max(nextLow, nextHigh);

  if (high - low < minStep) {
    if (anchor === 'high') {
      high = low + minStep;
    } else {
      low = high - minStep;
    }
  }

  if (high - low > maxZoneWidth) {
    if (anchor === 'high') {
      high = Number((low + maxZoneWidth).toFixed(2));
    } else {
      low = Number((high - maxZoneWidth).toFixed(2));
    }
  }

  return {
    low: Number(low.toFixed(2)),
    high: Number(high.toFixed(2)),
  };
}

export function InsyteChart({
  candles,
  maxVisibleBars = 250,
  toolMode,
  onToolModeChange,
  drawSubMode = 'zone',
  onDrawSubModeChange,
  zone,
  maxZoneWidth,
  onZoneChange,
  swingMarkers,
  onSwingMarkersChange,
  selectedCandleIndex,
  onSelectCandle,
  devBannerLabel,
}: InsyteChartProps) {
  const containerRef = useRef<HTMLDivElement | null>(null);
  const chartRef = useRef<IChartApi | null>(null);
  const seriesRef = useRef<ISeriesApi<'Candlestick'> | null>(null);
  const volumeSeriesRef = useRef<ISeriesApi<'Histogram'> | null>(null);
  const markersPluginRef = useRef<ISeriesMarkersPluginApi<Time> | null>(null);
  const activeDragRef = useRef<'low' | 'high' | null>(null);

  const [zoneCoords, setZoneCoords] = useState<{ top: number; bottom: number } | null>(null);
  const [hoveredCandleIndex, setHoveredCandleIndex] = useState<number | null>(null);

  const visibleCandles = useMemo(
    () =>
      windowCandles(candles, maxVisibleBars).map((c, idx) => ({
        ...c,
        resolvedIndex: c.index ?? idx,
      })),
    [candles, maxVisibleBars],
  );

  const timeToIndexMap = useMemo(() => {
    const map = new Map<number, number>();
    for (const c of visibleCandles) {
      map.set(toUtcTimestamp(c.timestamp), c.resolvedIndex);
    }
    return map;
  }, [visibleCandles]);

  const selectedCandle = useMemo(
    () => visibleCandles.find((c) => c.resolvedIndex === selectedCandleIndex) ?? null,
    [visibleCandles, selectedCandleIndex],
  );

  const legendCandle = useMemo(
    () =>
      visibleCandles.find((c) => c.resolvedIndex === (hoveredCandleIndex ?? selectedCandleIndex)) ??
      visibleCandles[visibleCandles.length - 1] ??
      null,
    [visibleCandles, hoveredCandleIndex, selectedCandleIndex],
  );

  const syncZoneCoords = useCallback(() => {
    if (!zone || !seriesRef.current) {
      setZoneCoords(null);
      return;
    }
    const highY = seriesRef.current.priceToCoordinate(zone.high);
    const lowY = seriesRef.current.priceToCoordinate(zone.low);
    if (highY === null || lowY === null) {
      setZoneCoords(null);
      return;
    }
    setZoneCoords({
      top: Math.min(highY, lowY),
      bottom: Math.max(highY, lowY),
    });
  }, [zone]);

  // Create chart & series once (stable series identity)
  useEffect(() => {
    const el = containerRef.current;
    if (!el) return;

    const chart = createChart(el, {
      width: el.clientWidth || 320,
      height: el.clientHeight || 320,
      layout: {
        background: { color: '#ffffff' },
        textColor: '#131722',
        attributionLogo: true,
      },
      grid: {
        vertLines: { color: '#f0f3fa' },
        horzLines: { color: '#f0f3fa' },
      },
      crosshair: {
        mode: CrosshairMode.Normal,
        vertLine: {
          color: '#787b86',
          width: 1,
          style: LineStyle.Dashed,
          labelBackgroundColor: '#131722',
        },
        horzLine: {
          color: '#787b86',
          width: 1,
          style: LineStyle.Dashed,
          labelBackgroundColor: '#131722',
        },
      },
      rightPriceScale: {
        borderColor: '#e0e3eb',
        scaleMargins: { top: 0.12, bottom: 0.22 },
      },
      timeScale: {
        borderColor: '#e0e3eb',
        timeVisible: true,
        rightOffset: 3,
        barSpacing: 10,
        minBarSpacing: 2,
      },
    });

    const series = chart.addSeries(CandlestickSeries, {
      upColor: '#089981',
      downColor: '#f23645',
      borderVisible: false,
      wickUpColor: '#089981',
      wickDownColor: '#f23645',
    });

    const volumeSeries = chart.addSeries(HistogramSeries, {
      priceFormat: { type: 'volume' },
      priceScaleId: '',
    });
    volumeSeries.priceScale().applyOptions({
      scaleMargins: { top: 0.82, bottom: 0 },
    });

    const markersPlugin = createSeriesMarkers(series, []);

    chartRef.current = chart;
    seriesRef.current = series;
    volumeSeriesRef.current = volumeSeries;
    markersPluginRef.current = markersPlugin;

    const ro = new ResizeObserver((entries) => {
      const entry = entries[0];
      if (!entry) return;
      const { width, height } = entry.contentRect;
      if (width > 0 && height > 0) {
        chart.applyOptions({ width: Math.floor(width), height: Math.floor(height) });
        syncZoneCoords();
      }
    });
    ro.observe(el);

    return () => {
      ro.disconnect();
      markersPlugin.detach();
      chart.remove();
      chartRef.current = null;
      seriesRef.current = null;
      volumeSeriesRef.current = null;
      markersPluginRef.current = null;
    };
  }, [syncZoneCoords]);

  // Update candle & volume data without recreating series
  useEffect(() => {
    if (!seriesRef.current || !chartRef.current) return;
    seriesRef.current.setData(
      visibleCandles.map((c) => ({
        time: toUtcTimestamp(c.timestamp),
        open: Number(c.open),
        high: Number(c.high),
        low: Number(c.low),
        close: Number(c.close),
      })),
    );
    if (volumeSeriesRef.current) {
      volumeSeriesRef.current.setData(
        visibleCandles.map((c) => ({
          time: toUtcTimestamp(c.timestamp),
          value: Number(c.volume) || 0,
          color:
            Number(c.close) >= Number(c.open)
              ? 'rgba(8, 153, 129, 0.28)'
              : 'rgba(242, 54, 69, 0.28)',
        })),
      );
    }
    chartRef.current.timeScale().fitContent();
    syncZoneCoords();
  }, [visibleCandles, syncZoneCoords]);

  // Update swing markers
  useEffect(() => {
    if (!markersPluginRef.current) return;
    const markerSet = new Set(swingMarkers);
    const markers = visibleCandles
      .filter((c) => markerSet.has(c.resolvedIndex))
      .map((c) => ({
        time: toUtcTimestamp(c.timestamp) as Time,
        position: 'aboveBar' as const,
        color: '#0369a1',
        shape: 'arrowDown' as const,
        text: `S${c.resolvedIndex}`,
      }));
    markersPluginRef.current.setMarkers(markers);
  }, [swingMarkers, visibleCandles]);

  // Sync chart pan/zoom options to explicit toolMode (prevents touch conflict in draw mode)
  useEffect(() => {
    const chart = chartRef.current;
    if (!chart) return;

    if (toolMode === 'pan') {
      chart.applyOptions({
        handleScroll: {
          mouseWheel: true,
          pressedMouseMove: true,
          horzTouchDrag: true,
          vertTouchDrag: false,
        },
        handleScale: {
          mouseWheel: true,
          pinch: false,
          axisPressedMouseMove: { time: true, price: true },
        },
      });
    } else if (toolMode === 'zoom') {
      chart.applyOptions({
        handleScroll: {
          mouseWheel: false,
          pressedMouseMove: false,
          horzTouchDrag: false,
          vertTouchDrag: false,
        },
        handleScale: {
          mouseWheel: true,
          pinch: true,
          axisPressedMouseMove: { time: true, price: true },
        },
      });
    } else {
      chart.applyOptions({
        handleScroll: false,
        handleScale: false,
      });
    }
  }, [toolMode]);

  // Keep zone overlay aligned when visible range or time scale changes (pan, zoom, autoscale)
  useEffect(() => {
    const chart = chartRef.current;
    if (!chart) return;
    const handler = () => {
      syncZoneCoords();
      requestAnimationFrame(syncZoneCoords);
    };
    chart.timeScale().subscribeVisibleLogicalRangeChange(handler);
    chart.timeScale().subscribeVisibleTimeRangeChange(handler);
    chart.timeScale().subscribeSizeChange(handler);
    return () => {
      chart.timeScale().unsubscribeVisibleLogicalRangeChange(handler);
      chart.timeScale().unsubscribeVisibleTimeRangeChange(handler);
      chart.timeScale().unsubscribeSizeChange(handler);
    };
  }, [syncZoneCoords]);

  // Handle candle selection and swing-marker toggling
  useEffect(() => {
    const chart = chartRef.current;
    if (!chart) return;

    const onClick = (param: { time?: Time; point?: { x: number; y: number } }) => {
      if (toolMode === 'draw' && drawSubMode === 'zone' && !zone && seriesRef.current) {
        const y = param.point?.y;
        const tappedPrice = y !== undefined ? seriesRef.current.coordinateToPrice(y) : null;
        if (tappedPrice !== null) {
          const halfSpan = Math.min(2, maxZoneWidth / 2);
          onZoneChange(
            clampZoneInterval(tappedPrice - halfSpan, tappedPrice + halfSpan, maxZoneWidth, 'high'),
          );
          return;
        }
      }

      if (typeof param.time !== 'number') return;
      const idx = timeToIndexMap.get(param.time);
      if (idx === undefined) return;

      onSelectCandle(idx);

      if (toolMode === 'draw' && drawSubMode === 'swing') {
        const exists = swingMarkers.includes(idx);
        const next = exists
          ? swingMarkers.filter((m) => m !== idx)
          : [...swingMarkers, idx].sort((a, b) => a - b);
        onSwingMarkersChange(next);
      }
    };

    chart.subscribeClick(onClick);

    const onCrosshairMove = (param: { time?: Time }) => {
      if (typeof param.time !== 'number') {
        setHoveredCandleIndex(null);
        return;
      }
      const idx = timeToIndexMap.get(param.time);
      setHoveredCandleIndex(idx ?? null);
    };
    chart.subscribeCrosshairMove(onCrosshairMove);

    return () => {
      chart.unsubscribeClick(onClick);
      chart.unsubscribeCrosshairMove(onCrosshairMove);
    };
  }, [
    timeToIndexMap,
    toolMode,
    drawSubMode,
    zone,
    maxZoneWidth,
    swingMarkers,
    onZoneChange,
    onSelectCandle,
    onSwingMarkersChange,
  ]);

  const handleZoneHandlePointerDown =
    (handle: 'low' | 'high') => (e: React.PointerEvent<HTMLButtonElement>) => {
      e.stopPropagation();
      e.preventDefault();
      activeDragRef.current = handle;
      e.currentTarget.setPointerCapture(e.pointerId);
    };

  const handleZoneHandlePointerMove = (e: React.PointerEvent<HTMLButtonElement>) => {
    const active = activeDragRef.current;
    if (!active || !zone || !containerRef.current || !seriesRef.current) return;
    e.stopPropagation();
    e.preventDefault();

    const rect = containerRef.current.getBoundingClientRect();
    const localY = Math.max(0, Math.min(rect.height, e.clientY - rect.top));
    const nextPrice = seriesRef.current.coordinateToPrice(localY);
    if (nextPrice === null) return;

    const clamped =
      active === 'high'
        ? clampZoneInterval(zone.low, nextPrice, maxZoneWidth, 'high')
        : clampZoneInterval(nextPrice, zone.high, maxZoneWidth, 'low');

    onZoneChange(clamped);
  };

  const handleZoneHandlePointerUp = (e: React.PointerEvent<HTMLButtonElement>) => {
    if (activeDragRef.current) {
      activeDragRef.current = null;
      if (e.currentTarget.hasPointerCapture(e.pointerId)) {
        e.currentTarget.releasePointerCapture(e.pointerId);
      }
    }
  };

  const handleZoneHandleKeyDown =
    (handle: 'low' | 'high') => (e: React.KeyboardEvent<HTMLButtonElement>) => {
      if (e.key === 'Escape') {
        e.preventDefault();
        onToolModeChange('pan');
        return;
      }
      if (!zone) return;

      const step = e.shiftKey || e.key === 'PageUp' || e.key === 'PageDown' ? 2.0 : 0.5;
      let delta = 0;
      if (e.key === 'ArrowUp' || e.key === 'ArrowRight' || e.key === 'PageUp') {
        delta = step;
      } else if (e.key === 'ArrowDown' || e.key === 'ArrowLeft' || e.key === 'PageDown') {
        delta = -step;
      } else {
        return;
      }

      e.preventDefault();
      e.stopPropagation();

      const clamped =
        handle === 'high'
          ? clampZoneInterval(zone.low, zone.high + delta, maxZoneWidth, 'high')
          : clampZoneInterval(zone.low + delta, zone.high, maxZoneWidth, 'low');
      onZoneChange(clamped);
    };

  const handleChartKeyDown = (e: React.KeyboardEvent<HTMLDivElement>) => {
    if (e.key === 'Escape' && toolMode === 'draw') {
      e.preventDefault();
      onToolModeChange('pan');
      return;
    }

    if (visibleCandles.length === 0) return;

    if (e.key === 'ArrowLeft' || e.key === 'ArrowRight') {
      e.preventDefault();
      const step = e.shiftKey ? 5 : 1;
      const currentPos =
        selectedCandleIndex === null
          ? 0
          : visibleCandles.findIndex((c) => c.resolvedIndex === selectedCandleIndex);
      const basePos = currentPos === -1 ? 0 : currentPos;
      const nextPos =
        e.key === 'ArrowRight'
          ? Math.min(visibleCandles.length - 1, basePos + step)
          : Math.max(0, basePos - step);
      const target = visibleCandles[nextPos];
      if (target) {
        onSelectCandle(target.resolvedIndex);
      }
      return;
    }

    if (
      (e.key === 'Enter' || e.key === ' ') &&
      toolMode === 'draw' &&
      drawSubMode === 'swing' &&
      selectedCandleIndex !== null
    ) {
      e.preventDefault();
      const exists = swingMarkers.includes(selectedCandleIndex);
      const next = exists
        ? swingMarkers.filter((m) => m !== selectedCandleIndex)
        : [...swingMarkers, selectedCandleIndex].sort((a, b) => a - b);
      onSwingMarkersChange(next);
    }
  };

  const handleZoomStep = (direction: 'in' | 'out' | 'reset') => {
    const chart = chartRef.current;
    if (!chart) return;
    if (direction === 'reset') {
      chart.timeScale().fitContent();
      chart.priceScale('right').applyOptions({ autoScale: true });
      syncZoneCoords();
      return;
    }
    const range = chart.timeScale().getVisibleLogicalRange();
    if (!range) return;
    const span = range.to - range.from;
    const factor = direction === 'in' ? 0.72 : 1.38;
    const nextSpan = Math.max(4, span * factor);
    const center = (range.from + range.to) / 2;
    chart.timeScale().setVisibleLogicalRange({
      from: center - nextSpan / 2,
      to: center + nextSpan / 2,
    });
    requestAnimationFrame(syncZoneCoords);
  };

  const modeButtons: { id: ChartToolMode; label: string; tooltip: string }[] = [
    { id: 'pan', label: 'Pan', tooltip: 'Pan Chart' },
    { id: 'zoom', label: 'Zoom', tooltip: 'Zoom Chart' },
    { id: 'draw', label: 'Draw', tooltip: 'Draw Tools' },
  ];

  const renderModeIcon = (id: ChartToolMode) => {
    if (id === 'pan') {
      return (
        <svg
          aria-hidden="true"
          viewBox="0 0 24 24"
          fill="none"
          stroke="currentColor"
          strokeWidth="2"
          strokeLinecap="round"
          strokeLinejoin="round"
          className="h-5 w-5 shrink-0"
        >
          <path d="M5 9l-3 3 3 3" />
          <path d="M9 5l3-3 3 3" />
          <path d="M15 19l-3 3-3-3" />
          <path d="M19 9l3 3-3 3" />
          <path d="M2 12h20" />
          <path d="M12 2v20" />
        </svg>
      );
    }
    if (id === 'zoom') {
      return (
        <svg
          aria-hidden="true"
          viewBox="0 0 24 24"
          fill="none"
          stroke="currentColor"
          strokeWidth="2"
          strokeLinecap="round"
          strokeLinejoin="round"
          className="h-5 w-5 shrink-0"
        >
          <circle cx="11" cy="11" r="7" />
          <path d="M20 20l-3.5-3.5" />
        </svg>
      );
    }
    return (
      <svg
        aria-hidden="true"
        viewBox="0 0 24 24"
        fill="none"
        stroke="currentColor"
        strokeWidth="2"
        strokeLinecap="round"
        strokeLinejoin="round"
        className="h-5 w-5 shrink-0"
      >
        <path d="M12 20h9" />
        <path d="M16.5 3.5a2.12 2.12 0 1 1 3 3L7 19l-4 1 1-4Z" />
      </svg>
    );
  };

  const tooltipClass =
    'pointer-events-none invisible absolute bottom-full left-1/2 z-30 mb-1.5 -translate-x-1/2 whitespace-nowrap rounded-lg bg-slate-900 px-2.5 py-1 text-[11px] font-bold text-white opacity-0 shadow-md transition-opacity group-hover:visible group-hover:opacity-100 peer-focus-visible:visible peer-focus-visible:opacity-100 motion-reduce:transition-none';

  const liveAnnouncement = useMemo(() => {
    const parts: string[] = [`Tool mode: ${toolMode}.`];
    if (zone) {
      parts.push(`Zone low ${zone.low}, high ${zone.high}.`);
    }
    if (swingMarkers.length > 0) {
      parts.push(`Swing markers at candles ${swingMarkers.join(', ')}.`);
    }
    if (selectedCandle) {
      parts.push(
        `Selected candle ${selectedCandle.resolvedIndex}: open ${selectedCandle.open}, high ${selectedCandle.high}, low ${selectedCandle.low}, close ${selectedCandle.close}.`,
      );
    }
    return parts.join(' ');
  }, [toolMode, zone, swingMarkers, selectedCandle]);

  return (
    <div className="space-y-3 landscape:max-lg:space-y-1.5" data-testid="insyte-chart-wrapper">
      {devBannerLabel ? (
        <div
          role="status"
          className="rounded border border-amber-400 bg-amber-50 px-3 py-1.5 text-xs font-bold text-amber-950"
        >
          {devBannerLabel} — Not historical data; not a real instrument.
        </div>
      ) : null}

      {/* Explicit reversible icon tool mode bar (>=44x44 touch targets with hover tooltips) */}
      <div
        role="toolbar"
        aria-label="Chart tool modes"
        className="flex flex-wrap items-center gap-2"
      >
        {modeButtons.map((btn) => {
          const active = toolMode === btn.id;
          return (
            <div key={btn.id} className="group relative inline-flex">
              <button
                type="button"
                aria-label={btn.label}
                aria-pressed={active}
                title={btn.tooltip}
                onClick={() => onToolModeChange(btn.id)}
                className={`peer relative inline-flex min-h-[44px] min-w-[44px] items-center justify-center rounded-xl border-2 p-2 transition-colors focus-visible:outline-none focus-visible:ring-2 focus-visible:ring-sky-600 focus-visible:ring-offset-2 motion-reduce:transition-none ${
                  active
                    ? 'border-[#0f172a] border-b-2 bg-slate-900 text-white'
                    : 'border-slate-300 border-b-4 bg-white text-slate-900 hover:bg-slate-100'
                }`}
              >
                {active ? (
                  <span
                    aria-hidden="true"
                    className="absolute top-1.5 right-1.5 h-1.5 w-1.5 rounded-full bg-white"
                  />
                ) : null}
                {renderModeIcon(btn.id)}
              </button>
              <span aria-hidden="true" className={tooltipClass}>
                {btn.tooltip}
              </span>
            </div>
          );
        })}

        <AnimatedSubToolbar
          mode={toolMode === 'zoom' || toolMode === 'draw' ? toolMode : null}
          renderContent={(activeMode) =>
            activeMode === 'zoom' ? (
              <>
            <div className="group relative inline-flex">
              <button
                type="button"
                aria-label="Zoom in"
                title="Zoom In"
                onClick={() => handleZoomStep('in')}
                className="peer inline-flex min-h-[44px] min-w-[44px] items-center justify-center rounded-xl border-2 border-b-4 border-slate-300 bg-white p-2 text-slate-900 hover:bg-slate-100 focus-visible:outline-none focus-visible:ring-2 focus-visible:ring-sky-600"
              >
                <svg
                  aria-hidden="true"
                  viewBox="0 0 24 24"
                  fill="none"
                  stroke="currentColor"
                  strokeWidth="2"
                  strokeLinecap="round"
                  strokeLinejoin="round"
                  className="h-5 w-5"
                >
                  <circle cx="11" cy="11" r="7" />
                  <path d="M20 20l-3.5-3.5" />
                  <path d="M11 8v6M8 11h6" />
                </svg>
              </button>
              <span aria-hidden="true" className={tooltipClass}>
                Zoom In
              </span>
            </div>

            <div className="group relative inline-flex">
              <button
                type="button"
                aria-label="Zoom out"
                title="Zoom Out"
                onClick={() => handleZoomStep('out')}
                className="peer inline-flex min-h-[44px] min-w-[44px] items-center justify-center rounded-xl border-2 border-b-4 border-slate-300 bg-white p-2 text-slate-900 hover:bg-slate-100 focus-visible:outline-none focus-visible:ring-2 focus-visible:ring-sky-600"
              >
                <svg
                  aria-hidden="true"
                  viewBox="0 0 24 24"
                  fill="none"
                  stroke="currentColor"
                  strokeWidth="2"
                  strokeLinecap="round"
                  strokeLinejoin="round"
                  className="h-5 w-5"
                >
                  <circle cx="11" cy="11" r="7" />
                  <path d="M20 20l-3.5-3.5" />
                  <path d="M8 11h6" />
                </svg>
              </button>
              <span aria-hidden="true" className={tooltipClass}>
                Zoom Out
              </span>
            </div>

            <div className="group relative inline-flex">
              <button
                type="button"
                aria-label="Reset chart zoom"
                title="Fit to Screen"
                onClick={() => handleZoomStep('reset')}
                className="peer inline-flex min-h-[44px] min-w-[44px] items-center justify-center rounded-xl border-2 border-b-4 border-slate-300 bg-white p-2 text-slate-900 hover:bg-slate-100 focus-visible:outline-none focus-visible:ring-2 focus-visible:ring-sky-600"
              >
                <svg
                  aria-hidden="true"
                  viewBox="0 0 24 24"
                  fill="none"
                  stroke="currentColor"
                  strokeWidth="2"
                  strokeLinecap="round"
                  strokeLinejoin="round"
                  className="h-5 w-5"
                >
                  <path d="M4 9V4h5" />
                  <path d="M20 9V4h-5" />
                  <path d="M4 15v5h5" />
                  <path d="M20 15v5h-5" />
                </svg>
              </button>
              <span aria-hidden="true" className={tooltipClass}>
                Fit to Screen
              </span>
            </div>
              </>
            ) : (
              <>
            {onDrawSubModeChange ? (
              <>
                <div className="group relative inline-flex">
                  <button
                    type="button"
                    aria-label="Zone"
                    aria-pressed={drawSubMode === 'zone'}
                    title="Price Zone"
                    onClick={() => onDrawSubModeChange('zone')}
                    className={`peer inline-flex min-h-[44px] min-w-[44px] items-center justify-center rounded-xl border-2 p-2 focus-visible:outline-none focus-visible:ring-2 focus-visible:ring-sky-500 ${
                      drawSubMode === 'zone'
                        ? 'border-sky-700 border-b-2 bg-sky-100 text-sky-950'
                        : 'border-slate-300 border-b-4 bg-white text-slate-800 hover:bg-slate-100'
                    }`}
                  >
                    <svg
                      aria-hidden="true"
                      viewBox="0 0 24 24"
                      fill="none"
                      stroke="currentColor"
                      strokeWidth="2"
                      strokeLinecap="round"
                      strokeLinejoin="round"
                      className="h-5 w-5"
                    >
                      <rect x="3" y="7" width="18" height="10" rx="1.5" fill="currentColor" fillOpacity="0.18" />
                      <path d="M3 7h18M3 17h18" />
                    </svg>
                  </button>
                  <span aria-hidden="true" className={tooltipClass}>
                    Price Zone
                  </span>
                </div>

                <div className="group relative inline-flex">
                  <button
                    type="button"
                    aria-label="Swing Marker"
                    aria-pressed={drawSubMode === 'swing'}
                    title="Swing Marker"
                    onClick={() => onDrawSubModeChange('swing')}
                    className={`peer inline-flex min-h-[44px] min-w-[44px] items-center justify-center rounded-xl border-2 p-2 focus-visible:outline-none focus-visible:ring-2 focus-visible:ring-sky-500 ${
                      drawSubMode === 'swing'
                        ? 'border-sky-700 border-b-2 bg-sky-100 text-sky-950'
                        : 'border-slate-300 border-b-4 bg-white text-slate-800 hover:bg-slate-100'
                    }`}
                  >
                    <svg
                      aria-hidden="true"
                      viewBox="0 0 24 24"
                      fill="none"
                      stroke="currentColor"
                      strokeWidth="2"
                      strokeLinecap="round"
                      strokeLinejoin="round"
                      className="h-5 w-5"
                    >
                      <path d="M3 16l5-7 5 5 5-8 3 4" />
                      <circle cx="8" cy="9" r="2" fill="currentColor" />
                      <circle cx="18" cy="6" r="2" fill="currentColor" />
                    </svg>
                  </button>
                  <span aria-hidden="true" className={tooltipClass}>
                    Swing Marker
                  </span>
                </div>

                <AnimatedSubItem open={drawSubMode === 'zone'}>
                  <div className="group relative inline-flex">
                    <button
                      type="button"
                      aria-label={zone ? 'Clear Zone' : 'Place Zone'}
                      title={zone ? 'Clear Zone' : 'Place Zone'}
                      onClick={() => {
                        if (zone) {
                          onZoneChange(null);
                        } else {
                          const mid = visibleCandles[visibleCandles.length - 1];
                          const center = mid ? Number(mid.close) : 100;
                          const halfSpan = Math.min(2, maxZoneWidth / 2);
                          onZoneChange(
                            clampZoneInterval(
                              center - halfSpan,
                              center + halfSpan,
                              maxZoneWidth,
                              'high',
                            ),
                          );
                        }
                      }}
                      className="peer inline-flex min-h-[44px] min-w-[44px] items-center justify-center rounded-xl border-2 border-b-4 border-slate-300 bg-white p-2 text-slate-900 hover:bg-slate-100 focus-visible:outline-none focus-visible:ring-2 focus-visible:ring-sky-600"
                    >
                      {zone ? (
                        <svg
                          aria-hidden="true"
                          viewBox="0 0 24 24"
                          fill="none"
                          stroke="currentColor"
                          strokeWidth="2"
                          strokeLinecap="round"
                          strokeLinejoin="round"
                          className="h-5 w-5"
                        >
                          <path d="M3 6h18" />
                          <path d="M8 6V4h8v2" />
                          <path d="M19 6l-1 14H6L5 6" />
                          <path d="M10 11v5M14 11v5" />
                        </svg>
                      ) : (
                        <svg
                          aria-hidden="true"
                          viewBox="0 0 24 24"
                          fill="none"
                          stroke="currentColor"
                          strokeWidth="2"
                          strokeLinecap="round"
                          strokeLinejoin="round"
                          className="h-5 w-5"
                        >
                          <rect x="3" y="6" width="18" height="12" rx="2" strokeDasharray="3 2" />
                          <path d="M12 9v6M9 12h6" />
                        </svg>
                      )}
                    </button>
                    <span aria-hidden="true" className={tooltipClass}>
                      {zone ? 'Clear Zone' : 'Place Zone'}
                    </span>
                  </div>
                </AnimatedSubItem>
              </>
            ) : null}

            <div className="group relative inline-flex">
              <button
                type="button"
                aria-label="Exit Draw Mode"
                title="Exit Draw Mode"
                onClick={() => onToolModeChange('pan')}
                className="peer inline-flex min-h-[44px] min-w-[44px] items-center justify-center rounded-xl border-2 border-b-4 border-red-300 bg-red-50 p-2 text-red-900 hover:bg-red-100 focus-visible:outline-none focus-visible:ring-2 focus-visible:ring-red-600"
              >
                <svg
                  aria-hidden="true"
                  viewBox="0 0 24 24"
                  fill="none"
                  stroke="currentColor"
                  strokeWidth="2.2"
                  strokeLinecap="round"
                  strokeLinejoin="round"
                  className="h-5 w-5"
                >
                  <circle cx="12" cy="12" r="9" />
                  <path d="M15 9l-6 6M9 9l6 6" />
                </svg>
              </button>
              <span aria-hidden="true" className={tooltipClass}>
                Exit Draw Mode
              </span>
            </div>
              </>
            )
          }
        />
      </div>

      {/* Chart Canvas + Zone Overlay (keyboard-navigable region with text alternative) */}
      <div
        data-testid="chart-surface"
        role="region"
        tabIndex={0}
        onKeyDown={handleChartKeyDown}
        aria-label={`Interactive candlestick chart (${visibleCandles.length} candles). Use Left/Right arrows to step candles, Shift+Arrows for 5 candles, Enter or Space to toggle swing marker in Draw Swing mode, Escape to exit Draw mode.`}
        className={`relative h-[240px] w-full overflow-hidden rounded-lg border border-slate-400 bg-white focus-visible:outline-none focus-visible:ring-2 focus-visible:ring-sky-600 landscape:max-lg:h-[72px] lg:h-[440px] ${toolMode === 'draw' ? 'touch-none overscroll-none' : 'touch-pan-y'
          }`}
      >
        <div ref={containerRef} className="h-full w-full" />

        {legendCandle ? (
          <div
            aria-hidden="true"
            className="pointer-events-none absolute top-1.5 left-2 z-10 hidden flex-wrap gap-2 rounded bg-white/85 px-2 py-0.5 text-[11px] font-medium text-[#131722] sm:flex"
          >
            <span>O {legendCandle.open}</span>
            <span>H {legendCandle.high}</span>
            <span>L {legendCandle.low}</span>
            <span>C {legendCandle.close}</span>
            <span>Vol {legendCandle.volume}</span>
          </div>
        ) : null}

        {zone && zoneCoords ? (
          <div
            data-testid="zone-overlay"
            aria-label={`Price zone ${zone.low} to ${zone.high}`}
            style={{
              top: `${Math.max(0, zoneCoords.top)}px`,
              height: `${Math.max(8, zoneCoords.bottom - zoneCoords.top)}px`,
            }}
            className="pointer-events-none absolute inset-x-0 border-y-2 border-sky-800 bg-sky-400/20"
          >
            <button
              type="button"
              role="slider"
              data-testid="zone-handle-high"
              aria-label="High zone handle"
              aria-valuemin={zone.low}
              aria-valuemax={Number((zone.low + maxZoneWidth).toFixed(2))}
              aria-valuenow={zone.high}
              aria-valuetext={`${zone.high}`}
              onKeyDown={handleZoneHandleKeyDown('high')}
              onPointerDown={handleZoneHandlePointerDown('high')}
              onPointerMove={handleZoneHandlePointerMove}
              onPointerUp={handleZoneHandlePointerUp}
              onPointerCancel={handleZoneHandlePointerUp}
              className="pointer-events-auto absolute top-0 left-4 z-10 flex min-h-[44px] min-w-[44px] touch-none items-center justify-center rounded-md border border-sky-800 bg-white px-2 text-xs font-bold text-sky-950 shadow-sm focus-visible:outline-none focus-visible:ring-2 focus-visible:ring-sky-600"
            >
              <svg
                aria-hidden="true"
                viewBox="0 0 16 16"
                fill="none"
                stroke="currentColor"
                strokeWidth="2.2"
                strokeLinecap="round"
                strokeLinejoin="round"
                className="mr-1 h-3.5 w-3.5 shrink-0"
              >
                <path d="M4 10l4-4 4 4" />
              </svg>
              {zone.high}
            </button>

            <button
              type="button"
              role="slider"
              data-testid="zone-handle-low"
              aria-label="Low zone handle"
              aria-valuemin={Number((zone.high - maxZoneWidth).toFixed(2))}
              aria-valuemax={zone.high}
              aria-valuenow={zone.low}
              aria-valuetext={`${zone.low}`}
              onKeyDown={handleZoneHandleKeyDown('low')}
              onPointerDown={handleZoneHandlePointerDown('low')}
              onPointerMove={handleZoneHandlePointerMove}
              onPointerUp={handleZoneHandlePointerUp}
              onPointerCancel={handleZoneHandlePointerUp}
              className="pointer-events-auto absolute bottom-0 left-28 z-10 flex min-h-[44px] min-w-[44px] touch-none items-center justify-center rounded-md border border-sky-800 bg-white px-2 text-xs font-bold text-sky-950 shadow-sm focus-visible:outline-none focus-visible:ring-2 focus-visible:ring-sky-600"
            >
              <svg
                aria-hidden="true"
                viewBox="0 0 16 16"
                fill="none"
                stroke="currentColor"
                strokeWidth="2.2"
                strokeLinecap="round"
                strokeLinejoin="round"
                className="mr-1 h-3.5 w-3.5 shrink-0"
              >
                <path d="M4 6l4 4 4-4" />
              </svg>
              {zone.low}
            </button>
          </div>
        ) : null}
      </div>

      {/* Live text alternative for screen readers announcing current chart/zone/swing state */}
      <p data-testid="chart-live-readout" role="status" aria-live="polite" className="sr-only">
        {liveAnnouncement}
      </p>

      {/* Selected Candle OHLC / Body / Wick Display (display only, no correctness check) */}
      {selectedCandle ? (
        <dl
          data-testid="candle-inspector"
          className="grid grid-cols-2 gap-2 rounded-lg border border-slate-300 bg-slate-50 p-3 text-xs text-slate-900 sm:grid-cols-4"
        >
          <div>
            <dt className="text-slate-700">Candle #{selectedCandle.resolvedIndex}</dt>
            <dd className="flex items-center gap-1 font-semibold">
              <span aria-hidden="true" className="inline-flex items-center">
                {Number(selectedCandle.close) > Number(selectedCandle.open) ? (
                  <svg
                    viewBox="0 0 16 16"
                    fill="currentColor"
                    className="h-3.5 w-3.5 text-emerald-700"
                  >
                    <path d="M8 3l5 9H3l5-9z" />
                  </svg>
                ) : Number(selectedCandle.close) < Number(selectedCandle.open) ? (
                  <svg viewBox="0 0 16 16" fill="currentColor" className="h-3.5 w-3.5 text-red-700">
                    <path d="M8 13L3 4h10l-5 9z" />
                  </svg>
                ) : (
                  <svg
                    viewBox="0 0 16 16"
                    fill="currentColor"
                    className="h-3.5 w-3.5 text-slate-600"
                  >
                    <rect x="2" y="7" width="12" height="2" rx="1" />
                  </svg>
                )}
              </span>
              <span>
                {Number(selectedCandle.close) > Number(selectedCandle.open)
                  ? 'Bullish'
                  : Number(selectedCandle.close) < Number(selectedCandle.open)
                    ? 'Bearish'
                    : 'Doji'}
              </span>
            </dd>
          </div>
          <div>
            <dt className="text-slate-700">O / H / L / C</dt>
            <dd className="font-semibold">
              {selectedCandle.open} / {selectedCandle.high} / {selectedCandle.low} /{' '}
              {selectedCandle.close}
            </dd>
          </div>
          <div>
            <dt className="text-slate-700">Body</dt>
            <dd className="font-semibold">
              {Math.abs(Number(selectedCandle.close) - Number(selectedCandle.open)).toFixed(2)}
            </dd>
          </div>
          <div>
            <dt className="text-slate-700">Upper / Lower Wick</dt>
            <dd className="font-semibold">
              {(
                Number(selectedCandle.high) -
                Math.max(Number(selectedCandle.open), Number(selectedCandle.close))
              ).toFixed(2)}{' '}
              /{' '}
              {(
                Math.min(Number(selectedCandle.open), Number(selectedCandle.close)) -
                Number(selectedCandle.low)
              ).toFixed(2)}
            </dd>
          </div>
        </dl>
      ) : null}
    </div>
  );
}
