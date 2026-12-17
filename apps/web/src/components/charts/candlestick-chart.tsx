"use client";

import { useEffect, useMemo, useRef, useState } from "react";
import {
  ColorType,
  CrosshairMode,
  createChart,
  LineStyle,
  TickMarkType,
  type IChartApi,
  type ISeriesApi,
  type SeriesMarker,
  type Time,
  type UTCTimestamp,
} from "lightweight-charts";
import { HelpCircle, Info, Maximize2, Minimize2, RotateCcw, X, ZoomIn, ZoomOut } from "lucide-react";
import type {
  IndicatorPoint,
  IndicatorsResponse,
  OHLCVBar,
  SignalMarker,
} from "@/lib/api/engine";
import {
  CHART_TYPE_OPTIONS,
  type ChartInfoCard,
  type ChartType,
  explainBarClick,
  getLiveIndicatorNote,
  OSCILLATOR_GUIDES,
  OVERLAY_GUIDES,
} from "./chart-explainer";

export type OverlayId =
  | "ema9"
  | "ema20"
  | "ema50"
  | "ema100"
  | "ema200"
  | "hma20"
  | "wma20"
  | "dema20"
  | "tema20"
  | "sma20"
  | "sma50"
  | "sma200"
  | "alligator"
  | "envelope"
  | "camarilla"
  | "linreg"
  | "chandelier"
  | "supertrend"
  | "psar"
  | "vwap"
  | "bb"
  | "keltner"
  | "ichimoku"
  | "donchian"
  | "ut_bot"
  | "fib"
  | "levels"
  | "signals";

export type OscillatorId =
  | "rsi14"
  | "stoch_rsi"
  | "macd"
  | "chop14"
  | "zscore20"
  | "aroon"
  | "vortex"
  | "stoch"
  | "adx"
  | "cci20"
  | "mfi14"
  | "willr14"
  | "roc12"
  | "ao"
  | "cmf20"
  | "ad_line"
  | "atr14"
  | "trix15"
  | "uo"
  | "force13"
  | "obv"
  | "mom10"
  | "rvi10"
  | "chaikin_osc"
  | "dpo20"
  | "eom14"
  | "mass25"
  | "vol_osc"
  | "kst"
  | "coppock"
  | "elder_ray"
  | "hv20"
  | "stddev20"
  | "squeeze_mom"
  | "none";

interface CandlestickChartProps {
  bars: OHLCVBar[];
  liveBar?: OHLCVBar | null;
  theme?: "light" | "dark";
  snapshot?: IndicatorsResponse["snapshot"];
  overlays?: IndicatorsResponse["overlays"];
  oscillators?: IndicatorsResponse["oscillators"];
  signals?: SignalMarker[];
  supportLevel?: number | null;
  resistanceLevel?: number | null;
  fib382?: number | null;
  fib500?: number | null;
  fib618?: number | null;
  stopLoss?: number | null;
  takeProfit?: number | null;
  activeOverlays: OverlayId[];
  activeOscillator: OscillatorId;
  onToggleOverlay?: (id: OverlayId) => void;
  strongOnlySignals?: boolean;
  unavailableReason?: string | null;
  isFullscreen?: boolean;
  onToggleFullscreen?: () => void;
}

const _OSC_TITLES: Record<OscillatorId, string> = {
  rsi14: "RSI (14) · Below 30 = Oversold (Buy Zone) · Above 70 = Overbought",
  stoch_rsi: "Stoch RSI (14,14,3) · Blue = %K · Orange = %D · <20 Buy / >80 Sell",
  macd: "MACD (12, 26, 9) · Blue = MACD · Orange = Signal · Bars = Momentum",
  chop14: "Choppiness Index (14) · <38.2 Clean Trend · >61.8 Choppy Sideways (Wait)",
  zscore20: "Price Z-Score (20) · +2σ Stretched High · -2σ Discount Mean Reversion",
  aroon: "Aroon (25) · Green = Up · Red = Down · >70 Fresh Directional Trend",
  vortex: "Vortex (14) · Green = VI+ · Red = VI- · Bullish when VI+ > VI-",
  stoch: "Stochastic (14, 3) · Blue = %K · Orange = %D · 20/80 Zones",
  adx: "ADX (14) · Purple = ADX (>25 strong) · Green = +DI · Red = -DI",
  cci20: "CCI (20) · Above +100 = Breakout · Below -100 = Oversold",
  mfi14: "MFI (14) · Volume-Weighted Money Flow (20/80 Zones)",
  willr14: "Williams %R (14) · Below -80 = Oversold · Above -20 = Overbought",
  roc12: "ROC (12) · % Rate of Change Above/Below Zero Line",
  ao: "Awesome Oscillator (5/34) · Green = Rising Momentum · Red = Falling",
  cmf20: "Chaikin Money Flow (20) · > +0.05 Accumulation · < -0.05 Distribution",
  ad_line: "Accumulation / Distribution Line · Institutional Volume Flow",
  atr14: "ATR (14) · True Price Volatility Range Per Candle",
  trix15: "TRIX (15) · Triple-Smoothed EMA Momentum (>0 Bullish)",
  uo: "Ultimate Oscillator (7/14/28) · 30 Oversold / 70 Overbought",
  force13: "Elder Force Index (13) · Price Move × Volume Conviction",
  obv: "OBV · Cumulative Buying vs Selling Volume Flow",
  mom10: "Momentum (10) · Net 10-Bar Price Speed Above/Below 0",
  rvi10: "Relative Vigor Index (10) · Green = RVI · Red = Signal",
  chaikin_osc: "Chaikin Oscillator · 3/10 EMA of Accumulation/Distribution",
  dpo20: "Detrended Price Oscillator (20) · Short-Term Cycle Around Zero",
  eom14: "Ease of Movement (14) · Volume-Adjusted Price Mobility",
  mass25: "Mass Index (25) · >27 Reversal Bulge Alert",
  vol_osc: "Volume Oscillator (5/10 %) · Above +10% Confirms Breakouts",
  kst: "Know Sure Thing (KST) · Green = KST · Red = Signal",
  coppock: "Coppock Curve · Long-Term Bull Market Turn Detector (>0)",
  elder_ray: "Elder-Ray Index · Green = Bull Power · Red = Bear Power",
  hv20: "Historical Volatility (20) · Annualized Realized Swing %",
  stddev20: "Standard Deviation (20) · Statistical Price Dispersion",
  squeeze_mom: "Squeeze Momentum (LazyBear) · Zero-Cross & Expansion Predicts Breakouts",
  none: "",
};

const _OVERLAY_BADGES: Array<{ id: OverlayId; label: string; color: string }> = [
  { id: "ema9", label: "EMA 9", color: "#ec4899" },
  { id: "ema20", label: "EMA 20", color: "#0284c7" },
  { id: "ema50", label: "EMA 50", color: "#d97706" },
  { id: "ema100", label: "EMA 100", color: "#8b5cf6" },
  { id: "ema200", label: "EMA 200", color: "#4f46e5" },
  { id: "sma20", label: "SMA 20", color: "#0ea5e9" },
  { id: "sma50", label: "SMA 50", color: "#f97316" },
  { id: "sma200", label: "SMA 200", color: "#6366f1" },
  { id: "wma20", label: "WMA 20", color: "#14b8a6" },
  { id: "dema20", label: "DEMA 20", color: "#3b82f6" },
  { id: "tema20", label: "TEMA 20", color: "#a855f7" },
  { id: "hma20", label: "Hull MA 20", color: "#06b6d4" },
  { id: "alligator", label: "Alligator", color: "#10b981" },
  { id: "envelope", label: "Envelope ±2.5%", color: "#8b5cf6" },
  { id: "camarilla", label: "Camarilla Pivots", color: "#be123c" },
  { id: "linreg", label: "LinReg 50", color: "#0284c7" },
  { id: "chandelier", label: "Chandelier Exit", color: "#dc2626" },
  { id: "supertrend", label: "Supertrend", color: "#e11d48" },
  { id: "ut_bot", label: "UT Bot", color: "#06b6d4" },
  { id: "psar", label: "Parabolic SAR", color: "#f59e0b" },
  { id: "vwap", label: "VWAP", color: "#0d9488" },
  { id: "bb", label: "Bollinger", color: "#7c3aed" },
  { id: "keltner", label: "Keltner", color: "#0ea5e9" },
  { id: "ichimoku", label: "Ichimoku", color: "#2563eb" },
  { id: "donchian", label: "Donchian", color: "#14b8a6" },
  { id: "fib", label: "Fib Retrace", color: "#a855f7" },
  { id: "levels", label: "S1 / R1", color: "#ea580c" },
  { id: "signals", label: "Buy/Sell ▲▼", color: "#059669" },
];

