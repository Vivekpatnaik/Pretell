"use client";

import { useEffect, useState } from "react";
import {
  Activity,
  AlertTriangle,
  Calculator,
  CheckCircle2,
  GitCompareArrows,
  Layers,
  RefreshCw,
  Search,
  ShieldAlert,
  ShoppingBag,
} from "lucide-react";

import { Badge } from "@/components/ui/badge";
import { Button } from "@/components/ui/button";
import {
  BlackScholesResponse,
  engineApi,
  FnoUnderlyingEntry,
  generateIdempotencyKey,
  IndiaFnoDeskResponse,
  OptionSpreadStrategyType,
  OrderRecord,
  PairAnalysisResponse,
  PairsScanResponse,
  SpreadStrategyResponse,
} from "@/lib/api/engine";

interface QuantLabPanelProps {
  selectedSymbol: string;
  selectedCountry: string;
  liveSpot?: number | null;
  liveHv20?: number | null;
  executionMode?: "paper" | "live";
  liveReady?: boolean;
  fnoFocus?: { symbol: string; nonce: number } | null;
  onOrderExecuted?: () => void;
  onSelectSymbol?: (symbol: string) => void;
}

export function QuantLabPanel({
  selectedSymbol,
  selectedCountry,
  liveSpot,
  liveHv20,
  executionMode = "paper",
  liveReady = false,
  fnoFocus,
  onOrderExecuted,
  onSelectSymbol,
}: QuantLabPanelProps) {
  const [subTab, setSubTab] = useState<"pairs" | "fno" | "options">("fno");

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

  // --- India F&O 4-Pillar Desk, All NSE/BSE Universe & Options Buying state ---
  const [fnoExchangeFilter, setFnoExchangeFilter] = useState<"ALL" | "NSE" | "BSE">("ALL");
  const [fnoAssetTypeFilter, setFnoAssetTypeFilter] = useState<"ALL" | "INDEX" | "EQUITY">("ALL");
  const [fnoExchange, setFnoExchange] = useState<"NSE" | "BSE">("NSE");
  const [fnoUnderlying, setFnoUnderlying] = useState<string>("NIFTY");
  const [fnoExpiry, setFnoExpiry] = useState<string>("");
  const [fnoSearch, setFnoSearch] = useState<string>("");
  const [fnoUniverse, setFnoUniverse] = useState<FnoUnderlyingEntry[]>([]);
  const [fnoUniverseMeta, setFnoUniverseMeta] = useState<{ total: number; stocks_count: number; source: string } | null>(null);
  const [fnoDesk, setFnoDesk] = useState<IndiaFnoDeskResponse | null>(null);
  const [loadingFno, setLoadingFno] = useState(false);
  const [fnoError, setFnoError] = useState<string | null>(null);
  const [spreadType, setSpreadType] = useState<OptionSpreadStrategyType>("BULL_CALL_SPREAD");
  const [spreadWidthSteps, setSpreadWidthSteps] = useState<number>(2);
  const [spreadResult, setSpreadResult] = useState<SpreadStrategyResponse | null>(null);
  const [loadingSpread, setLoadingSpread] = useState(false);
  const [manualPcr, setManualPcr] = useState<string>("");

  // --- Indian Options Buying Order Ticket state ---
  const [buyContractSymbol, setBuyContractSymbol] = useState<string>("");
  const [buyContractLabel, setBuyContractLabel] = useState<string>("");
  const [buyOptType, setBuyOptType] = useState<"CE" | "PE">("CE");
  const [buyStrike, setBuyStrike] = useState<number>(0);
  const [buyLotSize, setBuyLotSize] = useState<number>(75);
  const [buyLots, setBuyLots] = useState<number>(1);
  const [buySide, setBuySide] = useState<"BUY" | "SELL">("BUY");
  const [buyOrderType, setBuyOrderType] = useState<"MARKET" | "LIMIT">("LIMIT");
  const [buyLimitPrice, setBuyLimitPrice] = useState<string>("");
  const [buyLiveLtp, setBuyLiveLtp] = useState<number | null>(null);
  const [buyLiveSource, setBuyLiveSource] = useState<string | null>(null);
  const [buyBsFair, setBuyBsFair] = useState<number>(0);
  const [buySlPrice, setBuySlPrice] = useState<string>("");
  const [buyTpPrice, setBuyTpPrice] = useState<string>("");
  const [loadingContractQuote, setLoadingContractQuote] = useState(false);
  const [buyingOption, setBuyingOption] = useState(false);
  const [buyOrderResult, setBuyOrderResult] = useState<OrderRecord | null>(null);
  const [buyOrderError, setBuyOrderError] = useState<string | null>(null);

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
    if (subTab === "fno" && !fnoDesk && !loadingFno) {
      const initSym = fnoFocus?.symbol || chartNseFnoTicker || fnoUnderlying;
      if (initSym !== fnoUnderlying) setFnoUnderlying(initSym);
      void handleLoadUniverse("ALL", fnoAssetTypeFilter);
      void handleLoadFnoDesk(initSym, fnoExchange, "");
    }
    if (subTab === "options" && !bsResult && !loadingBs) {
      void handlePriceOption(true);
    }
    // eslint-disable-next-line react-hooks/exhaustive-deps
  }, [subTab]);

  useEffect(() => {
    if (!fnoFocus?.symbol) return;
    setSubTab("fno");
    setFnoExchange("NSE");
    setFnoUnderlying(fnoFocus.symbol);
    setFnoExpiry("");
    void handleLoadFnoDesk(fnoFocus.symbol, "NSE", "");
    // eslint-disable-next-line react-hooks/exhaustive-deps
  }, [fnoFocus?.nonce]);

  async function handleLoadUniverse(
    exchFilter: "ALL" | "NSE" | "BSE" = fnoExchangeFilter,
    assetType: "ALL" | "INDEX" | "EQUITY" = fnoAssetTypeFilter
  ) {
    try {
      const uni = await engineApi.getFnoUniverse(exchFilter, "", assetType);
      setFnoUniverse(uni.underlyings);
      setFnoUniverseMeta({ total: uni.total, stocks_count: uni.stocks_count, source: uni.source });
    } catch {
      // ignore non-critical background universe load errors
    }
  }

  const chartNseFnoTicker = (() => {
    if (!selectedSymbol.startsWith("NSE:")) return null;
    const raw = selectedSymbol.slice(4).replace(/_OPT_REF$/, "").toUpperCase();
    return raw === "NIFTY50" ? "NIFTY" : raw;
  })();

  async function handleLoadFnoDesk(
    underlying: string = fnoUnderlying,
    exchange: "NSE" | "BSE" = fnoExchange,
    expiry: string = fnoExpiry
  ) {
    setLoadingFno(true);
    setFnoError(null);
    try {
      const res = await engineApi.getIndiaFnoDesk({
        underlying,
        exchange,
        expiry: expiry || undefined,
        width_steps: spreadWidthSteps,
      });
      setFnoDesk(res);
      setFnoExchange((res.exchange as "NSE" | "BSE") || exchange);
      setFnoExpiry(res.selected_expiry || "");
      setSpreadResult(res.spread_preview);
      setSpreadType(res.spread_preview.strategy_type);

      // Auto-select sweet-spot contract into the Options Buying Ticket
      const bullSide =
        res.spot_structure_15m.vwap_15m === null || res.spot >= res.spot_structure_15m.vwap_15m;
      const pick = bullSide ? res.strike_ladder.recommended_ce_buy : res.strike_ladder.recommended_pe_buy;
      const pickType: "CE" | "PE" = bullSide ? "CE" : "PE";
      if (pick?.canonical_symbol) {
        const matchRow = res.strike_ladder.ladder.find((r) => r.strike === pick.strike);
        const livePx = pickType === "CE" ? matchRow?.ce_ltp ?? null : matchRow?.pe_ltp ?? null;
        setBuyContractSymbol(pick.canonical_symbol);
        setBuyContractLabel(
          `${res.underlying} ${pick.strike} ${pickType} (${res.sebi_expiry.next_expiry_label})`
        );
        setBuyOptType(pickType);
        setBuyStrike(pick.strike);
        setBuyLotSize(Number(pick.lot_size || res.sebi_expiry.lot_size || 1));
        setBuyBsFair(pick.fair_value);
        setBuyLiveLtp(livePx);
        setBuyLiveSource(livePx ? res.option_chain.source || "live_chain" : null);
        setBuyLimitPrice(String(livePx || pick.fair_value));
        setBuyOrderType(livePx ? "MARKET" : "LIMIT");
      }
    } catch (e) {
      setFnoError(e instanceof Error ? e.message : "Failed to load India F&O Desk");
    } finally {
      setLoadingFno(false);
    }
  }

  async function selectOptionForOrder(params: {
    canonicalSymbol: string;
    tradingLabel: string;
    optType: "CE" | "PE";
    strike: number;
    lotSize: number;
    bsFair: number;
    liveLtp?: number | null;
  }) {
    setBuyContractSymbol(params.canonicalSymbol);
    setBuyContractLabel(params.tradingLabel);
    setBuyOptType(params.optType);
    setBuyStrike(params.strike);
    setBuyLotSize(Math.max(1, params.lotSize));
    setBuyBsFair(params.bsFair);
    setBuyLiveLtp(params.liveLtp ?? null);
    setBuyLiveSource(params.liveLtp ? fnoDesk?.option_chain.source || "live_chain" : null);
    setBuyLimitPrice(String(params.liveLtp || params.bsFair));
    setBuyOrderType(params.liveLtp ? "MARKET" : "LIMIT");
    setBuyOrderResult(null);
    setBuyOrderError(null);
    void refreshOptionContractQuote(params.canonicalSymbol);
  }

  async function refreshOptionContractQuote(sym = buyContractSymbol) {
    if (!sym) return;
    setLoadingContractQuote(true);
    try {
      const res = await engineApi.getOptionContractQuote(sym);
      if (res.quote.status === "ok" || res.quote.status === "delayed") {
        if (res.quote.price && res.quote.price > 0) {
          setBuyLiveLtp(res.quote.price);
          setBuyLiveSource(res.quote.source);
          setBuyLimitPrice(String(res.quote.price));
        }
      } else {
        setBuyLiveLtp(null);
        setBuyLiveSource(null);
      }
    } catch {
      // keep existing state cleanly
    } finally {
      setLoadingContractQuote(false);
    }
  }

  async function handleSubmitOptionOrder() {
    if (!buyContractSymbol) return;
    setBuyingOption(true);
    setBuyOrderError(null);
    setBuyOrderResult(null);
    try {
      const qty = Math.max(1, Math.round(buyLots)) * Math.max(1, buyLotSize);
      const limitNum = Number(buyLimitPrice);
      const slNum = Number(buySlPrice);
      const tpNum = Number(buyTpPrice);
      const idempotencyKey = generateIdempotencyKey("opt");

      let approvalToken: string | undefined;
      if (executionMode === "live") {
        if (!liveReady) {
          throw new Error("Live Broker locked ya disconnected hai. Broker Gateway mein connect & unlock karein.");
        }
        const tok = await engineApi.requestOrderApproval({
          canonical_symbol: buyContractSymbol,
          mode: "live",
          side: buySide,
          order_type: buyOrderType,
          quantity: qty,
          limit_price: buyOrderType === "LIMIT" && limitNum > 0 ? limitNum : undefined,
          idempotency_key: idempotencyKey,
        });
        approvalToken = tok.approval_token;
      }

      const res = await engineApi.submitOrder({
        canonical_symbol: buyContractSymbol,
        mode: executionMode,
        side: buySide,
        order_type: buyOrderType,
        quantity: qty,
        limit_price: buyOrderType === "LIMIT" && limitNum > 0 ? limitNum : undefined,
        reference_price: buyLiveLtp ?? (limitNum > 0 ? limitNum : undefined),
        stop_loss: Number.isFinite(slNum) && slNum > 0 ? slNum : undefined,
        take_profit: Number.isFinite(tpNum) && tpNum > 0 ? tpNum : undefined,
        idempotency_key: idempotencyKey,
        approval_token: approvalToken,
      });
      setBuyOrderResult(res);
      onOrderExecuted?.();
    } catch (e) {
      setBuyOrderError(e instanceof Error ? e.message : "Option order submission failed");
    } finally {
      setBuyingOption(false);
    }
  }

  async function handleRecalcSpread(
    nextStrategy: OptionSpreadStrategyType = spreadType,
    nextWidth: number = spreadWidthSteps
  ) {
    if (!fnoDesk) return;
    setLoadingSpread(true);
    try {
      const res = await engineApi.buildOptionSpread({
        underlying: fnoDesk.underlying,
        canonical_symbol: fnoDesk.canonical_symbol,
        spot: fnoDesk.spot,
        strike_step: fnoDesk.sebi_expiry.strike_step,
        days_to_expiry: fnoDesk.sebi_expiry.days_to_expiry,
        volatility_pct: fnoDesk.benchmark_vol_pct,
        lot_size: fnoDesk.sebi_expiry.lot_size,
        strategy_type: nextStrategy,
        width_steps: nextWidth,
      });
      setSpreadResult(res);
    } catch (e) {
      setFnoError(e instanceof Error ? e.message : "Failed to calculate spread");
    } finally {
      setLoadingSpread(false);
    }
  }

  function loadStrikeIntoBsPricer(strike: number, type: "CE" | "PE") {
    if (fnoDesk) {
      setOptSpot(String(fnoDesk.spot));
      setOptDte(String(fnoDesk.sebi_expiry.days_to_expiry));
      setOptVol(String(fnoDesk.benchmark_vol_pct));
      setOptLotSize(String(fnoDesk.sebi_expiry.lot_size));
    }
    setOptType(type);
    setOptStrike(String(strike));
    setSubTab("options");
  }

  return (
    <div className="space-y-4">
      <div className="flex flex-wrap items-center justify-between gap-2 rounded-lg border border-[var(--border)] bg-[var(--surface-alt)] p-3">
        <div>
          <div className="text-xs font-bold text-[var(--foreground)]">
            Institutional Quant Lab — Market Inefficiency Desk
          </div>
          <div className="text-[11px] text-[var(--muted-foreground)]">
            India F&amp;O 4-Pillar Desk (VWAP · OI/PCR · VIX · Δ0.55 Strikes &amp; Spreads), Stat-Arb Pairs, aur BS Pricer
          </div>
        </div>
        <div className="flex flex-wrap gap-1.5">
          <Button
            size="sm"
            variant={subTab === "fno" ? "default" : "secondary"}
            onClick={() => setSubTab("fno")}
          >
            <Layers className="h-3.5 w-3.5" />
            India F&amp;O 4-Pillar
          </Button>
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
            BS Single-Leg
          </Button>
        </div>
      </div>

      {/* ================= INDIA F&O 4-PILLAR DESK SUB-TAB ================= */}
      {subTab === "fno" && (
        <div className="space-y-4">
          <div className="space-y-2 rounded-lg border border-[var(--border)] bg-[var(--card)] p-3 text-xs">
            <div className="flex flex-wrap items-center justify-between gap-2">
              <div className="flex flex-wrap items-center gap-1.5">
                {(["ALL", "NSE", "BSE"] as const).map((ex) => (
                  <Button
                    key={ex}
                    size="sm"
                    variant={fnoExchangeFilter === ex ? "default" : "secondary"}
                    onClick={() => {
                      setFnoExchangeFilter(ex);
                      void handleLoadUniverse(ex, fnoAssetTypeFilter);
                    }}
                  >
                    {ex === "ALL" ? "All India (NSE+BSE)" : `${ex} F&O`}
                  </Button>
                ))}
                <span className="mx-1 text-[var(--border)]">|</span>
                {(
                  [
                    { id: "ALL", label: "All Contracts" },
                    { id: "INDEX", label: "Index Options" },
                    { id: "EQUITY", label: "NSE Stock Options" },
                  ] as const
                ).map((at) => (
                  <Button
                    key={at.id}
                    size="sm"
                    variant={fnoAssetTypeFilter === at.id ? "default" : "outline"}
                    onClick={() => {
                      setFnoAssetTypeFilter(at.id);
                      const nextEx = at.id === "EQUITY" ? "NSE" : fnoExchangeFilter;
                      if (at.id === "EQUITY" && fnoExchangeFilter === "BSE") {
                        setFnoExchangeFilter("NSE");
                      }
                      void handleLoadUniverse(nextEx, at.id);
                      if (at.id === "EQUITY" && ["NIFTY", "BANKNIFTY", "FINNIFTY", "MIDCPNIFTY", "SENSEX", "BANKEX"].includes(fnoUnderlying)) {
                        setFnoExchange("NSE");
                        setFnoUnderlying("RELIANCE");
                        setFnoExpiry("");
                        void handleLoadFnoDesk("RELIANCE", "NSE", "");
                      }
                    }}
                  >
                    {at.label}
                  </Button>
                ))}
                <span className="mx-1 text-[var(--border)]">|</span>
                {fnoAssetTypeFilter !== "EQUITY" &&
                  [
                    { sym: "NIFTY", ex: "NSE" as const },
                    { sym: "BANKNIFTY", ex: "NSE" as const },
                    { sym: "FINNIFTY", ex: "NSE" as const },
                    { sym: "MIDCPNIFTY", ex: "NSE" as const },
                    { sym: "SENSEX", ex: "BSE" as const },
                    { sym: "BANKEX", ex: "BSE" as const },
                  ]
                    .filter((idx) => fnoExchangeFilter === "ALL" || idx.ex === fnoExchangeFilter)
                    .map((idx) => (
                      <Button
                        key={`${idx.ex}-${idx.sym}`}
                        size="sm"
                        variant={fnoUnderlying === idx.sym && fnoExchange === idx.ex ? "default" : "outline"}
                        onClick={() => {
                          setFnoUnderlying(idx.sym);
                          setFnoExchange(idx.ex);
                          setFnoExpiry("");
                          void handleLoadFnoDesk(idx.sym, idx.ex, "");
                        }}
                      >
                        {idx.sym} <span className="ml-1 text-[9px] opacity-70">{idx.ex}</span>
                      </Button>
                    ))}
              </div>
              <div className="flex flex-wrap items-center gap-2">
                {chartNseFnoTicker && chartNseFnoTicker !== fnoUnderlying && (
                  <Button
                    size="sm"
                    variant="default"
                    onClick={() => {
                      setFnoExchange("NSE");
                      setFnoUnderlying(chartNseFnoTicker);
                      setFnoExpiry("");
                      void handleLoadFnoDesk(chartNseFnoTicker, "NSE", "");
                    }}
                  >
                    Load {chartNseFnoTicker} Options
                  </Button>
                )}
                {fnoDesk && onSelectSymbol && (
                  <Button
                    size="sm"
                    variant="outline"
                    onClick={() => onSelectSymbol(fnoDesk.canonical_symbol)}
                  >
                    Open {fnoDesk.underlying} Chart
                  </Button>
                )}
                <Button
                  size="sm"
                  variant="outline"
                  onClick={() => void handleLoadFnoDesk(fnoUnderlying, fnoExchange, fnoExpiry)}
                  disabled={loadingFno}
                >
                  <RefreshCw className={`h-3.5 w-3.5 ${loadingFno ? "animate-spin" : ""}`} />
                  {loadingFno ? "Syncing Live Desk..." : "Refresh F&O Desk"}
                </Button>
              </div>
            </div>

            {/* Quick NSE Stock Options Strip (Equity Derivatives) */}
            {fnoAssetTypeFilter !== "INDEX" && fnoExchangeFilter !== "BSE" && (
              <div className="flex flex-wrap items-center gap-1.5 border-t border-[var(--border)]/60 pt-2">
                <span className="text-[10px] font-bold uppercase tracking-wide text-emerald-700 dark:text-emerald-400">
                  NSE Stock Options:
                </span>
                {[
                  "RELIANCE",
                  "HDFCBANK",
                  "ICICIBANK",
                  "TCS",
                  "INFY",
                  "SBIN",
                  "BHARTIARTL",
                  "BAJFINANCE",
                  "LT",
                  "MARUTI",
                  "AXISBANK",
                  "TITAN",
                  "ADANIENT",
                  "TATAPOWER",
                  "SUNPHARMA",
                ].map((stk) => (
                  <button
                    key={stk}
                    type="button"
                    onClick={() => {
                      setFnoExchange("NSE");
                      setFnoUnderlying(stk);
                      setFnoExpiry("");
                      void handleLoadFnoDesk(stk, "NSE", "");
                    }}
                    className={`rounded border px-2 py-0.5 font-mono text-[11px] font-semibold transition ${
                      fnoUnderlying === stk && fnoExchange === "NSE"
                        ? "border-emerald-600 bg-emerald-600 text-white"
                        : "border-[var(--border)] bg-[var(--surface-alt)] text-[var(--foreground)] hover:border-emerald-500"
                    }`}
                  >
                    {stk}
                  </button>
                ))}
              </div>
            )}

            {/* Searchable All-India F&O Stocks & Real Exchange Expiry Selector */}
            <div className="flex flex-wrap items-center gap-2 border-t border-[var(--border)]/60 pt-2">
              <div className="relative flex flex-1 min-w-[210px] items-center gap-1">
                <Search className="pointer-events-none absolute left-2 top-2 h-3.5 w-3.5 text-[var(--muted-foreground)]" />
                <input
                  type="text"
                  placeholder={`Search NSE F&O Stocks (${fnoUniverseMeta?.stocks_count ?? "200+"} stocks: RELIANCE, HAL, BEL, TRENT)...`}
                  value={fnoSearch}
                  onChange={(e) => setFnoSearch(e.target.value)}
                  onKeyDown={(e) => {
                    if (e.key === "Enter" && fnoSearch.trim()) {
                      const typed = fnoSearch.trim().toUpperCase().replace(/^NSE:/, "");
                      setFnoExchange("NSE");
                      setFnoUnderlying(typed);
                      setFnoExpiry("");
                      void handleLoadFnoDesk(typed, "NSE", "");
                    }
                  }}
                  className="w-full rounded-md border border-[var(--border)] bg-[var(--surface-alt)] pl-7 pr-2 py-1.5 text-xs"
                />
                {fnoSearch.trim() && (
                  <Button
                    size="sm"
                    variant="outline"
                    onClick={() => {
                      const typed = fnoSearch.trim().toUpperCase().replace(/^NSE:/, "");
                      setFnoExchange("NSE");
                      setFnoUnderlying(typed);
                      setFnoExpiry("");
                      void handleLoadFnoDesk(typed, "NSE", "");
                    }}
                  >
                    Load
                  </Button>
                )}
              </div>
              <select
                value={`${fnoExchange}:${fnoUnderlying}`}
                onChange={(e) => {
                  const [ex, sym] = e.target.value.split(":") as ["NSE" | "BSE", string];
                  if (!sym) return;
                  setFnoExchange(ex);
                  setFnoUnderlying(sym);
                  setFnoExpiry("");
                  void handleLoadFnoDesk(sym, ex, "");
                }}
                className="min-w-[230px] rounded-md border border-[var(--border)] bg-[var(--surface-alt)] px-2 py-1.5 font-mono text-xs"
              >
                {fnoUniverse
                  .filter(
                    (u) =>
                      !fnoSearch.trim() ||
                      u.symbol.includes(fnoSearch.trim().toUpperCase()) ||
                      u.name.toUpperCase().includes(fnoSearch.trim().toUpperCase())
                  )
                  .slice(0, 300)
                  .map((u) => (
                    <option key={`${u.exchange}:${u.symbol}`} value={`${u.exchange}:${u.symbol}`}>
                      [{u.exchange} · {u.fno_segment}] {u.symbol} ({u.asset_type === "INDEX" ? "Index" : "Stock Opt"}) · Lot {u.lot_size}
                    </option>
                  ))}
              </select>
              {fnoDesk?.expiries && fnoDesk.expiries.length > 0 && (
                <select
                  value={fnoExpiry || fnoDesk.selected_expiry || ""}
                  onChange={(e) => {
                    const exp = e.target.value;
                    setFnoExpiry(exp);
                    void handleLoadFnoDesk(fnoUnderlying, fnoExchange, exp);
                  }}
                  className="rounded-md border border-[var(--border)] bg-[var(--surface-alt)] px-2 py-1.5 font-mono text-xs"
                >
                  {fnoDesk.expiries.map((ex) => (
                    <option key={ex.expiry_iso} value={ex.expiry_iso}>
                      Exp: {ex.expiry_nse} ({ex.days_to_expiry}d · Lot {ex.lot_size})
                    </option>
                  ))}
                </select>
              )}
              {fnoUniverseMeta && (
                <span className="text-[10px] text-[var(--muted-foreground)]">
                  Loaded {fnoUniverseMeta.total} underlyings ({fnoUniverseMeta.stocks_count} stocks)
                </span>
              )}
            </div>
          </div>

          {fnoError && (
            <div className="rounded-md border border-red-500/40 bg-red-500/10 p-2.5 text-xs text-red-700 dark:text-red-300">
              {fnoError}
            </div>
          )}

          {fnoDesk && (
            <>
              {/* SEBI 3:00-3:30 PM Settlement Alert Banner */}
              {fnoDesk.sebi_expiry.in_vwap_settlement_window && (
                <div className="flex items-center gap-2 rounded-lg border border-red-500/60 bg-red-500/15 p-3 text-xs font-semibold text-red-700 dark:text-red-300">
                  <ShieldAlert className="h-4 w-4 shrink-0" />
                  <span>{fnoDesk.sebi_expiry.sebi_rule_note}</span>
                </div>
              )}

              {/* 4-Pillar Synthesis Verdict */}
              <div className="rounded-lg border border-emerald-600/40 bg-emerald-500/10 p-3 text-xs">
                <div className="flex flex-wrap items-center justify-between gap-2">
                  <span className="font-bold text-emerald-800 dark:text-emerald-300">
                    4-Pillar F&amp;O Verdict: {fnoDesk.four_pillar_verdict.headline}
                  </span>
                  <span className="font-mono text-[11px] text-[var(--muted-foreground)]">
                    Spot: {fnoDesk.spot.toLocaleString()} · ATM: {fnoDesk.strike_ladder.atm_strike} · Vol Bench:{" "}
                    {fnoDesk.benchmark_vol_pct}% ({fnoDesk.vol_source})
                  </span>
                </div>
                <p className="mt-1 text-[11px] text-[var(--foreground)]">
                  {fnoDesk.four_pillar_verdict.summary}
                </p>
              </div>

              {/* 4 Pillars Grid */}
              <div className="grid grid-cols-1 gap-3 md:grid-cols-2 lg:grid-cols-4 text-xs">
                {/* Pillar 1: 15m Spot + VWAP + PDH/PDL */}
                <div className="space-y-1.5 rounded-lg border border-[var(--border)] bg-[var(--card)] p-3">
                  <div className="flex items-center justify-between">
                    <span className="font-bold text-[var(--foreground)]">1. Spot &amp; 15m VWAP</span>
                    <Badge
                      variant={
                        fnoDesk.spot_structure_15m.vwap_bias.startsWith("BULLISH")
                          ? "default"
                          : fnoDesk.spot_structure_15m.vwap_bias.startsWith("BEARISH")
                            ? "danger"
                            : "neutral"
                      }
                    >
                      {fnoDesk.spot_structure_15m.vwap_bias.split(" ")[0]}
                    </Badge>
                  </div>
                  <div className="font-mono text-sm font-bold">{fnoDesk.spot.toLocaleString()}</div>
                  <div className="space-y-0.5 text-[11px] text-[var(--muted-foreground)]">
                    <div>
                      15m VWAP:{" "}
                      <span className="font-mono font-semibold text-[var(--foreground)]">
                        {fnoDesk.spot_structure_15m.vwap_15m ?? "—"}
                      </span>{" "}
                      · RSI(15m): {fnoDesk.spot_structure_15m.rsi14_15m ?? "—"}
                    </div>
                    <div>
                      PDH / PDL:{" "}
                      <span className="font-mono">
                        {fnoDesk.spot_structure_15m.pdh ?? "—"} / {fnoDesk.spot_structure_15m.pdl ?? "—"}
                      </span>
                    </div>
                    <div className="text-[10px] font-semibold text-emerald-700 dark:text-emerald-400">
                      {fnoDesk.spot_structure_15m.range_context.replaceAll("_", " ")}
                    </div>
                  </div>
                </div>

                {/* Pillar 2: Option Chain (OI Walls + PCR + Max Pain) */}
                <div className="space-y-1.5 rounded-lg border border-[var(--border)] bg-[var(--card)] p-3">
                  <div className="flex items-center justify-between">
                    <span className="font-bold text-[var(--foreground)]">2. Option Chain &amp; PCR</span>
                    <Badge variant={fnoDesk.option_chain.available ? "default" : "warning"}>
                      {fnoDesk.option_chain.available ? "NSE LIVE" : "UNAVAILABLE"}
                    </Badge>
                  </div>
                  {fnoDesk.option_chain.available ? (
                    <div className="space-y-0.5 text-[11px] text-[var(--muted-foreground)]">
                      <div className="font-mono text-sm font-bold text-[var(--foreground)]">
                        PCR: {fnoDesk.option_chain.pcr ?? "—"} · Max Pain: {fnoDesk.option_chain.max_pain_strike ?? "—"}
                      </div>
                      <div>
                        Max Call OI (Res):{" "}
                        <span className="font-mono font-semibold text-red-600 dark:text-red-400">
                          {fnoDesk.option_chain.max_call_oi_strike ?? "—"}
                        </span>
                      </div>
                      <div>
                        Max Put OI (Sup):{" "}
                        <span className="font-mono font-semibold text-emerald-600 dark:text-emerald-400">
                          {fnoDesk.option_chain.max_put_oi_strike ?? "—"}
                        </span>
                      </div>
                      <div className="text-[10px]">{fnoDesk.option_chain.pcr_signal}</div>
                    </div>
                  ) : (
                    <div className="space-y-1.5 text-[11px] text-[var(--muted-foreground)]">
                      <p className="text-[10px] leading-snug">{fnoDesk.option_chain.reason}</p>
                      <div className="flex items-center gap-1.5">
                        <input
                          type="number"
                          step="0.05"
                          placeholder="Enter NSE PCR (e.g. 1.25)"
                          value={manualPcr}
                          onChange={(e) => setManualPcr(e.target.value)}
                          className="w-full rounded border border-[var(--border)] bg-[var(--surface-alt)] px-2 py-1 font-mono text-[11px]"
                        />
                      </div>
                      {Number(manualPcr) > 0 && (
                        <div className="text-[10px] font-semibold text-[var(--foreground)]">
                          {Number(manualPcr) > 1.2
                            ? "PCR > 1.2 → Overbought / Strong Put Support"
                            : Number(manualPcr) < 0.7
                              ? "PCR < 0.7 → Oversold / Heavy Call Writing"
                              : "PCR 0.7–1.2 → Balanced / Range-bound"}
                        </div>
                      )}
                    </div>
                  )}
                </div>

                {/* Pillar 3: India VIX & IV Crush Guard */}
                <div className="space-y-1.5 rounded-lg border border-[var(--border)] bg-[var(--card)] p-3">
                  <div className="flex items-center justify-between">
                    <span className="font-bold text-[var(--foreground)]">3. India VIX &amp; IV Guard</span>
                    <Badge
                      variant={
                        fnoDesk.india_vix.regime === "HIGH_VIX_IV_CRUSH"
                          ? "danger"
                          : fnoDesk.india_vix.regime === "LOW_VIX_CHEAP"
                            ? "default"
                            : "neutral"
                      }
                    >
                      {fnoDesk.india_vix.regime.replaceAll("_", " ")}
                    </Badge>
                  </div>
                  <div className="font-mono text-sm font-bold">
                    {fnoDesk.india_vix.available && fnoDesk.india_vix.value
                      ? `${fnoDesk.india_vix.value} (${(fnoDesk.india_vix.change_pct ?? 0) >= 0 ? "+" : ""}${fnoDesk.india_vix.change_pct ?? 0}%)`
                      : `HV20: ${fnoDesk.hv20 ?? fnoDesk.benchmark_vol_pct}%`}
                  </div>
                  <p className="text-[10px] leading-snug text-[var(--muted-foreground)]">
                    {fnoDesk.india_vix.guidance}
                  </p>
                </div>

                {/* Pillar 4: SEBI Expiry & Lot Rules */}
                <div className="space-y-1.5 rounded-lg border border-[var(--border)] bg-[var(--card)] p-3">
                  <div className="flex items-center justify-between">
                    <span className="font-bold text-[var(--foreground)]">4. SEBI Expiry &amp; Lot</span>
                    <Badge variant={fnoDesk.sebi_expiry.is_expiry_day ? "danger" : "neutral"}>
                      {fnoDesk.sebi_expiry.days_to_expiry}d left
                    </Badge>
                  </div>
                  <div className="font-mono text-sm font-bold">
                    {fnoDesk.sebi_expiry.next_expiry_label}
                  </div>
                  <div className="space-y-0.5 text-[11px] text-[var(--muted-foreground)]">
                    <div>
                      Lot Size: <span className="font-mono font-bold text-[var(--foreground)]">{fnoDesk.sebi_expiry.lot_size}</span> · Step:{" "}
                      <span className="font-mono font-bold text-[var(--foreground)]">{fnoDesk.sebi_expiry.strike_step}</span>
                    </div>
                    <div className="text-[10px] leading-snug">{fnoDesk.sebi_expiry.ist_now_str}</div>
                  </div>
                </div>
              </div>

              {/* Sweet Spot Strike Picker Summary */}
              <div className="grid grid-cols-1 gap-3 md:grid-cols-2 text-xs">
                {fnoDesk.strike_ladder.recommended_ce_buy && (
                  <div className="flex items-center justify-between gap-2 rounded-lg border border-emerald-600/40 bg-emerald-500/5 p-3">
                    <div>
                      <div className="text-[10px] font-bold uppercase text-emerald-700 dark:text-emerald-400">
                        Institutional Sweet-Spot Call (Δ 0.50–0.65)
                      </div>
                      <div className="font-mono text-sm font-bold">
                        {fnoDesk.underlying} {fnoDesk.strike_ladder.recommended_ce_buy.strike} CE ·{" "}
                        {fnoDesk.strike_ladder.recommended_ce_buy.ltp
                          ? `Live ₹${fnoDesk.strike_ladder.recommended_ce_buy.ltp}`
                          : `Fair ₹${fnoDesk.strike_ladder.recommended_ce_buy.fair_value}`}
                      </div>
                      <div className="text-[11px] text-[var(--muted-foreground)]">
                        Δ {fnoDesk.strike_ladder.recommended_ce_buy.delta} · Θ {fnoDesk.strike_ladder.recommended_ce_buy.theta_daily}/day · Lot{" "}
                        {fnoDesk.strike_ladder.recommended_ce_buy.lot_size ?? fnoDesk.sebi_expiry.lot_size}
                      </div>
                    </div>
                    <div className="flex flex-col gap-1">
                      {fnoDesk.strike_ladder.recommended_ce_buy.canonical_symbol && (
                        <Button
                          size="sm"
                          onClick={() =>
                            void selectOptionForOrder({
                              canonicalSymbol: fnoDesk.strike_ladder.recommended_ce_buy!.canonical_symbol!,
                              tradingLabel: `${fnoDesk.underlying} ${fnoDesk.strike_ladder.recommended_ce_buy!.strike} CE (${fnoDesk.sebi_expiry.next_expiry_label})`,
                              optType: "CE",
                              strike: fnoDesk.strike_ladder.recommended_ce_buy!.strike,
                              lotSize: Number(
                                fnoDesk.strike_ladder.recommended_ce_buy!.lot_size || fnoDesk.sebi_expiry.lot_size
                              ),
                              bsFair: fnoDesk.strike_ladder.recommended_ce_buy!.fair_value,
                              liveLtp: fnoDesk.strike_ladder.recommended_ce_buy!.ltp,
                            })
                          }
                        >
                          Buy CE
                        </Button>
                      )}
                      <Button
                        size="sm"
                        variant="outline"
                        onClick={() =>
                          loadStrikeIntoBsPricer(fnoDesk.strike_ladder.recommended_ce_buy!.strike, "CE")
                        }
                      >
                        BS Greeks
                      </Button>
                    </div>
                  </div>
                )}
                {fnoDesk.strike_ladder.recommended_pe_buy && (
                  <div className="flex items-center justify-between gap-2 rounded-lg border border-red-500/40 bg-red-500/5 p-3">
                    <div>
                      <div className="text-[10px] font-bold uppercase text-red-700 dark:text-red-400">
                        Institutional Sweet-Spot Put (Δ 0.50–0.65)
                      </div>
                      <div className="font-mono text-sm font-bold">
                        {fnoDesk.underlying} {fnoDesk.strike_ladder.recommended_pe_buy.strike} PE ·{" "}
                        {fnoDesk.strike_ladder.recommended_pe_buy.ltp
                          ? `Live ₹${fnoDesk.strike_ladder.recommended_pe_buy.ltp}`
                          : `Fair ₹${fnoDesk.strike_ladder.recommended_pe_buy.fair_value}`}
                      </div>
                      <div className="text-[11px] text-[var(--muted-foreground)]">
                        Δ {fnoDesk.strike_ladder.recommended_pe_buy.delta} · Θ {fnoDesk.strike_ladder.recommended_pe_buy.theta_daily}/day · Lot{" "}
                        {fnoDesk.strike_ladder.recommended_pe_buy.lot_size ?? fnoDesk.sebi_expiry.lot_size}
                      </div>
                    </div>
                    <div className="flex flex-col gap-1">
                      {fnoDesk.strike_ladder.recommended_pe_buy.canonical_symbol && (
                        <Button
                          size="sm"
                          variant="destructive"
                          onClick={() =>
                            void selectOptionForOrder({
                              canonicalSymbol: fnoDesk.strike_ladder.recommended_pe_buy!.canonical_symbol!,
                              tradingLabel: `${fnoDesk.underlying} ${fnoDesk.strike_ladder.recommended_pe_buy!.strike} PE (${fnoDesk.sebi_expiry.next_expiry_label})`,
                              optType: "PE",
                              strike: fnoDesk.strike_ladder.recommended_pe_buy!.strike,
                              lotSize: Number(
                                fnoDesk.strike_ladder.recommended_pe_buy!.lot_size || fnoDesk.sebi_expiry.lot_size
                              ),
                              bsFair: fnoDesk.strike_ladder.recommended_pe_buy!.fair_value,
                              liveLtp: fnoDesk.strike_ladder.recommended_pe_buy!.ltp,
                            })
                          }
                        >
                          Buy PE
                        </Button>
                      )}
                      <Button
                        size="sm"
                        variant="outline"
                        onClick={() =>
                          loadStrikeIntoBsPricer(fnoDesk.strike_ladder.recommended_pe_buy!.strike, "PE")
                        }
                      >
                        BS Greeks
                      </Button>
                    </div>
                  </div>
                )}
              </div>

              {/* 9-Strike ATM±4 Live Option Chain & Buying Ladder */}
              <div className="overflow-x-auto rounded-lg border border-[var(--border)] bg-[var(--card)] p-3 text-xs">
                <div className="mb-2 flex flex-wrap items-center justify-between gap-2">
                  <span className="font-bold text-[var(--foreground)]">
                    ATM ± 4 Live Option Chain &amp; Buying Ladder ({fnoDesk.exchange ?? "NSE"} · {fnoDesk.fno_segment ?? "NFO"} · {fnoDesk.underlying})
                  </span>
                  <span className="text-[10px] text-[var(--muted-foreground)]">
                    {fnoDesk.option_chain.available
                      ? `Live True Data: ${fnoDesk.option_chain.source} (${fnoDesk.option_chain.expiry_used})`
                      : "BS Theoretical Greeks active (connect broker for BSE live LTP)"}
                  </span>
                </div>
                <table className="w-full border-collapse text-right font-mono text-[11px]">
                  <thead>
                    <tr className="border-b border-[var(--border)] text-[10px] text-[var(--muted-foreground)]">
                      <th className="py-1.5 text-left">CE Buy</th>
                      <th className="py-1.5">CE OI (IV)</th>
                      <th className="py-1.5">CE Δ / Θ</th>
                      <th className="py-1.5">CE LTP / Fair</th>
                      <th className="bg-[var(--surface-alt)] px-2 py-1.5 text-center">STRIKE</th>
                      <th className="py-1.5">PE LTP / Fair</th>
                      <th className="py-1.5">PE Δ / Θ</th>
                      <th className="py-1.5">PE OI (IV)</th>
                      <th className="py-1.5 text-right">PE Buy</th>
                    </tr>
                  </thead>
                  <tbody>
                    {fnoDesk.strike_ladder.ladder.map((row) => (
                      <tr
                        key={row.strike}
                        className={`border-b border-[var(--border)]/50 ${
                          row.is_atm ? "bg-amber-500/10 font-semibold" : "hover:bg-[var(--surface-alt)]/60"
                        }`}
                      >
                        <td className="py-1.5 text-left">
                          <div className="flex items-center gap-1">
                            {row.ce_canonical_symbol && (
                              <button
                                type="button"
                                onClick={() =>
                                  void selectOptionForOrder({
                                    canonicalSymbol: row.ce_canonical_symbol!,
                                    tradingLabel:
                                      row.ce_trading_symbol ||
                                      `${fnoDesk.underlying} ${row.strike} CE (${fnoDesk.sebi_expiry.next_expiry_label})`,
                                    optType: "CE",
                                    strike: row.strike,
                                    lotSize: Number(row.ce_lot_size || fnoDesk.sebi_expiry.lot_size),
                                    bsFair: row.ce_fair_value,
                                    liveLtp: row.ce_ltp,
                                  })
                                }
                                className="rounded bg-emerald-600 px-1.5 py-0.5 text-[10px] font-sans font-bold text-white hover:bg-emerald-700"
                              >
                                Buy CE
                              </button>
                            )}
                            <span
                              className={`rounded px-1 py-0.5 text-[9px] font-sans font-bold ${
                                row.ce_tag.startsWith("SWEET_SPOT")
                                  ? "bg-emerald-500/20 text-emerald-700 dark:text-emerald-300"
                                  : row.ce_tag === "OTM_TRAP"
                                    ? "bg-red-500/15 text-red-600 dark:text-red-400"
                                    : "bg-slate-500/15 text-[var(--muted-foreground)]"
                              }`}
                            >
                              {row.ce_tag.startsWith("SWEET_SPOT") ? "SWEET" : row.ce_tag}
                            </span>
                          </div>
                        </td>
                        <td className="py-1.5 text-[10px] text-[var(--muted-foreground)]">
                          {row.ce_oi !== null ? `${row.ce_oi.toLocaleString()}` : "—"}
                          {row.ce_iv ? ` (${row.ce_iv}%)` : ""}
                        </td>
                        <td className="py-1.5 text-[var(--muted-foreground)]">
                          {row.ce_delta.toFixed(2)} / {row.ce_theta.toFixed(1)}
                        </td>
                        <td className="py-1.5">
                          <button
                            type="button"
                            onClick={() => loadStrikeIntoBsPricer(row.strike, "CE")}
                            className="underline decoration-dotted hover:text-emerald-600"
                          >
                            {row.ce_ltp ? (
                              <span className="font-bold text-emerald-700 dark:text-emerald-400">
                                ₹{row.ce_ltp}
                              </span>
                            ) : (
                              `₹${row.ce_fair_value}`
                            )}
                            {row.ce_ltp ? ` (BS ₹${row.ce_fair_value})` : ""}
                          </button>
                        </td>
                        <td className="bg-[var(--surface-alt)] px-2 py-1.5 text-center font-bold">
                          {row.strike} {row.is_atm ? "ATM" : ""}
                        </td>
                        <td className="py-1.5">
                          <button
                            type="button"
                            onClick={() => loadStrikeIntoBsPricer(row.strike, "PE")}
                            className="underline decoration-dotted hover:text-red-500"
                          >
                            {row.pe_ltp ? (
                              <span className="font-bold text-red-600 dark:text-red-400">
                                ₹{row.pe_ltp}
                              </span>
                            ) : (
                              `₹${row.pe_fair_value}`
                            )}
                            {row.pe_ltp ? ` (BS ₹${row.pe_fair_value})` : ""}
                          </button>
                        </td>
                        <td className="py-1.5 text-[var(--muted-foreground)]">
                          {row.pe_delta.toFixed(2)} / {row.pe_theta.toFixed(1)}
                        </td>
                        <td className="py-1.5 text-[10px] text-[var(--muted-foreground)]">
                          {row.pe_oi !== null ? `${row.pe_oi.toLocaleString()}` : "—"}
                          {row.pe_iv ? ` (${row.pe_iv}%)` : ""}
                        </td>
                        <td className="py-1.5 text-right">
                          <div className="flex items-center justify-end gap-1">
                            <span
                              className={`rounded px-1 py-0.5 text-[9px] font-sans font-bold ${
                                row.pe_tag.startsWith("SWEET_SPOT")
                                  ? "bg-emerald-500/20 text-emerald-700 dark:text-emerald-300"
                                  : row.pe_tag === "OTM_TRAP"
                                    ? "bg-red-500/15 text-red-600 dark:text-red-400"
                                    : "bg-slate-500/15 text-[var(--muted-foreground)]"
                              }`}
                            >
                              {row.pe_tag.startsWith("SWEET_SPOT") ? "SWEET" : row.pe_tag}
                            </span>
                            {row.pe_canonical_symbol && (
                              <button
                                type="button"
                                onClick={() =>
                                  void selectOptionForOrder({
                                    canonicalSymbol: row.pe_canonical_symbol!,
                                    tradingLabel:
                                      row.pe_trading_symbol ||
                                      `${fnoDesk.underlying} ${row.strike} PE (${fnoDesk.sebi_expiry.next_expiry_label})`,
                                    optType: "PE",
                                    strike: row.strike,
                                    lotSize: Number(row.pe_lot_size || fnoDesk.sebi_expiry.lot_size),
                                    bsFair: row.pe_fair_value,
                                    liveLtp: row.pe_ltp,
                                  })
                                }
                                className="rounded bg-red-600 px-1.5 py-0.5 text-[10px] font-sans font-bold text-white hover:bg-red-700"
                              >
                                Buy PE
                              </button>
                            )}
                          </div>
                        </td>
                      </tr>
                    ))}
                  </tbody>
                </table>
              </div>

              {/* Dedicated Indian NSE/BSE Options Buying Order Ticket */}
              {buyContractSymbol && (
                <div className="space-y-3 rounded-lg border border-emerald-600/40 bg-[var(--card)] p-4 text-xs">
                  <div className="flex flex-wrap items-center justify-between gap-2">
                    <div className="flex flex-wrap items-center gap-2">
                      <ShoppingBag className="h-4 w-4 text-emerald-600" />
                      <span className="text-sm font-bold text-[var(--foreground)]">
                        NSE / BSE Options Order Ticket — {buyContractLabel || buyContractSymbol}
                      </span>
                      <Badge variant={executionMode === "live" ? "danger" : "default"}>
                        {executionMode === "live" ? "LIVE BROKER" : "PAPER SIMULATOR"}
                      </Badge>
                      <Badge variant="neutral">
                        {buyContractSymbol} · Lot {buyLotSize}
                      </Badge>
                    </div>
                    <Button
                      size="sm"
                      variant="outline"
                      onClick={() => void refreshOptionContractQuote(buyContractSymbol)}
                      disabled={loadingContractQuote}
                    >
                      <RefreshCw className={`h-3 w-3 ${loadingContractQuote ? "animate-spin" : ""}`} />
                      Fetch Live LTP
                    </Button>
                  </div>

                  <div className="grid grid-cols-2 gap-2 sm:grid-cols-6">
                    <div className="space-y-1">
                      <label className="text-[10px] font-semibold text-[var(--muted-foreground)]">Side</label>
                      <select
                        value={buySide}
                        onChange={(e) => setBuySide(e.target.value as "BUY" | "SELL")}
                        className="w-full rounded-md border border-[var(--border)] bg-[var(--surface-alt)] px-2 py-1.5 font-semibold"
                      >
                        <option value="BUY">BUY ({buyOptType})</option>
                        <option value="SELL">SELL / EXIT ({buyOptType})</option>
                      </select>
                    </div>
                    <div className="space-y-1">
                      <label className="text-[10px] font-semibold text-[var(--muted-foreground)]">
                        Lots (× {buyLotSize})
                      </label>
                      <input
                        type="number"
                        min={1}
                        step={1}
                        value={buyLots}
                        onChange={(e) => setBuyLots(Math.max(1, Math.round(Number(e.target.value) || 1)))}
                        className="w-full rounded-md border border-[var(--border)] bg-[var(--surface-alt)] px-2 py-1.5 font-mono"
                      />
                    </div>
                    <div className="space-y-1">
                      <label className="text-[10px] font-semibold text-[var(--muted-foreground)]">Order Type</label>
                      <select
                        value={buyOrderType}
                        onChange={(e) => setBuyOrderType(e.target.value as "MARKET" | "LIMIT")}
                        className="w-full rounded-md border border-[var(--border)] bg-[var(--surface-alt)] px-2 py-1.5 font-semibold"
                      >
                        <option value="LIMIT">LIMIT (Exact Premium)</option>
                        <option value="MARKET" disabled={buyLiveLtp === null}>
                          MARKET ({buyLiveLtp !== null ? `Live ₹${buyLiveLtp}` : "Live LTP needed"})
                        </option>
                      </select>
                    </div>
                    <div className="space-y-1">
                      <label className="text-[10px] font-semibold text-[var(--muted-foreground)]">
                        {buyOrderType === "LIMIT" ? "Limit Price (₹)" : "Live LTP (₹)"}
                      </label>
                      <input
                        type="number"
                        step="0.05"
                        disabled={buyOrderType === "MARKET"}
                        value={buyOrderType === "MARKET" ? String(buyLiveLtp ?? "") : buyLimitPrice}
                        onChange={(e) => setBuyLimitPrice(e.target.value)}
                        className="w-full rounded-md border border-[var(--border)] bg-[var(--surface-alt)] px-2 py-1.5 font-mono"
                      />
                    </div>
                    <div className="space-y-1">
                      <label className="text-[10px] font-semibold text-[var(--muted-foreground)]">Stop-Loss (Opt)</label>
                      <input
                        type="number"
                        step="0.05"
                        placeholder="e.g. SL"
                        value={buySlPrice}
                        onChange={(e) => setBuySlPrice(e.target.value)}
                        className="w-full rounded-md border border-[var(--border)] bg-[var(--surface-alt)] px-2 py-1.5 font-mono"
                      />
                    </div>
                    <div className="space-y-1">
                      <label className="text-[10px] font-semibold text-[var(--muted-foreground)]">Target (Opt)</label>
                      <input
                        type="number"
                        step="0.05"
                        placeholder="e.g. TP"
                        value={buyTpPrice}
                        onChange={(e) => setBuyTpPrice(e.target.value)}
                        className="w-full rounded-md border border-[var(--border)] bg-[var(--surface-alt)] px-2 py-1.5 font-mono"
                      />
                    </div>
                  </div>

                  <div className="flex flex-wrap items-center justify-between gap-2 rounded border border-[var(--border)] bg-[var(--surface-alt)] p-2.5 text-[11px]">
                    <div>
                      Qty:{" "}
                      <strong className="font-mono">
                        {Math.max(1, buyLots) * Math.max(1, buyLotSize)} units ({buyLots} lot{buyLots > 1 ? "s" : ""})
                      </strong>{" "}
                      · Est. Premium Outlay:{" "}
                      <strong className="font-mono text-emerald-700 dark:text-emerald-400">
                        ₹
                        {(
                          Math.max(1, buyLots) *
                          Math.max(1, buyLotSize) *
                          (buyOrderType === "MARKET" ? buyLiveLtp ?? 0 : Number(buyLimitPrice) || 0)
                        ).toLocaleString(undefined, { maximumFractionDigits: 2 })}
                      </strong>{" "}
                      <span className="text-[10px] text-[var(--muted-foreground)]">
                        ({buyLiveLtp ? `Live LTP (${buyLiveSource})` : `No live LTP — BS Fair ₹${buyBsFair}, use LIMIT`})
                      </span>
                    </div>
                    <Button
                      size="sm"
                      variant={buySide === "BUY" ? "default" : "destructive"}
                      disabled={buyingOption}
                      onClick={() => void handleSubmitOptionOrder()}
                    >
                      {buyingOption
                        ? "Placing Order..."
                        : `${buySide} ${buyStrike} ${buyOptType} (${executionMode.toUpperCase()})`}
                    </Button>
                  </div>

                  {buyOrderError && (
                    <div className="rounded border border-red-500/40 bg-red-500/10 p-2 text-[11px] text-red-700 dark:text-red-300">
                      {buyOrderError}
                    </div>
                  )}
                  {buyOrderResult && (
                    <div className="flex items-center gap-2 rounded border border-emerald-600/40 bg-emerald-500/10 p-2 text-[11px] text-emerald-800 dark:text-emerald-300">
                      <CheckCircle2 className="h-4 w-4 shrink-0" />
                      <span>
                        Order <strong>{buyOrderResult.status.toUpperCase()}</strong> ({buyOrderResult.canonical_symbol}) ·{" "}
                        {buyOrderResult.side} {buyOrderResult.quantity} @ ₹
                        {buyOrderResult.avg_fill_price ?? buyOrderResult.limit_price ?? "—"}
                        {buyOrderResult.risk_check && !buyOrderResult.risk_check.passed
                          ? ` · Risk Rejected: ${buyOrderResult.risk_check.reasons.join("; ")}`
                          : ""}
                      </span>
                    </div>
                  )}
                </div>
              )}

              {/* 2-Leg Debit Spread & Volatility Strategy Builder */}
              {spreadResult && (
                <div className="space-y-3 rounded-lg border border-[var(--border)] bg-[var(--card)] p-4 text-xs">
                  <div className="flex flex-wrap items-center justify-between gap-2">
                    <div>
                      <div className="text-sm font-bold text-[var(--foreground)]">
                        Institutional Spread Builder — {spreadResult.title}
                      </div>
                      <div className="text-[11px] text-[var(--muted-foreground)]">
                        Naked Option Buying mein Theta burn hota hai; Spreads se Theta decay{" "}
                        <strong className="text-emerald-600 dark:text-emerald-400">
                          {spreadResult.theta_decay_saved_pct}%
                        </strong>{" "}
                        kam hota hai aur Max Loss cap rehta hai.
                      </div>
                    </div>
                    <div className="flex flex-wrap items-center gap-1.5">
                      <select
                        value={spreadType}
                        onChange={(e) => {
                          const next = e.target.value as OptionSpreadStrategyType;
                          setSpreadType(next);
                          void handleRecalcSpread(next, spreadWidthSteps);
                        }}
                        className="rounded-md border border-[var(--border)] bg-[var(--surface-alt)] px-2 py-1.5 text-xs font-semibold"
                      >
                        <option value="BULL_CALL_SPREAD">Bull Call Spread (Debit)</option>
                        <option value="BEAR_PUT_SPREAD">Bear Put Spread (Debit)</option>
                        <option value="STRADDLE_LONG">Long ATM Straddle (Low VIX)</option>
                        <option value="IRON_CONDOR">Iron Condor (Range / High VIX)</option>
                      </select>
                      <select
                        value={spreadWidthSteps}
                        onChange={(e) => {
                          const w = Number(e.target.value) || 2;
                          setSpreadWidthSteps(w);
                          void handleRecalcSpread(spreadType, w);
                        }}
                        className="rounded-md border border-[var(--border)] bg-[var(--surface-alt)] px-2 py-1.5 text-xs font-mono"
                      >
                        {[1, 2, 3, 4, 5].map((n) => (
                          <option key={n} value={n}>
                            Width: {n}x step ({n * fnoDesk.sebi_expiry.strike_step} pts)
                          </option>
                        ))}
                      </select>
                    </div>
                  </div>

                  {loadingSpread && (
                    <div className="flex items-center gap-1.5 text-[11px] text-[var(--muted-foreground)]">
                      <AlertTriangle className="h-3.5 w-3.5 animate-pulse" /> Recalculating legs...
                    </div>
                  )}

                  <div className="grid grid-cols-2 gap-2 sm:grid-cols-6">
                    <div className="rounded border border-[var(--border)] bg-[var(--surface-alt)] p-2">
                      <div className="text-[10px] text-[var(--muted-foreground)]">
                        {spreadResult.is_credit ? "Net Credit / Unit" : "Net Debit / Unit"}
                      </div>
                      <div className="font-mono text-sm font-bold">
                        ₹{Math.abs(spreadResult.net_debit_per_unit)}
                      </div>
                    </div>
                    <div className="rounded border border-[var(--border)] bg-[var(--surface-alt)] p-2">
                      <div className="text-[10px] text-[var(--muted-foreground)]">1-Lot Capital</div>
                      <div className="font-mono text-sm font-bold">
                        ₹{spreadResult.capital_required_1_lot.toLocaleString()}
                      </div>
                    </div>
                    <div className="rounded border border-red-500/30 bg-red-500/5 p-2">
                      <div className="text-[10px] text-[var(--muted-foreground)]">Max Loss (1 Lot)</div>
                      <div className="font-mono text-sm font-bold text-red-600 dark:text-red-400">
                        ₹{spreadResult.max_loss_1_lot.toLocaleString()}
                      </div>
                    </div>
                    <div className="rounded border border-emerald-600/30 bg-emerald-500/5 p-2">
                      <div className="text-[10px] text-[var(--muted-foreground)]">Max Profit (1 Lot)</div>
                      <div className="font-mono text-sm font-bold text-emerald-700 dark:text-emerald-400">
                        {typeof spreadResult.max_profit_1_lot === "number"
                          ? `₹${spreadResult.max_profit_1_lot.toLocaleString()}`
                          : spreadResult.max_profit_1_lot}
                      </div>
                    </div>
                    <div className="rounded border border-[var(--border)] bg-[var(--surface-alt)] p-2">
                      <div className="text-[10px] text-[var(--muted-foreground)]">Theta Saved</div>
                      <div className="font-mono text-sm font-bold text-emerald-700 dark:text-emerald-400">
                        {spreadResult.theta_decay_saved_pct}% (Net Θ {spreadResult.net_greeks.theta_daily})
                      </div>
                    </div>
                    <div className="rounded border border-[var(--border)] bg-[var(--surface-alt)] p-2">
                      <div className="text-[10px] text-[var(--muted-foreground)]">Breakeven</div>
                      <div className="font-mono text-sm font-bold">
                        {spreadResult.breakeven ?? "2-Sided"}
                      </div>
                    </div>
                  </div>

                  <div className="flex flex-wrap gap-2">
                    {spreadResult.legs.map((lg, idx) => (
                      <div
                        key={`${lg.action}-${lg.type}-${lg.strike}-${idx}`}
                        className="rounded border border-[var(--border)] bg-[var(--surface-alt)] px-2.5 py-1.5 font-mono text-[11px]"
                      >
                        <strong className={lg.action === "BUY" ? "text-emerald-600" : "text-red-500"}>
                          {lg.action}
                        </strong>{" "}
                        {lg.strike} {lg.type} @ ₹{lg.fair_price} · Δ {lg.delta} · Θ {lg.theta_daily}
                      </div>
                    ))}
                  </div>

                  <PayoffSvg curve={spreadResult.payoff_curve} spot={spreadResult.spot} />
                </div>
              )}
            </>
          )}
        </div>
      )}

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
