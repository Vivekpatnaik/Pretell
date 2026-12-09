"use client";

import { useEffect, useState } from "react";
import { Activity, Calculator, GitCompareArrows, RefreshCw } from "lucide-react";

import { Badge } from "@/components/ui/badge";
import { Button } from "@/components/ui/button";
import {
  BlackScholesResponse,
  engineApi,
  PairAnalysisResponse,
  PairsScanResponse,
} from "@/lib/api/engine";

interface QuantLabPanelProps {
  selectedSymbol: string;
  selectedCountry: string;
  liveSpot?: number | null;
  liveHv20?: number | null;
  onSelectSymbol?: (symbol: string) => void;
}

export function QuantLabPanel({
  selectedSymbol,
  selectedCountry,
  liveSpot,
  liveHv20,
  onSelectSymbol,
}: QuantLabPanelProps) {
  const [subTab, setSubTab] = useState<"pairs" | "options">("pairs");

  // --- Pairs Trading / Statistical Arbitrage state ---
  const [pairCountry, setPairCountry] = useState<string>(selectedCountry || "IN");
  const [symA, setSymA] = useState<string>("NSE:HDFCBANK");
  const [symB, setSymB] = useState<string>("NSE:ICICIBANK");
  const [lookback, setLookback] = useState<number>(120);
  const [zEntry, setZEntry] = useState<number>(2.0);
  const [pairCapital, setPairCapital] = useState<number>(100000);
  const [pairsScan, setPairsScan] = useState<PairsScanResponse | null>(null);
  const [activePair, setActivePair] = useState<PairAnalysisResponse | null>(null);
  const [loadingPairs, setLoadingPairs] = useState(false);
  const [pairsError, setPairsError] = useState<string | null>(null);

  // --- Black-Scholes Options Pricer state ---
  const [optType, setOptType] = useState<"CE" | "PE">("CE");
  const [optSpot, setOptSpot] = useState<string>(() => (liveSpot ? String(roundNear(liveSpot)) : "24500"));
  const [optStrike, setOptStrike] = useState<string>(() =>
    liveSpot ? String(Math.round(liveSpot / 50) * 50) : "24500"
  );
  const [optDte, setOptDte] = useState<string>("14");
  const [optVol, setOptVol] = useState<string>(() => (liveHv20 && liveHv20 > 1 ? liveHv20.toFixed(1) : "16.5"));
  const [optRate, setOptRate] = useState<string>("6.75");
  const [optMarketLtp, setOptMarketLtp] = useState<string>("");
  const [optLotSize, setOptLotSize] = useState<string>("75");
  const [bsResult, setBsResult] = useState<BlackScholesResponse | null>(null);
  const [loadingBs, setLoadingBs] = useState(false);
  const [bsError, setBsError] = useState<string | null>(null);

  function roundNear(n: number) {
    return Math.round(n * 100) / 100;
  }

  async function handleScanPairs(countryCode = pairCountry) {
    setLoadingPairs(true);
    setPairsError(null);
    try {
      const res = await engineApi.scanPairs(countryCode, "1d", lookback, zEntry);
      setPairsScan(res);
      const firstAvail = res.pairs.find((p) => p.available);
      if (firstAvail) {
        setActivePair(firstAvail);
        setSymA(firstAvail.symbol_a);
        setSymB(firstAvail.symbol_b);
      }
    } catch (e) {
      setPairsError(e instanceof Error ? e.message : "Failed to scan pairs");
    } finally {
      setLoadingPairs(false);
    }
  }

  async function handleAnalyzeCustomPair() {
    setLoadingPairs(true);
    setPairsError(null);
    try {
      const res = await engineApi.analyzePair(symA.trim(), symB.trim(), "1d", lookback, zEntry, pairCapital);
      setActivePair(res);
    } catch (e) {
      setPairsError(e instanceof Error ? e.message : "Failed to analyze pair");
    } finally {
      setLoadingPairs(false);
    }
  }

  async function handlePriceOption(autoFillFromChart = false) {
    setLoadingBs(true);
    setBsError(null);
    try {
      const s = autoFillFromChart && liveSpot ? liveSpot : Number(optSpot);
      const k =
        autoFillFromChart && liveSpot
          ? Math.round(liveSpot / (liveSpot > 5000 ? 100 : 10)) * (liveSpot > 5000 ? 100 : 10)
          : Number(optStrike);
      const v = autoFillFromChart && liveHv20 && liveHv20 > 1 ? Number(liveHv20.toFixed(1)) : Number(optVol);

      if (autoFillFromChart && liveSpot) {
        setOptSpot(String(roundNear(s)));
        setOptStrike(String(k));
        if (liveHv20 && liveHv20 > 1) setOptVol(liveHv20.toFixed(1));
      }

      const res = await engineApi.priceBlackScholes({
        canonical_symbol: selectedSymbol,
        spot: Number.isFinite(s) && s > 0 ? s : undefined,
        strike: Number.isFinite(k) && k > 0 ? k : 24500,
        days_to_expiry: Math.max(0.5, Number(optDte) || 14),
        volatility_pct: Number.isFinite(v) && v > 0 ? v : undefined,
        risk_free_rate_pct: Number(optRate) || 6.75,
        option_type: optType,
        market_price: Number(optMarketLtp) > 0 ? Number(optMarketLtp) : undefined,
        lot_size: Math.max(1, Number(optLotSize) || 75),
      });
      setBsResult(res);
    } catch (e) {
      setBsError(e instanceof Error ? e.message : "Black-Scholes pricing failed");
    } finally {
      setLoadingBs(false);
    }
  }

  useEffect(() => {
    if (subTab === "pairs" && !pairsScan && !loadingPairs) {
      void handleScanPairs(pairCountry);
    }
    if (subTab === "options" && !bsResult && !loadingBs) {
      void handlePriceOption(true);
    }
    // eslint-disable-next-line react-hooks/exhaustive-deps
  }, [subTab]);

  return (
    <div className="space-y-4">
      <div className="flex flex-wrap items-center justify-between gap-2 rounded-lg border border-[var(--border)] bg-[var(--surface-alt)] p-3">
        <div>
          <div className="text-xs font-bold text-[var(--foreground)]">
            Institutional Quant Lab — Market Inefficiency Desk
          </div>
          <div className="text-[11px] text-[var(--muted-foreground)]">
            Statistical Arbitrage (Pairs Z-Score) aur Black-Scholes Options Fair-Value / Greeks Engine
          </div>
        </div>
        <div className="flex gap-1.5">
          <Button
            size="sm"
            variant={subTab === "pairs" ? "default" : "secondary"}
            onClick={() => setSubTab("pairs")}
          >
            <GitCompareArrows className="h-3.5 w-3.5" />
            Pairs Stat-Arb
          </Button>
          <Button
            size="sm"
            variant={subTab === "options" ? "default" : "secondary"}
            onClick={() => setSubTab("options")}
          >
            <Calculator className="h-3.5 w-3.5" />
            Options Black-Scholes
          </Button>
        </div>
      </div>

      {/* ================= PAIRS TRADING SUB-TAB ================= */}
      {subTab === "pairs" && (
        <div className="space-y-4">
          <div className="flex flex-wrap items-end gap-2 rounded-lg border border-[var(--border)] bg-[var(--card)] p-3 text-xs">
            <div className="space-y-1">
              <label className="text-[10px] font-semibold text-[var(--muted-foreground)]">Market Scan</label>
              <select
                value={pairCountry}
                onChange={(e) => {
                  setPairCountry(e.target.value);
                  void handleScanPairs(e.target.value);
                }}
                className="rounded-md border border-[var(--border)] bg-[var(--surface-alt)] px-2.5 py-1.5 text-xs"
              >
                <option value="IN">India NSE Pairs</option>
                <option value="US">US Tech Pairs</option>
                <option value="CRYPTO">Crypto Majors</option>
                <option value="ALL">All Global Pairs</option>
              </select>
            </div>
            <div className="space-y-1">
              <label className="text-[10px] font-semibold text-[var(--muted-foreground)]">Leg A</label>
              <input
                value={symA}
                onChange={(e) => setSymA(e.target.value)}
                className="w-32 rounded-md border border-[var(--border)] bg-[var(--surface-alt)] px-2.5 py-1.5 font-mono text-xs"
              />
            </div>
            <div className="space-y-1">
              <label className="text-[10px] font-semibold text-[var(--muted-foreground)]">Leg B</label>
              <input
                value={symB}
                onChange={(e) => setSymB(e.target.value)}
                className="w-32 rounded-md border border-[var(--border)] bg-[var(--surface-alt)] px-2.5 py-1.5 font-mono text-xs"
              />
            </div>
            <div className="space-y-1">
              <label className="text-[10px] font-semibold text-[var(--muted-foreground)]">Lookback</label>
              <input
                type="number"
                value={lookback}
                min={30}
                max={300}
                onChange={(e) => setLookback(Math.max(30, Number(e.target.value) || 120))}
                className="w-20 rounded-md border border-[var(--border)] bg-[var(--surface-alt)] px-2 py-1.5 font-mono text-xs"
              />
            </div>
            <div className="space-y-1">
              <label className="text-[10px] font-semibold text-[var(--muted-foreground)]">Z-Entry (±σ)</label>
              <input
                type="number"
                step="0.1"
                value={zEntry}
                min={1.0}
                max={4.0}
                onChange={(e) => setZEntry(Math.max(1.0, Number(e.target.value) || 2.0))}
                className="w-20 rounded-md border border-[var(--border)] bg-[var(--surface-alt)] px-2 py-1.5 font-mono text-xs"
              />
            </div>
            <div className="space-y-1">
              <label className="text-[10px] font-semibold text-[var(--muted-foreground)]">Pair Capital</label>
              <input
                type="number"
                value={pairCapital}
                min={5000}
                step={5000}
                onChange={(e) => setPairCapital(Math.max(1000, Number(e.target.value) || 100000))}
                className="w-24 rounded-md border border-[var(--border)] bg-[var(--surface-alt)] px-2 py-1.5 font-mono text-xs"
              />
            </div>
            <Button size="sm" onClick={() => void handleAnalyzeCustomPair()} disabled={loadingPairs}>
              {loadingPairs ? "Computing..." : "Analyze Pair"}
            </Button>
            <Button size="sm" variant="outline" onClick={() => void handleScanPairs()} disabled={loadingPairs}>
              <RefreshCw className={`h-3.5 w-3.5 ${loadingPairs ? "animate-spin" : ""}`} />
              Scan All
            </Button>
          </div>

          {pairsError && (
            <div className="rounded-md border border-red-500/40 bg-red-500/10 p-2.5 text-xs text-red-700 dark:text-red-300">
              {pairsError}
            </div>
          )}

          {/* Curated Pairs Strip */}
          {pairsScan && pairsScan.pairs.length > 0 && (
            <div className="grid grid-cols-1 gap-2 sm:grid-cols-2 lg:grid-cols-3">
              {pairsScan.pairs.map((p) => {
                const selected =
                  activePair?.symbol_a === p.symbol_a && activePair?.symbol_b === p.symbol_b;
                const z = p.current_zscore ?? 0;
                return (
                  <button
                    key={`${p.symbol_a}-${p.symbol_b}`}
                    type="button"
                    onClick={() => {
                      setActivePair(p);
                      setSymA(p.symbol_a);
                      setSymB(p.symbol_b);
                    }}
                    className={`rounded-lg border p-2.5 text-left text-xs transition ${
                      selected
                        ? "border-emerald-600 bg-emerald-500/10"
                        : "border-[var(--border)] bg-[var(--card)] hover:border-emerald-500/50"
                    }`}
                  >
                    <div className="flex items-center justify-between gap-1">
                      <span className="font-mono font-bold text-[var(--foreground)]">
                        {p.symbol_a.split(":")[1]} / {p.symbol_b.split(":")[1]}
                      </span>
                      <Badge
                        variant={
                          p.direction === "LONG_SPREAD"
                            ? "default"
                            : p.direction === "SHORT_SPREAD"
                              ? "danger"
                              : "neutral"
                        }
                      >
                        Z: {z >= 0 ? "+" : ""}
                        {z.toFixed(2)}σ
                      </Badge>
                    </div>
                    <div className="mt-1 flex items-center justify-between text-[10px] text-[var(--muted-foreground)]">
                      <span>{p.sector}</span>
                      <span>
                        Corr {p.correlation_full?.toFixed(2) ?? "—"} · β {p.hedge_ratio_beta?.toFixed(2) ?? "—"}
                      </span>
                    </div>
                    <div className="mt-1 truncate text-[11px] font-semibold text-emerald-700 dark:text-emerald-400">
                      {p.available ? p.signal : p.reason || "Data unavailable"}
                    </div>
                  </button>
                );
              })}
            </div>
          )}

          {/* Deep-Dive Active Pair Card + Spread Z-Score SVG Chart */}
          {activePair && activePair.available && (
            <div className="space-y-3 rounded-lg border border-[var(--border)] bg-[var(--card)] p-4 text-xs">
              <div className="flex flex-wrap items-center justify-between gap-2">
                <div>
                  <div className="flex items-center gap-2">
                    <span className="font-mono text-sm font-bold">
                      {activePair.symbol_a} vs {activePair.symbol_b}
                    </span>
                    <Badge
                      variant={
                        activePair.direction === "LONG_SPREAD"
                          ? "default"
                          : activePair.direction === "SHORT_SPREAD"
                            ? "danger"
                            : "warning"
                      }
                    >
                      {activePair.signal}
                    </Badge>
                    <Badge variant="neutral">Cointegration: {activePair.cointegration_quality}</Badge>
                  </div>
                  <p className="mt-1 text-[11px] text-[var(--muted-foreground)]">
                    {activePair.rationale}
                  </p>
                </div>
                {onSelectSymbol && (
                  <div className="flex gap-1.5">
                    <Button size="sm" variant="outline" onClick={() => onSelectSymbol(activePair.symbol_a)}>
                      Chart {activePair.symbol_a.split(":")[1]}
                    </Button>
                    <Button size="sm" variant="outline" onClick={() => onSelectSymbol(activePair.symbol_b)}>
                      Chart {activePair.symbol_b.split(":")[1]}
                    </Button>
                  </div>
                )}
              </div>

              <div className="grid grid-cols-2 gap-2 sm:grid-cols-5">
                <div className="rounded border border-[var(--border)] bg-[var(--surface-alt)] p-2">
                  <div className="text-[10px] text-[var(--muted-foreground)]">Spread Z-Score</div>
                  <div className="font-mono text-sm font-bold">
                    {(activePair.current_zscore ?? 0) >= 0 ? "+" : ""}
                    {activePair.current_zscore?.toFixed(2)}σ
                  </div>
                </div>
                <div className="rounded border border-[var(--border)] bg-[var(--surface-alt)] p-2">
                  <div className="text-[10px] text-[var(--muted-foreground)]">Hedge Ratio (β)</div>
                  <div className="font-mono text-sm font-bold">{activePair.hedge_ratio_beta?.toFixed(3)}x</div>
                </div>
                <div className="rounded border border-[var(--border)] bg-[var(--surface-alt)] p-2">
                  <div className="text-[10px] text-[var(--muted-foreground)]">Correlation (Full / 30D)</div>
                  <div className="font-mono text-sm font-bold">
                    {activePair.correlation_full?.toFixed(2)} / {activePair.correlation_30?.toFixed(2)}
                  </div>
                </div>
                <div className="rounded border border-[var(--border)] bg-[var(--surface-alt)] p-2">
                  <div className="text-[10px] text-[var(--muted-foreground)]">Mean-Rev Half-Life</div>
                  <div className="font-mono text-sm font-bold">
                    {activePair.half_life_bars ? `${activePair.half_life_bars} bars` : "Non-stationary"}
                  </div>
                </div>
                <div className="rounded border border-[var(--border)] bg-[var(--surface-alt)] p-2">
                  <div className="text-[10px] text-[var(--muted-foreground)]">Pair Backtest</div>
                  <div className="font-mono text-sm font-bold text-emerald-700 dark:text-emerald-400">
                    {activePair.spread_backtest
                      ? `${activePair.spread_backtest.total_return_pct >= 0 ? "+" : ""}${activePair.spread_backtest.total_return_pct}% (${activePair.spread_backtest.win_rate_pct}% WR)`
                      : "—"}
                  </div>
                </div>
              </div>

              {activePair.leg_sizing && (
                <div className="rounded-md border border-emerald-600/30 bg-emerald-500/5 p-2.5 text-[11px]">
                  <strong>Beta-Neutral Leg Allocation:</strong>{" "}
                  Leg A ({activePair.symbol_a.split(":")[1]}):{" "}
                  <span className="font-mono font-bold">{activePair.leg_sizing.leg_a_qty} units</span> (₹
                  {activePair.leg_sizing.leg_a_notional.toLocaleString()}) · Leg B ({activePair.symbol_b.split(":")[1]}
                  ): <span className="font-mono font-bold">{activePair.leg_sizing.leg_b_qty} units</span> (₹
                  {activePair.leg_sizing.leg_b_notional.toLocaleString()})
                </div>
              )}

              {/* Spread Z-Score Sparkline Chart */}
              {activePair.series && activePair.series.length > 5 && (
                <ZScoreChart series={activePair.series} threshold={activePair.z_entry_threshold || 2.0} />
              )}
            </div>
          )}
        </div>
      )}

      {/* ================= OPTIONS BLACK-SCHOLES SUB-TAB ================= */}
      {subTab === "options" && (
        <div className="space-y-4">
          <div className="grid grid-cols-2 gap-2 rounded-lg border border-[var(--border)] bg-[var(--card)] p-3 text-xs sm:grid-cols-4 lg:grid-cols-8">
            <div className="space-y-1">
              <label className="text-[10px] font-semibold text-[var(--muted-foreground)]">Type</label>
              <select
                value={optType}
                onChange={(e) => setOptType(e.target.value as "CE" | "PE")}
                className="w-full rounded-md border border-[var(--border)] bg-[var(--surface-alt)] px-2 py-1.5 text-xs font-semibold"
              >
                <option value="CE">CALL (CE)</option>
                <option value="PE">PUT (PE)</option>
              </select>
            </div>
            <div className="space-y-1">
              <label className="text-[10px] font-semibold text-[var(--muted-foreground)]">Spot Price</label>
              <input
                type="number"
                step="any"
                value={optSpot}
                onChange={(e) => setOptSpot(e.target.value)}
                className="w-full rounded-md border border-[var(--border)] bg-[var(--surface-alt)] px-2 py-1.5 font-mono text-xs"
              />
            </div>
            <div className="space-y-1">
              <label className="text-[10px] font-semibold text-[var(--muted-foreground)]">Strike</label>
              <input
                type="number"
                step="any"
                value={optStrike}
                onChange={(e) => setOptStrike(e.target.value)}
                className="w-full rounded-md border border-[var(--border)] bg-[var(--surface-alt)] px-2 py-1.5 font-mono text-xs"
              />
            </div>
            <div className="space-y-1">
              <label className="text-[10px] font-semibold text-[var(--muted-foreground)]">Expiry (Days)</label>
              <input
                type="number"
                step="0.5"
                value={optDte}
                onChange={(e) => setOptDte(e.target.value)}
                className="w-full rounded-md border border-[var(--border)] bg-[var(--surface-alt)] px-2 py-1.5 font-mono text-xs"
              />
            </div>
            <div className="space-y-1">
              <label className="text-[10px] font-semibold text-[var(--muted-foreground)]">Hist Vol (%)</label>
              <input
                type="number"
                step="0.5"
                value={optVol}
                onChange={(e) => setOptVol(e.target.value)}
                className="w-full rounded-md border border-[var(--border)] bg-[var(--surface-alt)] px-2 py-1.5 font-mono text-xs"
              />
            </div>
            <div className="space-y-1">
              <label className="text-[10px] font-semibold text-[var(--muted-foreground)]">Option LTP (Opt.)</label>
              <input
                type="number"
                step="any"
                placeholder="Market Prem"
                value={optMarketLtp}
                onChange={(e) => setOptMarketLtp(e.target.value)}
                className="w-full rounded-md border border-[var(--border)] bg-[var(--surface-alt)] px-2 py-1.5 font-mono text-xs"
              />
            </div>
            <div className="space-y-1">
              <label className="text-[10px] font-semibold text-[var(--muted-foreground)]">Lot Size</label>
              <input
                type="number"
                value={optLotSize}
                onChange={(e) => setOptLotSize(e.target.value)}
                className="w-full rounded-md border border-[var(--border)] bg-[var(--surface-alt)] px-2 py-1.5 font-mono text-xs"
              />
            </div>
            <div className="space-y-1">
              <label className="text-[10px] font-semibold text-[var(--muted-foreground)]">Rate (%)</label>
              <input
                type="number"
                step="0.25"
                value={optRate}
                onChange={(e) => setOptRate(e.target.value)}
                className="w-full rounded-md border border-[var(--border)] bg-[var(--surface-alt)] px-2 py-1.5 font-mono text-xs"
              />
            </div>
          </div>

          <div className="flex flex-wrap items-center gap-2">
            <Button size="sm" onClick={() => void handlePriceOption(false)} disabled={loadingBs}>
              {loadingBs ? "Pricing..." : "Calculate Fair Value & Greeks"}
            </Button>
            <Button size="sm" variant="outline" onClick={() => void handlePriceOption(true)} disabled={loadingBs}>
              <Activity className="h-3.5 w-3.5" />
              Auto-Fill Spot &amp; HV from {selectedSymbol}
            </Button>
          </div>

          {bsError && (
            <div className="rounded-md border border-red-500/40 bg-red-500/10 p-2.5 text-xs text-red-700 dark:text-red-300">
              {bsError}
            </div>
          )}

          {bsResult && (
            <div className="space-y-3 rounded-lg border border-[var(--border)] bg-[var(--card)] p-4 text-xs">
              <div className="flex flex-wrap items-center justify-between gap-2">
                <div className="flex flex-wrap items-center gap-2">
                  <span className="font-mono text-sm font-bold">
                    {bsResult.option_label} @ {bsResult.strike} ({bsResult.moneyness})
                  </span>
                  <Badge
                    variant={
                      bsResult.edge_verdict.startsWith("OVERPRICED")
                        ? "danger"
                        : bsResult.edge_verdict.startsWith("UNDERPRICED")
                          ? "default"
                          : "neutral"
                    }
                  >
                    {bsResult.edge_verdict}
                  </Badge>
                  {bsResult.implied_volatility_pct !== null && (
                    <Badge variant="warning">Market IV: {bsResult.implied_volatility_pct}%</Badge>
                  )}
                </div>
                <span className="font-mono text-[11px] text-[var(--muted-foreground)]">
                  ATM Straddle FV: {bsResult.straddle_fair_value} · 1σ Move: ±{bsResult.expected_move_1sd.points} (
                  {bsResult.expected_move_1sd.lower_bound}–{bsResult.expected_move_1sd.upper_bound})
                </span>
              </div>

              <p className="text-[11px] text-[var(--muted-foreground)]">{bsResult.edge_detail}</p>

              <div className="grid grid-cols-2 gap-2 sm:grid-cols-6">
                <div className="rounded border border-emerald-600/30 bg-emerald-500/5 p-2">
                  <div className="text-[10px] text-[var(--muted-foreground)]">BS Fair Value</div>
                  <div className="font-mono text-sm font-bold text-emerald-700 dark:text-emerald-400">
                    {bsResult.fair_value}
                  </div>
                  <div className="text-[10px] text-[var(--muted-foreground)]">
                    Intr {bsResult.intrinsic_value} · Time {bsResult.time_value}
                  </div>
                </div>
                <div className="rounded border border-[var(--border)] bg-[var(--surface-alt)] p-2">
                  <div className="text-[10px] text-[var(--muted-foreground)]">Delta (Δ)</div>
                  <div className="font-mono text-sm font-bold">{bsResult.greeks.delta.toFixed(3)}</div>
                </div>
                <div className="rounded border border-[var(--border)] bg-[var(--surface-alt)] p-2">
                  <div className="text-[10px] text-[var(--muted-foreground)]">Gamma (Γ)</div>
                  <div className="font-mono text-sm font-bold">{bsResult.greeks.gamma.toFixed(5)}</div>
                </div>
                <div className="rounded border border-[var(--border)] bg-[var(--surface-alt)] p-2">
                  <div className="text-[10px] text-[var(--muted-foreground)]">Theta (Θ / day)</div>
                  <div className="font-mono text-sm font-bold text-red-600 dark:text-red-400">
                    {bsResult.greeks.theta_daily.toFixed(2)}
                  </div>
                </div>
                <div className="rounded border border-[var(--border)] bg-[var(--surface-alt)] p-2">
                  <div className="text-[10px] text-[var(--muted-foreground)]">Vega (ν / 1% IV)</div>
                  <div className="font-mono text-sm font-bold">{bsResult.greeks.vega_per_1pct.toFixed(2)}</div>
                </div>
                <div className="rounded border border-[var(--border)] bg-[var(--surface-alt)] p-2">
                  <div className="text-[10px] text-[var(--muted-foreground)]">Rho (ρ / 1% r)</div>
                  <div className="font-mono text-sm font-bold">{bsResult.greeks.rho_per_1pct.toFixed(2)}</div>
                </div>
              </div>

              <div className="rounded-md border border-indigo-500/30 bg-indigo-500/5 p-2.5 text-[11px]">
                <strong>Delta-Neutral Hedge Ratio:</strong> {bsResult.delta_neutral_hedge.hedge_action} (10 Lots:{" "}
                <span className="font-mono font-bold">{bsResult.delta_neutral_hedge.hedge_units_per_10_lots}</span>{" "}
                underlying units).
              </div>

              {/* Payoff Curve SVG */}
              <PayoffSvg curve={bsResult.payoff_curve} spot={bsResult.spot} />
            </div>
          )}
        </div>
      )}
    </div>
  );
}