type MainSeriesApi =
  | ISeriesApi<"Candlestick">
  | ISeriesApi<"Bar">
  | ISeriesApi<"Area">
  | ISeriesApi<"Line">
  | ISeriesApi<"Baseline">;

function toHeikinAshi(bars: OHLCVBar[]): OHLCVBar[] {
  const out: OHLCVBar[] = [];
  for (let i = 0; i < bars.length; i++) {
    const b = bars[i];
    const haClose = (b.open + b.high + b.low + b.close) / 4;
    const haOpen = i === 0 ? (b.open + b.close) / 2 : (out[i - 1].open + out[i - 1].close) / 2;
    const haHigh = Math.max(b.high, haOpen, haClose);
    const haLow = Math.min(b.low, haOpen, haClose);
    out.push({ time: b.time, open: haOpen, high: haHigh, low: haLow, close: haClose, volume: b.volume });
  }
  return out;
}

const _IST_CROSSHAIR_FMT = new Intl.DateTimeFormat("en-IN", {
  timeZone: "Asia/Kolkata",
  day: "2-digit",
  month: "short",
  year: "2-digit",
  hour: "2-digit",
  minute: "2-digit",
  hour12: false,
});
const _IST_TIME_FMT = new Intl.DateTimeFormat("en-IN", {
  timeZone: "Asia/Kolkata",
  hour: "2-digit",
  minute: "2-digit",
  hour12: false,
});
const _IST_DAY_FMT = new Intl.DateTimeFormat("en-IN", {
  timeZone: "Asia/Kolkata",
  day: "2-digit",
  month: "short",
});
const _IST_MONTH_FMT = new Intl.DateTimeFormat("en-IN", {
  timeZone: "Asia/Kolkata",
  month: "short",
  year: "2-digit",
});

function _timeToDate(time: Time): Date | null {
  if (typeof time === "number") return new Date(time * 1000);
  if (typeof time === "string") return new Date(time);
  if (time && typeof time === "object" && "year" in time) {
    return new Date(Date.UTC(time.year, time.month - 1, time.day));
  }
  return null;
}

function formatChartTimeIST(time: Time): string {
  const d = _timeToDate(time);
  if (!d || Number.isNaN(d.getTime())) return "";
  return `${_IST_CROSSHAIR_FMT.format(d)} IST`;
}

function formatTickMarkIST(time: Time, tickMarkType: TickMarkType): string {
  const d = _timeToDate(time);
  if (!d || Number.isNaN(d.getTime())) return "";
  if (tickMarkType === TickMarkType.Year) return String(d.getUTCFullYear());
  if (tickMarkType === TickMarkType.Month) return _IST_MONTH_FMT.format(d);
  if (tickMarkType === TickMarkType.DayOfMonth) return _IST_DAY_FMT.format(d);
  return _IST_TIME_FMT.format(d);
}

