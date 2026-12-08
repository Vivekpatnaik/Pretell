"use client";

import { useEffect, useRef } from "react";
import { ColorType, createChart, LineStyle, type UTCTimestamp } from "lightweight-charts";

export interface EquityPoint {
  time: number;
  equity: number;
  benchmark_equity?: number;
  drawdown_pct?: number;
}

export function EquityChart({
  points,
  theme = "light",
  showDrawdown = true,
  strategyLabel = "Strategy Equity",
}: {
  points: EquityPoint[];
  theme?: "light" | "dark";
  showDrawdown?: boolean;
  strategyLabel?: string;
}) {
  const ref = useRef<HTMLDivElement | null>(null);
  const ddRef = useRef<HTMLDivElement | null>(null);
  const isLight = theme === "light";

  useEffect(() => {
    const el = ref.current;
    if (!el || points.length === 0) return;

    const chart = createChart(el, {
      layout: {
        background: {
          type: ColorType.Solid,
          color: isLight ? "#ffffff" : "#0c0f17",
        },
        textColor: isLight ? "#334155" : "#9ca3af",
        attributionLogo: false,
      },
      grid: {
        vertLines: { color: isLight ? "#f1f5f9" : "#1c2230" },
        horzLines: { color: isLight ? "#f1f5f9" : "#1c2230" },
      },
      width: el.clientWidth,
      height: 230,
    });

    const hasBenchmark = points.some(
      (p) => typeof p.benchmark_equity === "number" && Number.isFinite(p.benchmark_equity)
    );
    if (hasBenchmark) {
      const benchLine = chart.addLineSeries({
        color: isLight ? "#64748b" : "#94a3b8",
        lineWidth: 2,
        lineStyle: LineStyle.Dashed,
        priceLineVisible: false,
      });
      benchLine.setData(
        points
          .filter((p) => typeof p.benchmark_equity === "number")
          .map((p) => ({
            time: p.time as UTCTimestamp,
            value: p.benchmark_equity as number,
          }))
      );
    }

    const area = chart.addAreaSeries({
      lineColor: isLight ? "#059669" : "#10b981",
      topColor: isLight ? "rgba(5, 150, 105, 0.28)" : "rgba(16, 185, 129, 0.35)",
      bottomColor: isLight ? "rgba(5, 150, 105, 0.02)" : "rgba(16, 185, 129, 0.02)",
      lineWidth: 2,
    });
    area.setData(
      points.map((p) => ({ time: p.time as UTCTimestamp, value: p.equity }))
    );
    chart.timeScale().fitContent();

    const obs = new ResizeObserver(() => {
      if (ref.current) chart.applyOptions({ width: ref.current.clientWidth });
    });
    obs.observe(el);
    return () => {
      obs.disconnect();
      chart.remove();
    };
  }, [points, isLight]);

  const hasDrawdown =
    showDrawdown &&
    points.some((p) => typeof p.drawdown_pct === "number" && Number.isFinite(p.drawdown_pct));

  useEffect(() => {
    const el = ddRef.current;
    if (!el || !hasDrawdown || points.length === 0) return;

    const ddChart = createChart(el, {
      layout: {
        background: {
          type: ColorType.Solid,
          color: isLight ? "#ffffff" : "#0c0f17",
        },
        textColor: isLight ? "#64748b" : "#9ca3af",
        attributionLogo: false,
      },
      grid: {
        vertLines: { color: isLight ? "#f1f5f9" : "#1c2230" },
        horzLines: { color: isLight ? "#f1f5f9" : "#1c2230" },
      },
      width: el.clientWidth,
      height: 110,
    });

    const ddArea = ddChart.addAreaSeries({
      lineColor: isLight ? "#dc2626" : "#f87171",
      topColor: isLight ? "rgba(220, 38, 38, 0.05)" : "rgba(248, 113, 113, 0.05)",
      bottomColor: isLight ? "rgba(220, 38, 38, 0.28)" : "rgba(248, 113, 113, 0.30)",
      lineWidth: 1,
    });
    ddArea.setData(
      points
        .filter((p) => typeof p.drawdown_pct === "number")
        .map((p) => ({
          time: p.time as UTCTimestamp,
          value: p.drawdown_pct as number,
        }))
    );
    ddChart.timeScale().fitContent();

    const obs = new ResizeObserver(() => {
      if (ddRef.current) ddChart.applyOptions({ width: ddRef.current.clientWidth });
    });
    obs.observe(el);
    return () => {
      obs.disconnect();
      ddChart.remove();
    };
  }, [points, isLight, hasDrawdown]);

  if (points.length === 0) return null;

  return (
    <div className="space-y-2">
      <div className="flex flex-wrap items-center justify-between gap-2 text-[11px] text-[var(--muted-foreground)]">
        <div className="flex flex-wrap items-center gap-3">
          <span className="flex items-center gap-1.5 font-medium text-[var(--foreground)]">
            <span className="inline-block h-2 w-4 rounded-sm bg-emerald-600" />
            {strategyLabel}
          </span>
          <span className="flex items-center gap-1.5">
            <span className="inline-block h-0.5 w-4 border-t-2 border-dashed border-slate-500" />
            Buy &amp; Hold Benchmark
          </span>
        </div>
        {hasDrawdown && (
          <span className="text-[10px]">Lower pane shows Underwater Drawdown % from Peak</span>
        )}
      </div>
      <div
        ref={ref}
        className="w-full overflow-hidden rounded-lg border border-[var(--border)]"
      />
      {hasDrawdown && (
        <div
          ref={ddRef}
          className="w-full overflow-hidden rounded-lg border border-[var(--border)]"
        />
      )}
    </div>
  );
}