function ZScoreChart({
  series,
  threshold,
}: {
  series: NonNullable<PairAnalysisResponse["series"]>;
  threshold: number;
}) {
  const w = 640;
  const h = 140;
  const pad = 14;
  const vals = series.map((p) => p.zscore);
  const maxAbs = Math.max(threshold + 0.5, ...vals.map((v) => Math.abs(v)), 2.5);
  const yFor = (z: number) => pad + ((maxAbs - z) / (2 * maxAbs)) * (h - 2 * pad);
  const xFor = (i: number) => pad + (i / Math.max(1, series.length - 1)) * (w - 2 * pad);
  const path = series
    .map((p, i) => `${i === 0 ? "M" : "L"}${xFor(i).toFixed(1)},${yFor(p.zscore).toFixed(1)}`)
    .join(" ");

  return (
    <div className="rounded border border-[var(--border)] bg-[var(--surface-alt)] p-2">
      <div className="mb-1 flex items-center justify-between text-[10px] text-[var(--muted-foreground)]">
        <span>Rolling Pair Spread Z-Score (Last {series.length} bars)</span>
        <span>
          +{threshold}σ Short Spread · 0σ Mean · -{threshold}σ Long Spread
        </span>
      </div>
      <svg viewBox={`0 0 ${w} ${h}`} className="h-32 w-full overflow-visible">
        <line x1={pad} x2={w - pad} y1={yFor(threshold)} y2={yFor(threshold)} stroke="#ef4444" strokeDasharray="4 4" strokeWidth="1" />
        <line x1={pad} x2={w - pad} y1={yFor(0)} y2={yFor(0)} stroke="#64748b" strokeDasharray="2 3" strokeWidth="1" />
        <line x1={pad} x2={w - pad} y1={yFor(-threshold)} y2={yFor(-threshold)} stroke="#10b981" strokeDasharray="4 4" strokeWidth="1" />
        <path d={path} fill="none" stroke="#10b981" strokeWidth="2" />
      </svg>
    </div>
  );
}