export function CandlestickChart({
  bars,
  liveBar,
  theme = "light",
  snapshot,
  overlays,
  oscillators,
  signals,
  supportLevel,
  resistanceLevel,
  fib382,
  fib500,
  fib618,
  stopLoss,
  takeProfit,
  activeOverlays,
  activeOscillator,
  onToggleOverlay,
  strongOnlySignals = false,
  unavailableReason,
  isFullscreen = false,
  onToggleFullscreen,
}: CandlestickChartProps) {
  const containerRef = useRef<HTMLDivElement | null>(null);
  const oscRef = useRef<HTMLDivElement | null>(null);
  const pointerDownRef = useRef<{ x: number; y: number } | null>(null);
  const mainChartRef = useRef<IChartApi | null>(null);
  const candleSeriesRef = useRef<MainSeriesApi | null>(null);
  const volumeSeriesRef = useRef<ISeriesApi<"Histogram"> | null>(null);

  const [chartType, setChartType] = useState<ChartType>("candles");
  const [hoveredBar, setHoveredBar] = useState<OHLCVBar | null>(null);
  const [hoveredSignal, setHoveredSignal] = useState<SignalMarker | null>(null);
  const [selectedInfo, setSelectedInfo] = useState<ChartInfoCard | null>(null);

  const validBars = useMemo(() => {
    const seen = new Set<number>();
    return (bars || [])
      .filter(
        (b) =>
          b != null &&
          Number.isFinite(b.time) &&
          Number.isFinite(b.open) &&
          Number.isFinite(b.high) &&
          Number.isFinite(b.low) &&
          Number.isFinite(b.close)
      )
      .sort((a, b) => a.time - b.time)
      .filter((b) => {
        if (seen.has(b.time)) return false;
        seen.add(b.time);
        return true;
      });
  }, [bars]);

  const displayBar =
    hoveredBar ||
    liveBar ||
    (validBars.length > 0 ? validBars[validBars.length - 1] : null);

  const isLight = theme === "light";
  const chartBg = isLight ? "#ffffff" : "#141a24";
  const chartText = isLight ? "#475569" : "#a8b7cc";
  const chartGrid = isLight ? "#f1f5f9" : "#1f2838";
  const chartBorder = isLight ? "#e2e8f0" : "#2e3a4f";
  const upColor = isLight ? "#059669" : "#34d399";
  const downColor = isLight ? "#dc2626" : "#f87171";

  useEffect(() => {
    const el = containerRef.current;
    if (!el || validBars.length === 0) {
      mainChartRef.current = null;
      candleSeriesRef.current = null;
      volumeSeriesRef.current = null;
      return;
    }

    const chart: IChartApi = createChart(el, {
      layout: {
        background: { type: ColorType.Solid, color: chartBg },
        textColor: chartText,
        fontFamily: "ui-sans-serif, system-ui, -apple-system, sans-serif",
        attributionLogo: false,
      },
      grid: {
        vertLines: { color: chartGrid, style: LineStyle.Dotted },
        horzLines: { color: chartGrid, style: LineStyle.Dotted },
      },
      crosshair: {
        mode: CrosshairMode.Normal,
        vertLine: { labelBackgroundColor: isLight ? "#0f172a" : "#263246" },
        horzLine: { labelBackgroundColor: isLight ? "#0f172a" : "#263246" },
      },
      handleScroll: {
        mouseWheel: true,
        pressedMouseMove: true,
        horzTouchDrag: true,
        vertTouchDrag: true,
      },
      handleScale: {
        axisPressedMouseMove: { time: true, price: true },
        mouseWheel: true,
        pinch: true,
      },
      kineticScroll: {
        mouse: true,
        touch: true,
      },
      width: el.clientWidth,
      height: isFullscreen
        ? Math.max(440, (typeof window !== "undefined" ? window.innerHeight : 820) - (activeOscillator !== "none" ? 330 : 210))
        : el.clientWidth < 640
          ? 310
          : 430,
      localization: {
        timeFormatter: formatChartTimeIST,
      },
      timeScale: {
        borderColor: chartBorder,
        timeVisible: true,
        rightOffset: 7,
        barSpacing: 9,
        minBarSpacing: 3,
        tickMarkFormatter: formatTickMarkIST,
      },
      rightPriceScale: {
        borderColor: chartBorder,
        scaleMargins: { top: 0.12, bottom: 0.2 },
      },
    });
    mainChartRef.current = chart;

    const displaySourceBars = chartType === "heikin_ashi" ? toHeikinAshi(validBars) : validBars;
    const isScalarSeries = chartType === "area" || chartType === "line" || chartType === "baseline";

    let candleSeries: MainSeriesApi;
    if (chartType === "bars") {
      const s = chart.addBarSeries({
        upColor,
        downColor,
        thinBars: false,
      });
      s.setData(
        displaySourceBars.map((b) => ({
          time: b.time as UTCTimestamp,
          open: b.open,
          high: b.high,
          low: b.low,
          close: b.close,
        }))
      );
      candleSeries = s;
    } else if (chartType === "area") {
      const s = chart.addAreaSeries({
        lineColor: upColor,
        topColor: isLight ? "rgba(5, 150, 105, 0.28)" : "rgba(16, 185, 129, 0.35)",
        bottomColor: isLight ? "rgba(5, 150, 105, 0.02)" : "rgba(16, 185, 129, 0.02)",
        lineWidth: 2,
      });
      s.setData(displaySourceBars.map((b) => ({ time: b.time as UTCTimestamp, value: b.close })));
      candleSeries = s;
    } else if (chartType === "line") {
      const s = chart.addLineSeries({
        color: "#0284c7",
        lineWidth: 2,
      });
      s.setData(displaySourceBars.map((b) => ({ time: b.time as UTCTimestamp, value: b.close })));
      candleSeries = s;
    } else if (chartType === "baseline") {
      const baseIdx = Math.max(0, displaySourceBars.length - 90);
      const basePrice = displaySourceBars[baseIdx]?.close ?? displaySourceBars[0].close;
      const s = chart.addBaselineSeries({
        baseValue: { type: "price", price: basePrice },
        topLineColor: upColor,
        topFillColor1: "rgba(5, 150, 105, 0.28)",
        topFillColor2: "rgba(5, 150, 105, 0.03)",
        bottomLineColor: downColor,
        bottomFillColor1: "rgba(220, 38, 38, 0.03)",
        bottomFillColor2: "rgba(220, 38, 38, 0.28)",
        lineWidth: 2,
      });
      s.setData(displaySourceBars.map((b) => ({ time: b.time as UTCTimestamp, value: b.close })));
      candleSeries = s;
    } else if (chartType === "hollow") {
      const s = chart.addCandlestickSeries({
        upColor: "transparent",
        downColor,
        borderUpColor: upColor,
        borderDownColor: downColor,
        borderVisible: true,
        wickUpColor: upColor,
        wickDownColor: downColor,
      });
      s.setData(
        displaySourceBars.map((b) => ({
          time: b.time as UTCTimestamp,
          open: b.open,
          high: b.high,
          low: b.low,
          close: b.close,
        }))
      );
      candleSeries = s;
    } else {
      const s = chart.addCandlestickSeries({
        upColor,
        downColor,
        borderVisible: false,
        wickUpColor: upColor,
        wickDownColor: downColor,
      });
      s.setData(
        displaySourceBars.map((b) => ({
          time: b.time as UTCTimestamp,
          open: b.open,
          high: b.high,
          low: b.low,
          close: b.close,
        }))
      );
      candleSeries = s;
    }
    candleSeriesRef.current = candleSeries;

    const barMap = new Map<number, OHLCVBar>();
    validBars.forEach((b) => barMap.set(b.time, b));

    const visibleSignals = (signals || []).filter(
      (s) => !strongOnlySignals || s.strength === "strong"
    );
    const signalMap = new Map<number, SignalMarker>();
    visibleSignals.forEach((s) => signalMap.set(s.time, s));
    void isScalarSeries;

    const hasOverlay = (id: OverlayId) => activeOverlays.includes(id);

    if (hasOverlay("signals") && visibleSignals.length > 0) {
      const sortedMarkers: SeriesMarker<Time>[] = [...visibleSignals]
        .sort((a, b) => a.time - b.time)
        .map((s) => ({
          time: s.time as UTCTimestamp,
          position: s.side === "BUY" ? "belowBar" : "aboveBar",
          color: s.side === "BUY" ? upColor : downColor,
          shape: s.side === "BUY" ? "arrowUp" : "arrowDown",
          text:
            s.strength === "strong"
              ? s.side === "BUY"
                ? "STRONG BUY"
                : "STRONG SELL"
              : s.side,
        }));
      candleSeries.setMarkers(sortedMarkers);
    }

    if (hasOverlay("levels")) {
      if (snapshot?.pivot && snapshot.pivot > 0) {
        candleSeries.createPriceLine({
          price: snapshot.pivot,
          color: "#64748b",
          lineWidth: 1,
          lineStyle: LineStyle.Dotted,
          axisLabelVisible: true,
          title: "P",
        });
      }
      if (supportLevel && supportLevel > 0) {
        candleSeries.createPriceLine({
          price: supportLevel,
          color: upColor,
          lineWidth: 1,
          lineStyle: LineStyle.Dashed,
          axisLabelVisible: true,
          title: "S1",
        });
      }
      if (snapshot?.support_2 && snapshot.support_2 > 0) {
        candleSeries.createPriceLine({
          price: snapshot.support_2,
          color: upColor,
          lineWidth: 1,
          lineStyle: LineStyle.Dotted,
          axisLabelVisible: true,
          title: "S2",
        });
      }
      if (resistanceLevel && resistanceLevel > 0) {
        candleSeries.createPriceLine({
          price: resistanceLevel,
          color: "#ea580c",
          lineWidth: 1,
          lineStyle: LineStyle.Dashed,
          axisLabelVisible: true,
          title: "R1",
        });
      }
      if (snapshot?.resistance_2 && snapshot.resistance_2 > 0) {
        candleSeries.createPriceLine({
          price: snapshot.resistance_2,
          color: "#ea580c",
          lineWidth: 1,
          lineStyle: LineStyle.Dotted,
          axisLabelVisible: true,
          title: "R2",
        });
      }
    }

    if (hasOverlay("camarilla")) {
      const camLines: Array<[number | null | undefined, string, string]> = [
        [snapshot?.camarilla_h4, "H4", "#dc2626"],
        [snapshot?.camarilla_h3, "H3", "#f97316"],
        [snapshot?.camarilla_l3, "L3", "#0d9488"],
        [snapshot?.camarilla_l4, "L4", "#059669"],
      ];
      camLines.forEach(([pxVal, lbl, col]) => {
        if (pxVal && pxVal > 0) {
          candleSeries.createPriceLine({
            price: pxVal,
            color: col,
            lineWidth: 1,
            lineStyle: LineStyle.Dashed,
            axisLabelVisible: true,
            title: lbl,
          });
        }
      });
    }

    if (hasOverlay("fib")) {
      if (fib382 && fib382 > 0) {
        candleSeries.createPriceLine({
          price: fib382,
          color: "#a855f7",
          lineWidth: 1,
          lineStyle: LineStyle.Dotted,
          axisLabelVisible: true,
          title: "Fib 38.2%",
        });
      }
      if (fib500 && fib500 > 0) {
        candleSeries.createPriceLine({
          price: fib500,
          color: "#9333ea",
          lineWidth: 1,
          lineStyle: LineStyle.Dashed,
          axisLabelVisible: true,
          title: "Fib 50.0%",
        });
      }
      if (fib618 && fib618 > 0) {
        candleSeries.createPriceLine({
          price: fib618,
          color: "#7e22ce",
          lineWidth: 1,
          lineStyle: LineStyle.Dotted,
          axisLabelVisible: true,
          title: "Fib 61.8%",
        });
      }
    }

    if (stopLoss && stopLoss > 0) {
      candleSeries.createPriceLine({
        price: stopLoss,
        color: downColor,
        lineWidth: 2,
        lineStyle: LineStyle.Dotted,
        axisLabelVisible: true,
        title: "AI SL",
      });
    }
    if (takeProfit && takeProfit > 0) {
      candleSeries.createPriceLine({
        price: takeProfit,
        color: upColor,
        lineWidth: 2,
        lineStyle: LineStyle.Dotted,
        axisLabelVisible: true,
        title: "AI TP",
      });
    }

    const hasVolume = validBars.some((b) => Number.isFinite(b.volume) && b.volume > 0);
    if (hasVolume) {
      const volumeSeries = chart.addHistogramSeries({
        priceFormat: { type: "volume" },
        priceScaleId: "",
      });
      volumeSeriesRef.current = volumeSeries;
      volumeSeries.priceScale().applyOptions({
        scaleMargins: { top: 0.85, bottom: 0 },
      });
      volumeSeries.setData(
        validBars.map((b) => ({
          time: b.time as UTCTimestamp,
          value: Number.isFinite(b.volume) ? b.volume : 0,
          color:
            b.close >= b.open
              ? "rgba(5, 150, 105, 0.22)"
              : "rgba(220, 38, 38, 0.22)",
        }))
      );
    } else {
      volumeSeriesRef.current = null;
    }

    const addLine = (
      pts: IndicatorPoint[] | undefined,
      color: string,
      title: string,
      lineStyle: LineStyle = LineStyle.Solid,
      lineWidth: 1 | 2 = 2
    ) => {
      if (!pts || pts.length === 0) return;
      const cleanPts = pts.filter((p) => Number.isFinite(p.time) && Number.isFinite(p.value));
      if (cleanPts.length === 0) return;
      const s = chart.addLineSeries({
        color,
        lineWidth,
        lineStyle,
        title,
        priceLineVisible: false,
      });
      s.setData(cleanPts.map((p) => ({ time: p.time as UTCTimestamp, value: p.value })));
    };

    if (hasOverlay("ema9")) addLine(overlays?.ema9, "#ec4899", "EMA 9", LineStyle.Solid, 1);
    if (hasOverlay("ema20")) addLine(overlays?.ema20, "#0284c7", "EMA 20", LineStyle.Solid, 2);
    if (hasOverlay("ema50")) addLine(overlays?.ema50, "#d97706", "EMA 50", LineStyle.Solid, 2);
    if (hasOverlay("ema100")) addLine(overlays?.ema100, "#8b5cf6", "EMA 100", LineStyle.Solid, 2);
    if (hasOverlay("ema200"))
      addLine(
        strongOnlySignals && overlays?.c4_ema ? overlays.c4_ema : overlays?.ema200,
        "#4f46e5",
        strongOnlySignals ? "Confluence EMA" : "EMA 200",
        LineStyle.Solid,
        2
      );
    if (hasOverlay("hma20")) addLine(overlays?.hma20, "#06b6d4", "HMA 20", LineStyle.Solid, 2);
    if (hasOverlay("wma20")) addLine(overlays?.wma20, "#14b8a6", "WMA 20", LineStyle.Solid, 2);
    if (hasOverlay("dema20")) addLine(overlays?.dema20, "#3b82f6", "DEMA 20", LineStyle.Solid, 2);
    if (hasOverlay("tema20")) addLine(overlays?.tema20, "#a855f7", "TEMA 20", LineStyle.Solid, 2);
    if (hasOverlay("sma20")) addLine(overlays?.sma20, "#0ea5e9", "SMA 20", LineStyle.Solid, 2);
    if (hasOverlay("sma50")) addLine(overlays?.sma50, "#f97316", "SMA 50", LineStyle.Solid, 2);
    if (hasOverlay("sma200")) addLine(overlays?.sma200, "#6366f1", "SMA 200", LineStyle.Solid, 2);
    if (hasOverlay("alligator")) {
      addLine(overlays?.alligator_jaw, "#2563eb", "Alligator Jaw(13)", LineStyle.Solid, 1);
      addLine(overlays?.alligator_teeth, "#dc2626", "Alligator Teeth(8)", LineStyle.Solid, 1);
      addLine(overlays?.alligator_lips, "#10b981", "Alligator Lips(5)", LineStyle.Solid, 1);
    }
    if (hasOverlay("envelope")) {
      addLine(overlays?.env_upper, "rgba(139, 92, 246, 0.75)", "Env +2.5%", LineStyle.Dashed, 1);
      addLine(overlays?.env_lower, "rgba(139, 92, 246, 0.75)", "Env -2.5%", LineStyle.Dashed, 1);
    }
    if (hasOverlay("linreg")) {
      addLine(overlays?.linreg_mid, "#0284c7", "LinReg Mid", LineStyle.Solid, 1);
      addLine(overlays?.linreg_upper, "rgba(2, 132, 199, 0.6)", "LinReg +2σ", LineStyle.Dashed, 1);
      addLine(overlays?.linreg_lower, "rgba(2, 132, 199, 0.6)", "LinReg -2σ", LineStyle.Dashed, 1);
    }
    if (hasOverlay("chandelier")) {
      addLine(overlays?.chandelier_long, "#dc2626", "Chandelier SL", LineStyle.Dotted, 2);
      addLine(overlays?.chandelier_short, "#16a34a", "Chandelier Short", LineStyle.Dotted, 1);
    }
    if (hasOverlay("vwap")) addLine(overlays?.vwap, "#0d9488", "VWAP", LineStyle.Dashed, 2);
    const activeStPts =
      strongOnlySignals && overlays?.c4_supertrend ? overlays.c4_supertrend : overlays?.supertrend;
    if (hasOverlay("supertrend") && activeStPts && activeStPts.length > 0) {
      const cleanSt = activeStPts.filter(
        (p) => Number.isFinite(p.time) && Number.isFinite(p.value)
      );
      if (cleanSt.length > 0) {
        const stSeries = chart.addLineSeries({
          color: upColor,
          lineWidth: 2,
          lineStyle: LineStyle.Solid,
          title: "Supertrend",
          priceLineVisible: false,
        });
        stSeries.setData(
          cleanSt.map((p) => {
            const bar = barMap.get(p.time);
            const isBuy = bar ? bar.close >= p.value : true;
            return {
              time: p.time as UTCTimestamp,
              value: p.value,
              color: isBuy ? upColor : downColor,
            };
          })
        );
      }
    }
    if (hasOverlay("psar")) addLine(overlays?.psar, "#f59e0b", "PSAR", LineStyle.Dotted, 2);
    if (hasOverlay("bb")) {
      addLine(overlays?.bb_upper, "rgba(124, 58, 237, 0.7)", "BB Upper", LineStyle.Dashed, 1);
      addLine(overlays?.bb_lower, "rgba(124, 58, 237, 0.7)", "BB Lower", LineStyle.Dashed, 1);
    }
    if (hasOverlay("keltner")) {
      addLine(overlays?.keltner_upper, "rgba(14, 165, 233, 0.8)", "KC Upper", LineStyle.Dashed, 1);
      addLine(overlays?.keltner_lower, "rgba(14, 165, 233, 0.8)", "KC Lower", LineStyle.Dashed, 1);
    }
    if (hasOverlay("ichimoku")) {
      addLine(overlays?.ichimoku_tenkan, "#2563eb", "Tenkan 9", LineStyle.Solid, 1);
      addLine(overlays?.ichimoku_kijun, "#b45309", "Kijun 26", LineStyle.Solid, 1);
      addLine(overlays?.ichimoku_senkou_a, "rgba(16, 185, 129, 0.75)", "Senkou A", LineStyle.Dashed, 1);
      addLine(overlays?.ichimoku_senkou_b, "rgba(239, 68, 68, 0.75)", "Senkou B", LineStyle.Dashed, 1);
    }
    if (hasOverlay("donchian")) {
      addLine(overlays?.donchian_high, "#14b8a6", "Donchian Hi", LineStyle.Dotted, 1);
      addLine(overlays?.donchian_low, "#f43f5e", "Donchian Lo", LineStyle.Dotted, 1);
    }
    if (hasOverlay("ut_bot")) {
      addLine(overlays?.ut_bot, "#06b6d4", "UT Bot (1.5x)", LineStyle.Solid, 2);
    }

    chart.subscribeCrosshairMove((param) => {
      if (!param.time || typeof param.time !== "number") {
        setHoveredBar(null);
        setHoveredSignal(null);
        return;
      }
      setHoveredBar(barMap.get(param.time) || null);
      setHoveredSignal(signalMap.get(param.time) || null);
    });

    chart.subscribeClick((param) => {
      if (!param.time || typeof param.time !== "number") return;
      const clickedBar = barMap.get(param.time);
      if (!clickedBar) return;
      const sig = signalMap.get(param.time) || null;
      setSelectedInfo(explainBarClick(clickedBar, sig));
    });

    // Show clean zoomed-in recent ~90 bars when dataset is large, while full history is draggable
    if (validBars.length > 95) {
      chart.timeScale().setVisibleLogicalRange({
        from: validBars.length - 90,
        to: validBars.length + 5,
      });
    } else {
      chart.timeScale().fitContent();
    }

    // Lower Dynamic Oscillator Sub-Chart (synced pan & zoom with main chart!)
    let oscChart: IChartApi | null = null;
    let syncing = false;
    if (activeOscillator !== "none" && oscRef.current && oscillators) {
      oscChart = createChart(oscRef.current, {
        layout: {
          background: { type: ColorType.Solid, color: chartBg },
          textColor: chartText,
          fontFamily: "ui-sans-serif, system-ui, -apple-system, sans-serif",
          attributionLogo: false,
        },
        grid: {
          vertLines: { color: chartGrid, style: LineStyle.Dotted },
          horzLines: { color: chartGrid, style: LineStyle.Dotted },
        },
        handleScroll: {
          mouseWheel: true,
          pressedMouseMove: true,
          horzTouchDrag: true,
        },
        handleScale: {
          axisPressedMouseMove: { time: true, price: true },
          mouseWheel: true,
          pinch: true,
        },
        kineticScroll: { mouse: true, touch: true },
        width: oscRef.current.clientWidth,
        height: isFullscreen ? 150 : oscRef.current.clientWidth < 640 ? 105 : 130,
        localization: {
          timeFormatter: formatChartTimeIST,
        },
        timeScale: {
          borderColor: chartBorder,
          timeVisible: true,
          rightOffset: 7,
          tickMarkFormatter: formatTickMarkIST,
        },
        rightPriceScale: { borderColor: chartBorder },
      });

      const addOscLine = (pts: IndicatorPoint[] | undefined, color: string, title: string) => {
        if (!pts || pts.length === 0 || !oscChart) return null;
        const cleanPts = pts.filter((p) => Number.isFinite(p.time) && Number.isFinite(p.value));
        if (cleanPts.length === 0) return null;
        const s = oscChart.addLineSeries({
          color,
          lineWidth: 2,
          title,
          priceLineVisible: false,
        });
        s.setData(cleanPts.map((p) => ({ time: p.time as UTCTimestamp, value: p.value })));
        return s;
      };

      if (activeOscillator === "rsi14") {
        const s = addOscLine(oscillators.rsi14, "#7c3aed", "RSI(14)");
        s?.createPriceLine({ price: 70, color: downColor, lineWidth: 1, lineStyle: LineStyle.Dashed, axisLabelVisible: true, title: "70" });
        s?.createPriceLine({ price: 30, color: upColor, lineWidth: 1, lineStyle: LineStyle.Dashed, axisLabelVisible: true, title: "30" });
      } else if (activeOscillator === "stoch_rsi") {
        const s = addOscLine(oscillators.stoch_rsi_k, "#0284c7", "StochRSI %K");
        addOscLine(oscillators.stoch_rsi_d, "#d97706", "%D");
        s?.createPriceLine({ price: 80, color: downColor, lineWidth: 1, lineStyle: LineStyle.Dashed, axisLabelVisible: true, title: "80" });
        s?.createPriceLine({ price: 20, color: upColor, lineWidth: 1, lineStyle: LineStyle.Dashed, axisLabelVisible: true, title: "20" });
      } else if (activeOscillator === "chop14") {
        const s = addOscLine(oscillators.chop14, "#7c3aed", "CHOP(14)");
        s?.createPriceLine({ price: 61.8, color: downColor, lineWidth: 1, lineStyle: LineStyle.Dashed, axisLabelVisible: true, title: "61.8 Choppy" });
        s?.createPriceLine({ price: 38.2, color: upColor, lineWidth: 1, lineStyle: LineStyle.Dashed, axisLabelVisible: true, title: "38.2 Trend" });
      } else if (activeOscillator === "zscore20") {
        const s = addOscLine(oscillators.zscore20, "#2563eb", "Z-Score(20)");
        s?.createPriceLine({ price: 2, color: downColor, lineWidth: 1, lineStyle: LineStyle.Dashed, axisLabelVisible: true, title: "+2σ" });
        s?.createPriceLine({ price: 0, color: "#64748b", lineWidth: 1, lineStyle: LineStyle.Dotted, axisLabelVisible: false, title: "0" });
        s?.createPriceLine({ price: -2, color: upColor, lineWidth: 1, lineStyle: LineStyle.Dashed, axisLabelVisible: true, title: "-2σ" });
      } else if (activeOscillator === "aroon") {
        const s = addOscLine(oscillators.aroon_up, upColor, "Aroon Up");
        addOscLine(oscillators.aroon_down, downColor, "Aroon Dn");
        s?.createPriceLine({ price: 70, color: "#64748b", lineWidth: 1, lineStyle: LineStyle.Dashed, axisLabelVisible: true, title: "70" });
      } else if (activeOscillator === "vortex") {
        const s = addOscLine(oscillators.vi_plus, upColor, "VI+");
        addOscLine(oscillators.vi_minus, downColor, "VI-");
        s?.createPriceLine({ price: 1, color: "#64748b", lineWidth: 1, lineStyle: LineStyle.Dotted, axisLabelVisible: false, title: "1.0" });
      } else if (activeOscillator === "ad_line") {
        addOscLine(oscillators.ad_line, "#0d9488", "A/D Line");
      } else if (activeOscillator === "macd") {
        const cleanHist = (oscillators.macd_hist || []).filter(
          (p) => Number.isFinite(p.time) && Number.isFinite(p.value)
        );
        if (cleanHist.length > 0) {
          const hist = oscChart.addHistogramSeries({ title: "Hist", priceLineVisible: false });
          hist.setData(
            cleanHist.map((p) => ({
              time: p.time as UTCTimestamp,
              value: p.value,
              color: p.value >= 0 ? "rgba(5,150,105,0.55)" : "rgba(220,38,38,0.55)",
            }))
          );
        }
        addOscLine(oscillators.macd_line, "#0284c7", "MACD");
        addOscLine(oscillators.macd_signal, "#d97706", "Signal");
      } else if (activeOscillator === "stoch") {
        const s = addOscLine(oscillators.stoch_k, "#0284c7", "%K");
        addOscLine(oscillators.stoch_d, "#d97706", "%D");
        s?.createPriceLine({ price: 80, color: downColor, lineWidth: 1, lineStyle: LineStyle.Dashed, axisLabelVisible: true, title: "80" });
        s?.createPriceLine({ price: 20, color: upColor, lineWidth: 1, lineStyle: LineStyle.Dashed, axisLabelVisible: true, title: "20" });
      } else if (activeOscillator === "adx") {
        const s = addOscLine(oscillators.adx14, "#7c3aed", "ADX");
        addOscLine(oscillators.plus_di, upColor, "+DI");
        addOscLine(oscillators.minus_di, downColor, "-DI");
        s?.createPriceLine({ price: 25, color: "#64748b", lineWidth: 1, lineStyle: LineStyle.Dashed, axisLabelVisible: true, title: "25" });
      } else if (activeOscillator === "cci20") {
        const s = addOscLine(oscillators.cci20, "#0284c7", "CCI(20)");
        s?.createPriceLine({ price: 100, color: upColor, lineWidth: 1, lineStyle: LineStyle.Dashed, axisLabelVisible: true, title: "+100" });
        s?.createPriceLine({ price: -100, color: downColor, lineWidth: 1, lineStyle: LineStyle.Dashed, axisLabelVisible: true, title: "-100" });
      } else if (activeOscillator === "mfi14") {
        const s = addOscLine(oscillators.mfi14, "#0d9488", "MFI(14)");
        s?.createPriceLine({ price: 80, color: downColor, lineWidth: 1, lineStyle: LineStyle.Dashed, axisLabelVisible: true, title: "80" });
        s?.createPriceLine({ price: 20, color: upColor, lineWidth: 1, lineStyle: LineStyle.Dashed, axisLabelVisible: true, title: "20" });
      } else if (activeOscillator === "willr14") {
        const s = addOscLine(oscillators.willr14, "#e11d48", "W%R(14)");
        s?.createPriceLine({ price: -20, color: downColor, lineWidth: 1, lineStyle: LineStyle.Dashed, axisLabelVisible: true, title: "-20" });
        s?.createPriceLine({ price: -80, color: upColor, lineWidth: 1, lineStyle: LineStyle.Dashed, axisLabelVisible: true, title: "-80" });
      } else if (activeOscillator === "roc12") {
        const s = addOscLine(oscillators.roc12, "#0284c7", "ROC(12)%");
        s?.createPriceLine({ price: 0, color: "#64748b", lineWidth: 1, lineStyle: LineStyle.Dashed, axisLabelVisible: true, title: "0%" });
      } else if (activeOscillator === "ao") {
        const cleanAo = (oscillators.ao || []).filter(
          (p) => Number.isFinite(p.time) && Number.isFinite(p.value)
        );
        if (cleanAo.length > 0) {
          const hist = oscChart.addHistogramSeries({ title: "AO", priceLineVisible: false });
          hist.setData(
            cleanAo.map((p, idx) => {
              const prev = idx > 0 ? cleanAo[idx - 1].value : p.value;
              const rising = p.value >= prev;
              return {
                time: p.time as UTCTimestamp,
                value: p.value,
                color: rising ? "rgba(5,150,105,0.7)" : "rgba(220,38,38,0.7)",
              };
            })
          );
        }
      } else if (activeOscillator === "cmf20") {
        const s = addOscLine(oscillators.cmf20, "#059669", "CMF(20)");
        s?.createPriceLine({ price: 0.05, color: upColor, lineWidth: 1, lineStyle: LineStyle.Dashed, axisLabelVisible: true, title: "+0.05" });
        s?.createPriceLine({ price: 0, color: "#64748b", lineWidth: 1, lineStyle: LineStyle.Dotted, axisLabelVisible: false, title: "0" });
        s?.createPriceLine({ price: -0.05, color: downColor, lineWidth: 1, lineStyle: LineStyle.Dashed, axisLabelVisible: true, title: "-0.05" });
      } else if (activeOscillator === "atr14") {
        addOscLine(oscillators.atr14, "#d97706", "ATR(14)");
      } else if (activeOscillator === "trix15") {
        const s = addOscLine(oscillators.trix15, "#7c3aed", "TRIX(15)");
        s?.createPriceLine({ price: 0, color: "#64748b", lineWidth: 1, lineStyle: LineStyle.Dashed, axisLabelVisible: true, title: "0" });
      } else if (activeOscillator === "uo") {
        const s = addOscLine(oscillators.uo, "#0d9488", "UO(7/14/28)");
        s?.createPriceLine({ price: 70, color: downColor, lineWidth: 1, lineStyle: LineStyle.Dashed, axisLabelVisible: true, title: "70" });
        s?.createPriceLine({ price: 30, color: upColor, lineWidth: 1, lineStyle: LineStyle.Dashed, axisLabelVisible: true, title: "30" });
      } else if (activeOscillator === "force13") {
        const s = addOscLine(oscillators.force13, "#2563eb", "Force(13)");
        s?.createPriceLine({ price: 0, color: "#64748b", lineWidth: 1, lineStyle: LineStyle.Dashed, axisLabelVisible: true, title: "0" });
      } else if (activeOscillator === "obv") {
        addOscLine(oscillators.obv, "#059669", "OBV");
      } else if (activeOscillator === "mom10") {
        const s = addOscLine(oscillators.mom10, "#0284c7", "Mom(10)");
        s?.createPriceLine({ price: 0, color: "#64748b", lineWidth: 1, lineStyle: LineStyle.Dashed, axisLabelVisible: true, title: "0" });
      } else if (activeOscillator === "rvi10") {
        const s = addOscLine(oscillators.rvi_line, upColor, "RVI(10)");
        addOscLine(oscillators.rvi_signal, downColor, "Signal");
        s?.createPriceLine({ price: 0, color: "#64748b", lineWidth: 1, lineStyle: LineStyle.Dotted, axisLabelVisible: true, title: "0" });
      } else if (activeOscillator === "chaikin_osc") {
        const s = addOscLine(oscillators.chaikin_osc, "#0d9488", "Chaikin Osc");
        s?.createPriceLine({ price: 0, color: "#64748b", lineWidth: 1, lineStyle: LineStyle.Dashed, axisLabelVisible: true, title: "0" });
      } else if (activeOscillator === "dpo20") {
        const s = addOscLine(oscillators.dpo20, "#7c3aed", "DPO(20)");
        s?.createPriceLine({ price: 0, color: "#64748b", lineWidth: 1, lineStyle: LineStyle.Dashed, axisLabelVisible: true, title: "0" });
      } else if (activeOscillator === "eom14") {
        const s = addOscLine(oscillators.eom14, "#0284c7", "EOM(14)");
        s?.createPriceLine({ price: 0, color: "#64748b", lineWidth: 1, lineStyle: LineStyle.Dashed, axisLabelVisible: true, title: "0" });
      } else if (activeOscillator === "mass25") {
        const s = addOscLine(oscillators.mass25, "#e11d48", "Mass(25)");
        s?.createPriceLine({ price: 27, color: downColor, lineWidth: 1, lineStyle: LineStyle.Dashed, axisLabelVisible: true, title: "27 Bulge" });
        s?.createPriceLine({ price: 26.5, color: upColor, lineWidth: 1, lineStyle: LineStyle.Dotted, axisLabelVisible: false, title: "26.5" });
      } else if (activeOscillator === "vol_osc") {
        const s = addOscLine(oscillators.vol_osc, "#059669", "Vol Osc %");
        s?.createPriceLine({ price: 10, color: upColor, lineWidth: 1, lineStyle: LineStyle.Dashed, axisLabelVisible: true, title: "+10%" });
        s?.createPriceLine({ price: 0, color: "#64748b", lineWidth: 1, lineStyle: LineStyle.Dotted, axisLabelVisible: true, title: "0%" });
      } else if (activeOscillator === "kst") {
        const s = addOscLine(oscillators.kst_line, upColor, "KST");
        addOscLine(oscillators.kst_signal, downColor, "Signal");
        s?.createPriceLine({ price: 0, color: "#64748b", lineWidth: 1, lineStyle: LineStyle.Dashed, axisLabelVisible: true, title: "0" });
      } else if (activeOscillator === "coppock") {
        const s = addOscLine(oscillators.coppock, "#2563eb", "Coppock");
        s?.createPriceLine({ price: 0, color: "#64748b", lineWidth: 1, lineStyle: LineStyle.Dashed, axisLabelVisible: true, title: "0" });
      } else if (activeOscillator === "elder_ray") {
        const s = addOscLine(oscillators.bull_power, upColor, "Bull Power");
        addOscLine(oscillators.bear_power, downColor, "Bear Power");
        s?.createPriceLine({ price: 0, color: "#64748b", lineWidth: 1, lineStyle: LineStyle.Dashed, axisLabelVisible: true, title: "0" });
      } else if (activeOscillator === "hv20") {
        addOscLine(oscillators.hv20, "#d97706", "HV(20)%");
      } else if (activeOscillator === "stddev20") {
        addOscLine(oscillators.stddev20, "#6366f1", "StdDev(20)");
      } else if (activeOscillator === "squeeze_mom") {
        const s = addOscLine(oscillators.squeeze_mom, "#06b6d4", "Squeeze Mom");
        s?.createPriceLine({ price: 0, color: "#64748b", lineWidth: 1, lineStyle: LineStyle.Dashed, axisLabelVisible: true, title: "0" });
      }

      oscChart.subscribeClick(() => {
        const g = OSCILLATOR_GUIDES[activeOscillator];
        if (!g) return;
        setSelectedInfo({
          badge: "Oscillator Guide",
          title: g.title,
          summary: g.summary,
          howToRead: g.howToRead,
          liveNote: getLiveIndicatorNote(activeOscillator, snapshot),
        });
      });

      // Bidirectional TimeScale Sync (drag/zoom either chart and both follow!)
      const initialRange = chart.timeScale().getVisibleLogicalRange();
      if (initialRange) oscChart.timeScale().setVisibleLogicalRange(initialRange);

      chart.timeScale().subscribeVisibleLogicalRangeChange((range) => {
        if (syncing || !range || !oscChart) return;
        syncing = true;
        oscChart.timeScale().setVisibleLogicalRange(range);
        syncing = false;
      });
      oscChart.timeScale().subscribeVisibleLogicalRangeChange((range) => {
        if (syncing || !range) return;
        syncing = true;
        chart.timeScale().setVisibleLogicalRange(range);
        syncing = false;
      });
    }

    const observer = new ResizeObserver(() => {
      if (containerRef.current) {
        const w = containerRef.current.clientWidth;
        const h = isFullscreen
          ? Math.max(440, window.innerHeight - (activeOscillator !== "none" ? 330 : 210))
          : w < 640
            ? 310
            : 430;
        chart.applyOptions({ width: w, height: h });
      }
      if (oscChart && oscRef.current) {
        const ow = oscRef.current.clientWidth;
        oscChart.applyOptions({ width: ow, height: isFullscreen ? 150 : ow < 640 ? 105 : 130 });
      }
    });
    observer.observe(el);

    return () => {
      observer.disconnect();
      mainChartRef.current = null;
      candleSeriesRef.current = null;
      volumeSeriesRef.current = null;
      chart.remove();
      if (oscChart) oscChart.remove();
    };
  }, [
    validBars,
    isLight,
    chartBg,
    chartText,
    chartGrid,
    chartBorder,
    upColor,
    downColor,
    overlays,
    oscillators,
    signals,
    supportLevel,
    resistanceLevel,
    fib382,
    fib500,
    fib618,
    stopLoss,
    takeProfit,
    activeOverlays,
    activeOscillator,
    strongOnlySignals,
    isFullscreen,
    chartType,
    snapshot,
  ]);

  useEffect(() => {
    if (!liveBar || !candleSeriesRef.current || validBars.length === 0) return;
    if (
      !Number.isFinite(liveBar.time) ||
      !Number.isFinite(liveBar.open) ||
      !Number.isFinite(liveBar.high) ||
      !Number.isFinite(liveBar.low) ||
      !Number.isFinite(liveBar.close)
    ) {
      return;
    }
    const lastExistingTime = validBars[validBars.length - 1].time;
    if (liveBar.time < lastExistingTime) return;
    try {
      if (chartType === "area" || chartType === "line" || chartType === "baseline") {
        (candleSeriesRef.current as ISeriesApi<"Area">).update({
          time: liveBar.time as UTCTimestamp,
          value: liveBar.close,
        });
      } else if (chartType !== "heikin_ashi") {
        (candleSeriesRef.current as ISeriesApi<"Candlestick">).update({
          time: liveBar.time as UTCTimestamp,
          open: liveBar.open,
          high: liveBar.high,
          low: liveBar.low,
          close: liveBar.close,
        });
      }
      if (volumeSeriesRef.current && Number.isFinite(liveBar.volume) && liveBar.volume > 0) {
        volumeSeriesRef.current.update({
          time: liveBar.time as UTCTimestamp,
          value: liveBar.volume,
          color:
            liveBar.close >= liveBar.open
              ? "rgba(5, 150, 105, 0.22)"
              : "rgba(220, 38, 38, 0.22)",
        });
      }
    } catch {
      // Ignore out-of-order tick edge case
    }
  }, [liveBar, validBars]);

  const handleZoom = (factor: number) => {
    const chart = mainChartRef.current;
    if (!chart) return;
    const range = chart.timeScale().getVisibleLogicalRange();
    if (!range) return;
    const span = range.to - range.from;
    const nextSpan = Math.max(12, Math.min(validBars.length + 20, span * factor));
    const rightAnchor = range.to;
    chart.timeScale().setVisibleLogicalRange({
      from: rightAnchor - nextSpan,
      to: rightAnchor,
    });
  };

  const handleFitAll = () => {
    mainChartRef.current?.timeScale().fitContent();
  };

  if (validBars.length === 0) {
    return (
      <div className="flex h-[430px] flex-col items-center justify-center rounded-lg border border-dashed border-[var(--border)] bg-[var(--surface-alt)] p-6 text-center">
        <p className="text-sm font-medium">Real Market Bars Unavailable</p>
        <p className="mt-1 max-w-md text-xs text-[var(--muted-foreground)]">
          {unavailableReason ||
            "Ensure the FastAPI engine (port 8000) is running and the selected symbol is traded on this exchange. Pretell never displays fabricated chart prices."}
        </p>
      </div>
    );
  }

  const barPct =
    displayBar && displayBar.open > 0
      ? ((displayBar.close - displayBar.open) / displayBar.open) * 100
      : 0;

  return (
    <div className="space-y-2.5">
      {/* Chart Type Switcher + Click-to-Learn Hint */}
      <div className="flex flex-wrap items-center justify-between gap-2 rounded-lg border border-[var(--border)] bg-[var(--card)] px-2.5 py-2">
        <div className="flex flex-wrap items-center gap-1">
          <span className="mr-1 text-[10px] font-semibold uppercase tracking-wider text-[var(--muted-foreground)]">
            Chart Type:
          </span>
          {CHART_TYPE_OPTIONS.map((ct) => (
            <button
              key={ct.id}
              type="button"
              onClick={() => {
                setChartType(ct.id);
                setSelectedInfo({
                  badge: "Chart Style",
                  title: `${ct.label} Chart`,
                  summary: ct.summary,
                  howToRead: ct.howToRead,
                });
              }}
              className={`rounded-md px-2 py-1 text-[11px] font-medium transition ${
                chartType === ct.id
                  ? "bg-emerald-600 text-white shadow-xs"
                  : "bg-[var(--muted)] text-[var(--muted-foreground)] hover:text-[var(--foreground)]"
              }`}
            >
              {ct.shortLabel}
            </button>
          ))}
        </div>
        <button
          type="button"
          onClick={() =>
            setSelectedInfo(
              selectedInfo
                ? null
                : {
                    badge: "Quick Guide",
                    title: "Kisi Bhi Element Par Click Karein",
                    summary:
                      "Aap kisi bhi Candle, Chart Type, Overlay Badge (EMA/Supertrend/VWAP), Price Stat, ya Oscillator par click karke uska matlab aasan bhasha mein padh sakte hain.",
                    howToRead:
                      "Example: Chart ki kisi bhi green/red candle par click karein taaki pata chale buyers jeete ya sellers.",
                  }
            )
          }
          className="inline-flex items-center gap-1 rounded-md border border-[var(--border)] bg-[var(--surface-alt)] px-2 py-1 text-[11px] font-medium text-emerald-700 hover:bg-emerald-500/10"
        >
          <HelpCircle className="h-3.5 w-3.5" />
          Click Any Element to Learn
        </button>
      </div>

      {/* Top Interactive OHLCV Readout + Zoom/Reset Toolbar */}
      <div className="flex flex-wrap items-center justify-between gap-2 rounded-lg border border-[var(--border)] bg-[var(--surface-alt)] px-3 py-1.5">
        {displayBar ? (
          <div className="flex flex-wrap items-center gap-x-3 gap-y-1 font-mono text-[11px] tabular-nums">
            <span className="text-[var(--muted-foreground)]">
              {new Date(displayBar.time * 1000).toLocaleString()}
            </span>
            <button
              type="button"
              onClick={() =>
                setSelectedInfo({
                  badge: "Price Readout",
                  title: `Open Price: ${displayBar.open.toLocaleString()}`,
                  summary: "Is time period ki shuruat mein pehla trade kis price par hua.",
                  howToRead: "Agar Close > Open ho toh candle Green (Bullish) banti hai.",
                })
              }
              className="hover:underline"
            >
              O <strong>{displayBar.open.toLocaleString()}</strong>
            </button>
            <button
              type="button"
              onClick={() =>
                setSelectedInfo({
                  badge: "Price Readout",
                  title: `High Price: ${displayBar.high.toLocaleString()}`,
                  summary: "Is candle mein price sabse upar kis level tak gaya.",
                  howToRead: "High ke paas lamba wick upar se selling pressure (resistance) dikhata hai.",
                })
              }
              className="hover:underline"
            >
              H{" "}
              <strong className="text-emerald-600 dark:text-emerald-400">
                {displayBar.high.toLocaleString()}
              </strong>
            </button>
            <button
              type="button"
              onClick={() =>
                setSelectedInfo({
                  badge: "Price Readout",
                  title: `Low Price: ${displayBar.low.toLocaleString()}`,
                  summary: "Is candle mein price sabse neeche kis level tak gira.",
                  howToRead: "Low se tezi se bounce aana neeche strong buyers (support) dikhata hai.",
                })
              }
              className="hover:underline"
            >
              L{" "}
              <strong className="text-red-600 dark:text-red-400">
                {displayBar.low.toLocaleString()}
              </strong>
            </button>
            <button
              type="button"
              onClick={() => setSelectedInfo(explainBarClick(displayBar, hoveredSignal))}
              className="hover:underline"
            >
              C{" "}
              <strong
                className={
                  displayBar.close >= displayBar.open
                    ? "text-emerald-600 dark:text-emerald-400"
                    : "text-red-600 dark:text-red-400"
                }
              >
                {displayBar.close.toLocaleString()} ({barPct >= 0 ? "+" : ""}
                {barPct.toFixed(2)}%)
              </strong>
            </button>
            {displayBar.volume > 0 && (
              <button
                type="button"
                onClick={() =>
                  setSelectedInfo({
                    badge: "Volume",
                    title: `Volume: ${Math.round(displayBar.volume).toLocaleString()}`,
                    summary: "Is candle ke dauran total kitne shares/units buy aur sell hue.",
                    howToRead: "Badi green candle + High volume = Asli institutional breakout!",
                  })
                }
                className="hover:underline"
              >
                Vol <strong>{Math.round(displayBar.volume).toLocaleString()}</strong>
              </button>
            )}
            {hoveredSignal && (
              <button
                type="button"
                onClick={() => setSelectedInfo(explainBarClick(displayBar, hoveredSignal))}
                className={`rounded px-1.5 py-0.5 font-sans text-[10px] font-bold ${
                  hoveredSignal.side === "BUY"
                    ? "bg-emerald-500/15 text-emerald-700 dark:text-emerald-300"
                    : "bg-red-500/15 text-red-700 dark:text-red-300"
                }`}
              >
                {hoveredSignal.side}: {hoveredSignal.label}
              </button>
            )}
          </div>
        ) : (
          <span />
        )}

        <div className="flex items-center gap-1">
          <button
            type="button"
            onClick={() => {
              handleZoom(0.7);
              setSelectedInfo({
                badge: "Chart Tool",
                title: "Zoom In",
                summary: "Candles ko bada aur clear dekhne ke liye zoom in kiya gaya.",
                howToRead: "Aap mouse wheel scroll karke bhi smoothly zoom in/out kar sakte hain.",
              });
            }}
            title="Zoom In"
            className="rounded border border-[var(--border)] bg-[var(--card)] p-1 text-[var(--muted-foreground)] hover:text-[var(--foreground)]"
          >
            <ZoomIn className="h-3.5 w-3.5" />
          </button>
          <button
            type="button"
            onClick={() => {
              handleZoom(1.35);
              setSelectedInfo({
                badge: "Chart Tool",
                title: "Zoom Out",
                summary: "Zyada purane days/weeks ek saath dekhne ke liye zoom out kiya gaya.",
                howToRead: "Big picture trend aur support/resistance dekhne ke liye zoom out karein.",
              });
            }}
            title="Zoom Out"
            className="rounded border border-[var(--border)] bg-[var(--card)] p-1 text-[var(--muted-foreground)] hover:text-[var(--foreground)]"
          >
            <ZoomOut className="h-3.5 w-3.5" />
          </button>
          <button
            type="button"
            onClick={() => {
              handleFitAll();
              setSelectedInfo({
                badge: "Chart Tool",
                title: "Fit Full History",
                summary: "Poori loaded market history ko ek screen par fit kar diya gaya.",
                howToRead: "Chart par drag karke aap kisi bhi hisse ko aage-peeche move kar sakte hain.",
              });
            }}
            title="Fit Full Chart"
            className="flex items-center gap-1 rounded border border-[var(--border)] bg-[var(--card)] px-2 py-1 text-[11px] font-medium text-[var(--muted-foreground)] hover:text-[var(--foreground)]"
          >
            <RotateCcw className="h-3 w-3" />
            Fit
          </button>
          {onToggleFullscreen && (
            <button
              type="button"
              onClick={onToggleFullscreen}
              title={isFullscreen ? "Exit Full Screen (Esc)" : "Open Full Screen Chart"}
              className="flex items-center gap-1 rounded border border-[var(--border)] bg-[var(--card)] px-2 py-1 text-[11px] font-medium text-[var(--foreground)] hover:bg-[var(--muted)]"
            >
              {isFullscreen ? <Minimize2 className="h-3.5 w-3.5" /> : <Maximize2 className="h-3.5 w-3.5" />}
              {isFullscreen ? "Exit Full" : "Full Screen"}
            </button>
          )}
        </div>
      </div>

      {/* Clickable Active Overlay Legend Chips (Click name to explain, X to hide) */}
      <div className="flex max-h-24 flex-wrap items-center gap-1.5 overflow-y-auto sm:max-h-none">
        {_OVERLAY_BADGES.filter((b) => activeOverlays.includes(b.id)).map((badge) => (
          <div
            key={badge.id}
            className="inline-flex items-center rounded-full border border-[var(--border)] bg-[var(--card)] text-[11px] font-medium"
          >
            <button
              type="button"
              onClick={() => {
                const g = OVERLAY_GUIDES[badge.id];
                setSelectedInfo({
                  badge: "Indicator Guide",
                  title: g?.title || badge.label,
                  summary: g?.summary || `${badge.label} chart overlay.`,
                  howToRead: g?.howToRead || "Price ke saath is line ki position dekhein.",
                  liveNote: getLiveIndicatorNote(badge.id, snapshot),
                  overlayId: badge.id,
                });
              }}
              title="Click to understand this indicator in simple words"
              className="inline-flex items-center gap-1.5 py-0.5 pl-2.5 pr-1.5 hover:text-emerald-700"
            >
              <span
                className="h-2 w-2 rounded-full"
                style={{ backgroundColor: badge.color }}
              />
              {badge.label}
            </button>
            <button
              type="button"
              onClick={() => onToggleOverlay?.(badge.id)}
              title={`Hide ${badge.label}`}
              className="rounded-r-full border-l border-[var(--border)] px-1.5 py-0.5 text-[var(--muted-foreground)] hover:bg-red-500/10 hover:text-red-600"
            >
              ×
            </button>
          </div>
        ))}
      </div>

      {/* Interactive Easy-Language Explainer Banner */}
      {selectedInfo && (
        <div className="rounded-xl border border-emerald-600/40 bg-emerald-500/5 p-3 text-xs shadow-xs">
          <div className="flex items-start justify-between gap-2">
            <div className="space-y-1">
              <div className="flex flex-wrap items-center gap-2">
                <span className="inline-flex items-center gap-1 rounded bg-emerald-600 px-1.5 py-0.5 text-[10px] font-bold uppercase text-white">
                  <Info className="h-3 w-3" />
                  {selectedInfo.badge}
                </span>
                <span className="font-bold text-[var(--foreground)]">{selectedInfo.title}</span>
              </div>
              <p className="text-[var(--foreground)]">{selectedInfo.summary}</p>
              <p className="text-[11px] text-[var(--muted-foreground)]">
                <strong>Kaise Samjhein:</strong> {selectedInfo.howToRead}
              </p>
              {selectedInfo.liveNote && (
                <p className="font-mono text-[11px] font-semibold text-emerald-700 dark:text-emerald-400">
                  {selectedInfo.liveNote}
                </p>
              )}
            </div>
            <div className="flex shrink-0 items-center gap-1">
              {selectedInfo.overlayId && onToggleOverlay && (
                <button
                  type="button"
                  onClick={() => {
                    onToggleOverlay(selectedInfo.overlayId as OverlayId);
                    setSelectedInfo(null);
                  }}
                  className="rounded border border-[var(--border)] bg-[var(--card)] px-2 py-1 text-[10px] font-medium hover:bg-red-500/10 hover:text-red-600"
                >
                  Hide Overlay
                </button>
              )}
              <button
                type="button"
                onClick={() => setSelectedInfo(null)}
                title="Close guide"
                className="rounded p-1 text-[var(--muted-foreground)] hover:bg-[var(--muted)]"
              >
                <X className="h-3.5 w-3.5" />
              </button>
            </div>
          </div>
        </div>
      )}

      {/* Main Draggable TradingView Chart */}
      <div
        ref={containerRef}
        onPointerDown={(e) => {
          pointerDownRef.current = { x: e.clientX, y: e.clientY };
        }}
        onClick={(e) => {
          if (!isFullscreen && onToggleFullscreen && pointerDownRef.current) {
            const dx = Math.abs(e.clientX - pointerDownRef.current.x);
            const dy = Math.abs(e.clientY - pointerDownRef.current.y);
            if (dx < 5 && dy < 5) {
              onToggleFullscreen();
            }
          }
          pointerDownRef.current = null;
        }}
        title={!isFullscreen && onToggleFullscreen ? "Click graph for Full Screen · Drag to pan" : undefined}
        className={`w-full overflow-hidden rounded-lg border border-[var(--border)] ${
          !isFullscreen && onToggleFullscreen ? "cursor-pointer" : "cursor-grab active:cursor-grabbing"
        }`}
      />

      {activeOscillator !== "none" && oscillators && (
        <div className="space-y-1 pt-0.5">
          <button
            type="button"
            onClick={() => {
              const g = OSCILLATOR_GUIDES[activeOscillator];
              if (!g) return;
              setSelectedInfo({
                badge: "Oscillator Guide",
                title: g.title,
                summary: g.summary,
                howToRead: g.howToRead,
                liveNote: getLiveIndicatorNote(activeOscillator, snapshot),
              });
            }}
            className="flex items-center gap-1.5 text-left text-[11px] font-semibold text-violet-700 hover:underline dark:text-violet-300"
          >
            <HelpCircle className="h-3.5 w-3.5 shrink-0" />
            <span>{_OSC_TITLES[activeOscillator]}</span>
          </button>
          <div
            ref={oscRef}
            className="w-full cursor-grab overflow-hidden rounded-lg border border-[var(--border)] active:cursor-grabbing"
          />
        </div>
      )}

      <p className="text-[11px] text-[var(--muted-foreground)]">
        Click any candle, overlay chip, chart style, or oscillator to read it in simple words · Drag horizontally to pan · Scroll to zoom.
      </p>
    </div>
  );
}