function PayoffSvg({
  curve,
  spot,
}: {
  curve: BlackScholesResponse["payoff_curve"];
  spot: number;
}) {
  if (!curve.length) return null;
  const w = 640;
  const h = 140;
  const pad = 14;
  const allY = curve.flatMap((p) => [p.expiry_pnl_lot, p.current_bs_pnl_lot, 0]);
  const minY = Math.min(...allY);
  const maxY = Math.max(...allY, minY + 1);
  const xFor = (i: number) => pad + (i / Math.max(1, curve.length - 1)) * (w - 2 * pad);
  const yFor = (val: number) => pad + ((maxY - val) / (maxY - minY)) * (h - 2 * pad);
  const expPath = curve.map((p, i) => `${i === 0 ? "M" : "L"}${xFor(i).toFixed(1)},${yFor(p.expiry_pnl_lot).toFixed(1)}`).join(" ");
  const curPath = curve.map((p, i) => `${i === 0 ? "M" : "L"}${xFor(i).toFixed(1)},${yFor(p.current_bs_pnl_lot).toFixed(1)}`).join(" ");

  return (
    <div className="rounded border border-[var(--border)] bg-[var(--surface-alt)] p-2">
      <div className="mb-1 flex items-center justify-between text-[10px] text-[var(--muted-foreground)]">
        <span>1-Lot Long Option Payoff (±10% around Spot {spot})</span>
        <span>Green: Expiry Payoff · Indigo: Current BS Value</span>
      </div>
      <svg viewBox={`0 0 ${w} ${h}`} className="h-32 w-full overflow-visible">
        <line x1={pad} x2={w - pad} y1={yFor(0)} y2={yFor(0)} stroke="#64748b" strokeDasharray="3 3" strokeWidth="1" />
        <path d={expPath} fill="none" stroke="#10b981" strokeWidth="2" />
        <path d={curPath} fill="none" stroke="#6366f1" strokeWidth="1.8" strokeDasharray="4 2" />
      </svg>
    </div>
  );
}
