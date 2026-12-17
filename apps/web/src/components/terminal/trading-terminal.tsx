"use client";

import Link from "next/link";
import { useCallback, useEffect, useMemo, useRef, useState } from "react";
import {
  Activity,
  AlertTriangle,
  ArrowDownAZ,
  ArrowDownWideNarrow,
  ArrowUpDown,
  ArrowUpNarrowWide,
  Bell,
  BellRing,
  Bot,
  CheckCircle2,
  ChevronDown,
  Clock,
  FlaskConical,
  GitCompareArrows,
  Globe,
  KeyRound,
  Lock,
  LogOut,
  Maximize2,
  Minimize2,
  Moon,
  Newspaper,
  Power,
  Radar,
  Radio,
  RefreshCw,
  Scale,
  Search,
  ShieldAlert,
  ShieldCheck,
  SlidersHorizontal,
  Sparkles,
  Sun,
  TrendingDown,
  TrendingUp,
  Unlock,
  UserRound,
  Wallet,
} from "lucide-react";
import {
  CandlestickChart,
  type OscillatorId,
  type OverlayId,
} from "@/components/charts/candlestick-chart";
import { EquityChart } from "@/components/charts/equity-chart";
import { GuidedAdvisorPanel } from "@/components/terminal/guided-advisor-panel";
import { LiveBrokerModal } from "@/components/terminal/live-broker-modal";
import { PwaInstallButton } from "@/components/terminal/pwa-install-button";
import { QuantLabPanel } from "@/components/terminal/quant-lab-panel";
import { Badge } from "@/components/ui/badge";
import { Button } from "@/components/ui/button";
import { Card, CardContent, CardHeader, CardTitle } from "@/components/ui/card";
import {
  type AssetClass,
  type AuditLogRecord,
  type BacktestResponse,
  type BrokerStatus,
  type CountryOption,
  type DirectoryResponse,
  engineApi,
  type FxRatesSnapshot,
  generateIdempotencyKey,
  getEngineWsUrl,
  type HeldPositionAdvice,
  type IndicatorsResponse,
  type TwapOrderResponse,
  type Instrument,
  type JournalAnalyticsResponse,
  type MarketMoodInfo,
  type MarketScanResponse,
  type MarketSeriesResponse,
  type MarketSessionStatus,
  type OHLCVBar,
  type OrderRecord,
  type PortfolioResponse,
  type QuoteResponse,
  type ScannerOpportunity,
  type ScanStrategyId,
  type ShortTermPulseResponse,
  type TradeProposalResponse,
  type TradingControls,
} from "@/lib/api/engine";

const WATCHLIST_FILTERS: Array<{
  label: string;
  value: AssetClass | "all" | "nse" | "bse";
}> = [
    { label: "All", value: "all" },
    { label: "NSE India", value: "nse" },
    { label: "BSE India", value: "bse" },
    { label: "ETFs", value: "etf" },
    { label: "Forex", value: "forex" },
    { label: "Crypto", value: "crypto" },
    { label: "Futures", value: "future" },
    { label: "Options", value: "option" },
    { label: "Bonds", value: "bond" },
  ];

const OVERLAY_OPTIONS: Array<{ id: OverlayId; label: string; hint: string }> = [
  { id: "ema9", label: "EMA 9", hint: "Fast intraday trend" },
  { id: "ema20", label: "EMA 20", hint: "Short-term trend" },
  { id: "ema50", label: "EMA 50", hint: "Medium-term trend" },
  { id: "ema100", label: "EMA 100", hint: "Positional trend baseline" },
  { id: "ema200", label: "EMA 200", hint: "Institutional dynamic macro line" },
  { id: "sma20", label: "SMA 20 (Simple MA)", hint: "20-bar simple average baseline" },
  { id: "sma50", label: "SMA 50 (Golden/Death Cross)", hint: "50-bar medium-term SMA" },
  { id: "sma200", label: "SMA 200", hint: "Long-term institutional trend" },
  { id: "wma20", label: "WMA 20 (Weighted MA)", hint: "Recent-weighted moving average" },
  { id: "dema20", label: "DEMA 20 (Double EMA)", hint: "Reduced-lag responsive trend line" },
  { id: "tema20", label: "TEMA 20 (Triple EMA)", hint: "Ultra-low lag fast trend average" },
  { id: "hma20", label: "Hull MA (20)", hint: "Low-lag responsive trend curve" },
  { id: "alligator", label: "Williams Alligator (13/8/5)", hint: "Jaw, Teeth & Lips breakout wake-up" },
  { id: "envelope", label: "MA Envelope (20 ±2.5%)", hint: "Percentage support/resistance band" },
  { id: "supertrend", label: "Supertrend (10,3)", hint: "ATR trailing trend stop" },
  { id: "ut_bot", label: "UT Bot ATR Stop (10, 1.5x)", hint: "TradingView real-time ATR flip signal" },
  { id: "psar", label: "Parabolic SAR", hint: "Stop-and-reverse reversal dots" },
  { id: "vwap", label: "VWAP", hint: "Volume-weighted fair price" },
  { id: "bb", label: "Bollinger Bands (20,2)", hint: "Volatility upper/lower bands" },
  { id: "keltner", label: "Keltner Channels (20,1.5)", hint: "ATR volatility envelope" },
  { id: "ichimoku", label: "Ichimoku Cloud (9/26/52)", hint: "Tenkan, Kijun, Senkou Span A & B" },
  { id: "donchian", label: "Donchian Channel (20)", hint: "20-bar breakout high/low" },
  { id: "linreg", label: "Linear Regression (50, 2σ)", hint: "Statistical fair-value slope channel" },
  { id: "chandelier", label: "Chandelier Trailing Stop", hint: "22-bar 3xATR profit-lock trailing stop" },
  { id: "fib", label: "Fibonacci Retracement", hint: "38.2% / 50% / 61.8% golden zones" },
  { id: "levels", label: "Pivot Points Standard (P, S1/S2, R1/R2)", hint: "Classic floor & ceiling pivot zones" },
  { id: "camarilla", label: "Camarilla Pivots (H3/H4 & L3/L4)", hint: "Intraday reversal & breakout levels" },
  { id: "signals", label: "Buy / Sell Signals (▲▼)", hint: "Historical crossovers & flips" },
];

const OSCILLATOR_OPTIONS: Array<{ id: OscillatorId; label: string }> = [
  { id: "rsi14", label: "RSI (14) — Overbought / Oversold" },
  { id: "squeeze_mom", label: "Squeeze Momentum (LazyBear) — Breakout Predictor" },
  { id: "stoch_rsi", label: "Stoch RSI (14,14,3) — Precision Entry" },
  { id: "macd", label: "MACD (12, 26, 9) — Trend Momentum" },
  { id: "stoch", label: "Stochastic (14, 3) — %K / %D" },
  { id: "adx", label: "ADX (14) +DI / -DI — Trend Strength" },
  { id: "chop14", label: "Choppiness Index (14) — Trend vs Chop Filter" },
  { id: "aroon", label: "Aroon (25) — Early Trend Emergence" },
  { id: "vortex", label: "Vortex Indicator (14) — VI+ / VI- Thrust" },
  { id: "mom10", label: "Momentum (10) — Net Price Velocity" },
  { id: "roc12", label: "ROC (12) — Rate of Change %" },
  { id: "cci20", label: "CCI (20) — Commodity Channel Index" },
  { id: "willr14", label: "Williams %R (14)" },
  { id: "rvi10", label: "Relative Vigor Index (RVI 10)" },
  { id: "ao", label: "Awesome Oscillator (5/34)" },
  { id: "trix15", label: "TRIX (15) — Triple EMA Momentum" },
  { id: "uo", label: "Ultimate Oscillator (7/14/28)" },
  { id: "kst", label: "Know Sure Thing (KST) — Multi-Cycle Momentum" },
  { id: "coppock", label: "Coppock Curve — Long-Term Bottom Detector" },
  { id: "dpo20", label: "Detrended Price Oscillator (DPO 20)" },
  { id: "elder_ray", label: "Elder-Ray Index (Bull / Bear Power)" },
  { id: "mfi14", label: "MFI (14) — Money Flow Index" },
  { id: "cmf20", label: "CMF (20) — Chaikin Money Flow" },
  { id: "chaikin_osc", label: "Chaikin Oscillator (3/10 A/D)" },
  { id: "ad_line", label: "Accum/Dist Line — Institutional Flow" },
  { id: "obv", label: "OBV — On-Balance Volume" },
  { id: "vol_osc", label: "Volume Oscillator (5/10 %)" },
  { id: "eom14", label: "Ease of Movement (14)" },
  { id: "force13", label: "Elder Force Index (13)" },
  { id: "atr14", label: "ATR (14) — Average True Range" },
  { id: "hv20", label: "Historical Volatility (20) — Annualized %" },
  { id: "stddev20", label: "Standard Deviation (20)" },
  { id: "mass25", label: "Mass Index (25) — Reversal Bulge >27" },
  { id: "zscore20", label: "Price Z-Score (20) — ±2σ Stretch Detector" },
  { id: "none", label: "Hide Lower Oscillator" },
];

const DEFAULT_OVERLAYS: OverlayId[] = ["ema20", "ema50", "levels", "signals"];
const CONFLUENCE_4IN1_OVERLAYS: OverlayId[] = ["ema200", "supertrend", "levels", "signals"];

const WATCHLIST_SORT_OPTIONS = [
  { id: "default", label: "Market Cap (Default)", icon: ArrowUpDown },
  { id: "price_asc", label: "Price: Low to High", icon: ArrowUpNarrowWide },
  { id: "price_desc", label: "Price: High to Low", icon: ArrowDownWideNarrow },
  { id: "gainers", label: "Top Gainers (%)", icon: TrendingUp },
  { id: "losers", label: "Top Losers (%)", icon: TrendingDown },
  { id: "az", label: "Symbol: A to Z", icon: ArrowDownAZ },
] as const;

const SCANNER_SORT_OPTIONS = [
  { id: "score", label: "AI Score (Highest)", icon: Radar },
  { id: "price_asc", label: "Price: Low to High", icon: ArrowUpNarrowWide },
  { id: "price_desc", label: "Price: High to Low", icon: ArrowDownWideNarrow },
  { id: "rr", label: "Best Risk:Reward", icon: Scale },
  { id: "ml", label: "10Y ML Probability %", icon: TrendingUp },
] as const;

type WorkspaceTab = "ai" | "guided" | "scanner" | "quant_lab" | "indicators" | "backtest" | "portfolio" | "audit";

export function TradingTerminal() {
  const [theme, setTheme] = useState<"light" | "dark">("dark");
  const [countries, setCountries] = useState<CountryOption[]>([]);
  const [selectedCountry, setSelectedCountry] = useState<string>("IN");
  const [countryDropdownOpen, setCountryDropdownOpen] = useState(false);
  const countryMenuRef = useRef<HTMLDivElement | null>(null);

  const [instruments, setInstruments] = useState<Instrument[]>([]);
  const [directoryTotal, setDirectoryTotal] = useState<number>(0);
  const [directoryHasMore, setDirectoryHasMore] = useState<boolean>(false);
  const [countryMeta, setCountryMeta] = useState<{ total: number; hasMore: boolean }>({ total: 0, hasMore: false });
  const [loadingMore, setLoadingMore] = useState<boolean>(false);
  const [watchlistSort, setWatchlistSort] = useState<
    "default" | "price_asc" | "price_desc" | "gainers" | "losers" | "az"
  >("default");
  const [watchlistSortOpen, setWatchlistSortOpen] = useState(false);
  const watchlistSortRef = useRef<HTMLDivElement | null>(null);
  const [watchlistQuotes, setWatchlistQuotes] = useState<Record<string, QuoteResponse>>({});
  const [searchQuery, setSearchQuery] = useState("");
  const [searchResults, setSearchResults] = useState<Instrument[] | null>(null);
  const [searching, setSearching] = useState(false);

  const [assetFilter, setAssetFilter] = useState<AssetClass | "all" | "nse" | "bse">("all");
  const [assetClassInstruments, setAssetClassInstruments] = useState<
    Partial<Record<AssetClass | "nse" | "bse", Instrument[]>>
  >({});
  const [loadingAssetTab, setLoadingAssetTab] = useState(false);
  const [selectedSymbol, setSelectedSymbol] = useState<string>("NSE:RELIANCE");
  const [selectedInstrumentMeta, setSelectedInstrumentMeta] = useState<Instrument | null>(null);
  const [timeframe, setTimeframe] = useState<string>("1d");
  const [chartFullscreen, setChartFullscreen] = useState(false);

  // Unified Indicators Selection Menu state
  const [indicatorsMenuOpen, setIndicatorsMenuOpen] = useState(false);
  const [indicatorSearch, setIndicatorSearch] = useState("");
  const menuRef = useRef<HTMLDivElement | null>(null);
  const [activeOverlays, setActiveOverlays] = useState<OverlayId[]>(DEFAULT_OVERLAYS);
  const [activeOscillator, setActiveOscillator] = useState<OscillatorId>("rsi14");
  const [confluence4Only, setConfluence4Only] = useState<boolean>(false);
  const [c4Config, setC4Config] = useState({
    ema_len: 200,
    st_period: 10,
    st_mult: 3.0,
    rsi_buy: 55,
    rsi_sell: 45,
  });
  const c4ConfigRef = useRef(c4Config);
  c4ConfigRef.current = c4Config;
  const [c4SettingsOpen, setC4SettingsOpen] = useState(false);
  const [pineCopied, setPineCopied] = useState(false);
  const [regimeGate, setRegimeGate] = useState(false);
  const regimeGateRef = useRef(regimeGate);
  regimeGateRef.current = regimeGate;
  const [sizingMode, setSizingMode] = useState<"risk_budget" | "half_kelly">("risk_budget");
  const sizingModeRef = useRef(sizingMode);
  sizingModeRef.current = sizingMode;
  const [fnoFocus, setFnoFocus] = useState<{ symbol: string; nonce: number } | null>(null);

  const [quote, setQuote] = useState<QuoteResponse | null>(null);
  const [series, setSeries] = useState<MarketSeriesResponse | null>(null);
  const [marketSession, setMarketSession] = useState<MarketSessionStatus | null>(null);
  const [marketMood, setMarketMood] = useState<MarketMoodInfo | null>(null);
  const [shortTermPulse, setShortTermPulse] = useState<ShortTermPulseResponse | null>(null);
  const [loadingShortTerm, setLoadingShortTerm] = useState(false);
  const [fxRates, setFxRates] = useState<FxRatesSnapshot | null>(null);
  const [uiMode, setUiMode] = useState<"pro" | "beginner">("pro");
  const [proTicketExpanded, setProTicketExpanded] = useState<boolean>(false);
  const [portfolioAdvice, setPortfolioAdvice] = useState<HeldPositionAdvice[]>([]);
  const [priceAlerts, setPriceAlerts] = useState<
    Array<{ id: string; symbol: string; target: number; direction: "above" | "below"; triggered: boolean }>
  >([]);
  const [alertPriceInput, setAlertPriceInput] = useState<string>("");
  const [triggeredAlertBanner, setTriggeredAlertBanner] = useState<string | null>(null);
  const [nowMs, setNowMs] = useState<number>(() => Date.now());
  const serverOffsetRef = useRef<number>(0);
  const [clockSource, setClockSource] = useState<string>("syncing");
  const seriesBarsRef = useRef<OHLCVBar[]>([]);
  const [liveBar, setLiveBar] = useState<OHLCVBar | null>(null);
  const [streamStatus, setStreamStatus] = useState<"live_ws" | "polling" | "offline">("offline");
  const [indicators, setIndicators] = useState<IndicatorsResponse | null>(null);
  const [controls, setControls] = useState<TradingControls | null>(null);
  const [portfolio, setPortfolio] = useState<PortfolioResponse | null>(null);
  const [journalAnalytics, setJournalAnalytics] = useState<JournalAnalyticsResponse | null>(null);
  const [orders, setOrders] = useState<OrderRecord[]>([]);
  const [auditLogs, setAuditLogs] = useState<AuditLogRecord[]>([]);

  const [activeTab, setActiveTab] = useState<WorkspaceTab>("ai");
  const [horizon, setHorizon] = useState<"intraday" | "swing" | "long_term">("swing");
  const [proposal, setProposal] = useState<TradeProposalResponse | null>(null);
  const [newsData, setNewsData] = useState<{
    overall_sentiment: string;
    sentiment_score: number;
    articles: Array<{ title: string; link: string; sentiment: string }>;
  } | null>(null);
  const [fundamentals, setFundamentals] = useState<Record<string, unknown> | null>(null);
  const [statHint, setStatHint] = useState<{ label: string; text: string } | null>(null);

  const [strategyName, setStrategyName] = useState("ema_crossover");
  const [backtestLookback, setBacktestLookback] = useState<"6m" | "1y" | "3y" | "5y" | "10y">("1y");
  const [backtestCapital, setBacktestCapital] = useState<number>(100000);
  const [backtestSlPct, setBacktestSlPct] = useState<number>(0);
  const [backtestTpPct, setBacktestTpPct] = useState<number>(0);
  const [backtestFeeBps, setBacktestFeeBps] = useState<number>(5);
  const [backtestResult, setBacktestResult] = useState<BacktestResponse | null>(null);
  const [scanStrategy, setScanStrategy] = useState<ScanStrategyId>("all");
  const [scanSort, setScanSort] = useState<"score" | "price_asc" | "price_desc" | "rr" | "ml">("score");
  const [scanSortOpen, setScanSortOpen] = useState(false);
  const scanSortRef = useRef<HTMLDivElement | null>(null);
  const [scanResult, setScanResult] = useState<MarketScanResponse | null>(null);
  const [loadingScan, setLoadingScan] = useState(false);

  // Order Ticket state (Paper mode default; Live via Broker Gateway + HMAC Approval)
  const [executionMode, setExecutionMode] = useState<"paper" | "live">("paper");
  const [brokerStatus, setBrokerStatus] = useState<BrokerStatus | null>(null);
  const [liveSymbolHeldQty, setLiveSymbolHeldQty] = useState<number | null>(null);
  const [liveBrokerModalOpen, setLiveBrokerModalOpen] = useState(false);
  const [side, setSide] = useState<"BUY" | "SELL">("BUY");
  const [orderType, setOrderType] = useState<"MARKET" | "LIMIT">("MARKET");
  const [quantity, setQuantity] = useState<string>("1");
  const [beginnerBudgetInput, setBeginnerBudgetInput] = useState<string>("15000");
  const [limitPrice, setLimitPrice] = useState<string>("");
  const [stopLossInput, setStopLossInput] = useState<string>("");
  const [takeProfitInput, setTakeProfitInput] = useState<string>("");
  const [adjustingLimits, setAdjustingLimits] = useState(false);
  const [idempotencyKey, setIdempotencyKey] = useState<string>(() =>
    generateIdempotencyKey("idem")
  );
  const [confirmOpen, setConfirmOpen] = useState(false);
  const [submittingOrder, setSubmittingOrder] = useState(false);
  const [confirmReset, setConfirmReset] = useState(false);
  const [lastOrderResult, setLastOrderResult] = useState<OrderRecord | null>(null);
  const [twapEnabled, setTwapEnabled] = useState(false);
  const [twapSlices, setTwapSlices] = useState<number>(4);
  const [twapDuration, setTwapDuration] = useState<number>(30);
  const [twapResult, setTwapResult] = useState<TwapOrderResponse | null>(null);

  const [loadingMarket, setLoadingMarket] = useState(false);
  const [loadingAi, setLoadingAi] = useState(false);
  const [loadingBacktest, setLoadingBacktest] = useState(false);
  const [engineError, setEngineError] = useState<string | null>(null);
  const [legalModalOpen, setLegalModalOpen] = useState(false);

  useEffect(() => {
    try {
      const saved = window.localStorage.getItem("pretell_theme");
      if (saved === "light" || saved === "dark") {
        setTheme(saved);
      }
    } catch {
      // ignore storage error
    }
  }, []);

  useEffect(() => {
    try {
      window.localStorage.setItem("pretell_theme", theme);
    } catch {
      // ignore storage error
    }
    const root = document.documentElement;
    if (theme === "dark") {
      root.classList.add("dark");
      root.classList.remove("light");
      root.style.colorScheme = "dark";
      root.style.setProperty("--background", "#11161f");
      root.style.setProperty("--foreground", "#e6edf5");
      root.style.setProperty("--card", "#1a212e");
      root.style.setProperty("--card-foreground", "#e6edf5");
      root.style.setProperty("--surface-alt", "#161c27");
      root.style.setProperty("--border", "#2e3a4f");
      root.style.setProperty("--muted", "#222b3b");
      root.style.setProperty("--muted-foreground", "#9fb0c7");
      document.body.style.backgroundColor = "#11161f";
      document.body.style.color = "#e6edf5";
    } else {
      root.classList.remove("dark");
      root.classList.add("light");
      root.style.colorScheme = "only light";
      root.style.setProperty("--background", "#f8fafc");
      root.style.setProperty("--foreground", "#0f172a");
      root.style.setProperty("--card", "#ffffff");
      root.style.setProperty("--card-foreground", "#0f172a");
      root.style.setProperty("--surface-alt", "#f1f5f9");
      root.style.setProperty("--border", "#e2e8f0");
      root.style.setProperty("--muted", "#f1f5f9");
      root.style.setProperty("--muted-foreground", "#475569");
      document.body.style.backgroundColor = "#f8fafc";
      document.body.style.color = "#0f172a";
    }
  }, [theme]);

  useEffect(() => {
    const onDocClick = (e: MouseEvent) => {
      if (menuRef.current && !menuRef.current.contains(e.target as Node)) {
        setIndicatorsMenuOpen(false);
      }
      if (countryMenuRef.current && !countryMenuRef.current.contains(e.target as Node)) {
        setCountryDropdownOpen(false);
      }
      if (watchlistSortRef.current && !watchlistSortRef.current.contains(e.target as Node)) {
        setWatchlistSortOpen(false);
      }
      if (scanSortRef.current && !scanSortRef.current.contains(e.target as Node)) {
        setScanSortOpen(false);
      }
    };
    document.addEventListener("mousedown", onDocClick);
    return () => document.removeEventListener("mousedown", onDocClick);
  }, []);

  const activeInstrument = useMemo(() => {
    if (selectedInstrumentMeta?.canonical_symbol === selectedSymbol) {
      return selectedInstrumentMeta;
    }
    const found = instruments.find((i) => i.canonical_symbol === selectedSymbol);
    if (found) return found;
    for (const list of Object.values(assetClassInstruments)) {
      const hit = list?.find((i) => i.canonical_symbol === selectedSymbol);
      if (hit) return hit;
    }
    return null;
  }, [instruments, assetClassInstruments, selectedInstrumentMeta, selectedSymbol]);

  const watchlistBase = useMemo(() => {
    if (searchResults !== null) {
      return searchResults;
    }
    if (assetFilter === "all") {
      return instruments;
    }
    if (assetFilter === "nse") {
      const fromTab = assetClassInstruments.nse || [];
      const fromCountry = instruments.filter((i) => i.exchange === "NSE");
      return fromTab.length >= fromCountry.length ? fromTab : fromCountry;
    }
    if (assetFilter === "bse") {
      const fromTab = assetClassInstruments.bse || [];
      const fromCountry = instruments.filter((i) => i.exchange === "BSE");
      return fromTab.length >= fromCountry.length ? fromTab : fromCountry;
    }
    const fromCountry = instruments.filter((i) => i.asset_class === assetFilter);
    const fromCatalog = assetClassInstruments[assetFilter] || [];
    const seen = new Set<string>();
    const merged: Instrument[] = [];
    for (const item of [...fromCountry, ...fromCatalog]) {
      if (!seen.has(item.canonical_symbol)) {
        seen.add(item.canonical_symbol);
        merged.push(item);
      }
    }
    return merged;
  }, [instruments, assetClassInstruments, assetFilter, searchResults]);

  const displayedWatchlist = useMemo(() => {
    const base = watchlistBase;
    if (watchlistSort === "az") {
      return [...base].sort((a, b) => a.canonical_symbol.localeCompare(b.canonical_symbol));
    }
    if (watchlistSort === "price_asc") {
      return [...base].sort((a, b) => {
        const pa = watchlistQuotes[a.canonical_symbol]?.price ?? Number.POSITIVE_INFINITY;
        const pb = watchlistQuotes[b.canonical_symbol]?.price ?? Number.POSITIVE_INFINITY;
        return pa - pb;
      });
    }
    if (watchlistSort === "price_desc") {
      return [...base].sort((a, b) => {
        const pa = watchlistQuotes[a.canonical_symbol]?.price ?? -1;
        const pb = watchlistQuotes[b.canonical_symbol]?.price ?? -1;
        return pb - pa;
      });
    }
    if (watchlistSort === "gainers") {
      return [...base].sort((a, b) => {
        const qa = watchlistQuotes[a.canonical_symbol]?.change_pct ?? -9999;
        const qb = watchlistQuotes[b.canonical_symbol]?.change_pct ?? -9999;
        return qb - qa;
      });
    }
    if (watchlistSort === "losers") {
      return [...base].sort((a, b) => {
        const qa = watchlistQuotes[a.canonical_symbol]?.change_pct ?? 9999;
        const qb = watchlistQuotes[b.canonical_symbol]?.change_pct ?? 9999;
        return qa - qb;
      });
    }
    return base;
  }, [watchlistBase, watchlistSort, watchlistQuotes]);

  const refreshAccountState = useCallback(async () => {
    try {
      const [ctrl, port, ords, logs, adv, bStatus, jAnalytics] = await Promise.all([
        engineApi.getControls(),
        engineApi.getPortfolio(),
        engineApi.listOrders(),
        engineApi.getAuditLogs(),
        engineApi.getPortfolioAdvisor().catch(() => null),
        engineApi.getBrokerStatus().catch(() => null),
        engineApi.getJournalAnalytics().catch(() => null),
      ]);
      setControls(ctrl);
      setPortfolio(port);
      setOrders(ords);
      setAuditLogs(logs);
      if (adv?.positions) setPortfolioAdvice(adv.positions);
      setBrokerStatus(bStatus);
      if (jAnalytics) setJournalAnalytics(jAnalytics);
      if (
        !bStatus?.live_trading_enabled ||
        !bStatus?.connected ||
        ctrl.paper_mode_only ||
        !ctrl.live_trading_unlocked
      ) {
        setExecutionMode((prev) => (prev === "live" ? "paper" : prev));
      }
    } catch {
      // handled on market fetch
    }
  }, []);

  useEffect(() => {
    if (executionMode !== "live" || !brokerStatus?.connected) {
      setLiveSymbolHeldQty(null);
      return;
    }
    let cancelled = false;
    engineApi
      .getLiveSymbolHolding(selectedSymbol)
      .then((res) => {
        if (!cancelled) setLiveSymbolHeldQty(res.quantity);
      })
      .catch(() => {
        if (!cancelled) setLiveSymbolHeldQty(null);
      });
    return () => {
      cancelled = true;
    };
  }, [executionMode, brokerStatus?.connected, selectedSymbol]);

  const loadMarketAndVerdict = useCallback(
    async (
      symbol: string,
      tf: string,
      h: "intraday" | "swing" | "long_term",
      forceRefresh = false
    ) => {
      setLoadingMarket(true);
      setLoadingAi(true);
      setLoadingShortTerm(true);
      setEngineError(null);
      setLiveBar(null);

      // Instant 0ms SWR hydration from last cached snapshot while live data fetches
      if (!forceRefresh && typeof window !== "undefined") {
        try {
          const swrRaw = window.localStorage.getItem(`pretell_swr_chart_${symbol}_${tf}`);
          if (swrRaw) {
            const swr = JSON.parse(swrRaw) as {
              quote?: QuoteResponse;
              series?: MarketSeriesResponse;
              indicators?: IndicatorsResponse;
            };
            if (swr.quote) setQuote(swr.quote);
            if (swr.series?.bars?.length) {
              setSeries(swr.series);
              seriesBarsRef.current = swr.series.bars;
              setLoadingMarket(false);
            }
            if (swr.indicators) setIndicators(swr.indicators);
          }
        } catch {
          // ignore localStorage parse error
        }
      }

      try {
        // Fast-paint phase: render Quote + Chart + Indicators immediately without waiting for AI/News
        const sessPromise = engineApi.getMarketSession(symbol).catch(() => null);
        const stPromise = engineApi.getShortTermAnalysis(symbol, forceRefresh).catch(() => null);

        const [q, s, ind] = await Promise.all([
          engineApi.getQuote(symbol, forceRefresh),
          engineApi.getOhlcv(symbol, tf, 180, forceRefresh),
          engineApi.getIndicators(
            symbol,
            tf,
            {
              ...c4ConfigRef.current,
              regime_gate: regimeGateRef.current,
            },
            forceRefresh
          ),
        ]);
        setQuote(q);
        setSeries(s);
        seriesBarsRef.current = s.bars || [];
        setIndicators(ind);
        setLoadingMarket(false);
        if (q.price !== null) setLimitPrice(String(q.price));

        if (typeof window !== "undefined" && s.bars?.length) {
          try {
            window.localStorage.setItem(
              `pretell_swr_chart_${symbol}_${tf}`,
              JSON.stringify({ quote: q, series: s, indicators: ind })
            );
          } catch {
            // ignore storage quota errors
          }
        }

        const [sess, stPulse] = await Promise.all([sessPromise, stPromise]);
        if (stPulse) setShortTermPulse(stPulse);
        setLoadingShortTerm(false);
        if (sess) {
          setMarketSession(sess);
          if (typeof sess.utc_epoch_ms === "number" && sess.utc_epoch_ms > 0) {
            serverOffsetRef.current = sess.utc_epoch_ms - Date.now();
            setNowMs(Date.now() + serverOffsetRef.current);
            if (sess.clock_source) setClockSource(sess.clock_source);
          }
        }

        // Automatically compute real-time AI BUY / SELL / HOLD verdict when bars exist
        if (s.bars && s.bars.length >= 15) {
          const [propRes, newsRes, fundRes] = await Promise.allSettled([
            engineApi.proposeTrade(symbol, h, tf, {
              sizing_mode: sizingModeRef.current,
              regime_gate: regimeGateRef.current,
              refresh: forceRefresh,
            }),
            engineApi.getNews(symbol),
            engineApi.getFundamentals(symbol),
          ]);
          if (propRes.status === "fulfilled") {
            const prop = propRes.value;
            setProposal(prop);
            if (prop.market_session) setMarketSession(prop.market_session);
            if (prop.market_mood) setMarketMood(prop.market_mood);
            if (prop.short_term_pulse) setShortTermPulse(prop.short_term_pulse);
          } else {
            setProposal(null);
          }
          if (newsRes.status === "fulfilled") {
            setNewsData(newsRes.value);
          }
          if (fundRes.status === "fulfilled") {
            setFundamentals(fundRes.value.metrics || {});
          }
        } else {
          setProposal(null);
          try {
            const fund = await engineApi.getFundamentals(symbol);
            setFundamentals(fund.metrics || {});
          } catch {
            // keep existing fundamentals fallback
          }
        }
      } catch (err) {
        setEngineError(
          err instanceof Error ? err.message : "Failed to connect to Pretell Engine"
        );
        setQuote(null);
        setSeries(null);
        setIndicators(null);
        setProposal(null);
      } finally {
        setLoadingMarket(false);
        setLoadingAi(false);
        setLoadingShortTerm(false);
      }
    },
    []
  );

  useEffect(() => {
    engineApi
      .listCountries()
      .then((cList) => setCountries(cList))
      .catch(() => { });
    engineApi
      .getFxRates()
      .then((fx) => setFxRates(fx))
      .catch(() => { });
    refreshAccountState();
    const fxTimer = setInterval(() => {
      engineApi
        .getFxRates()
        .then((fx) => setFxRates(fx))
        .catch(() => { });
    }, 300000);
    return () => clearInterval(fxTimer);
  }, [refreshAccountState]);

  useEffect(() => {
    let cancelled = false;
    let retryTimer: ReturnType<typeof setTimeout> | null = null;

    engineApi
      .getMarketMood(selectedCountry)
      .then((m) => {
        if (!cancelled) setMarketMood(m);
      })
      .catch(() => { });

    // Instant 0ms watchlist SWR hydration while fresh directory loads in background
    if (typeof window !== "undefined") {
      try {
        const swrDirRaw = window.localStorage.getItem(`pretell_swr_dir_${selectedCountry}`);
        if (swrDirRaw) {
          const swrDir = JSON.parse(swrDirRaw) as DirectoryResponse;
          if (swrDir.instruments?.length) {
            setInstruments(swrDir.instruments);
            setDirectoryTotal(swrDir.total);
            setDirectoryHasMore(swrDir.has_more);
            setCountryMeta({ total: swrDir.total, hasMore: swrDir.has_more });
            if (swrDir.initial_quotes?.length) {
              setWatchlistQuotes((prev) => {
                const next = { ...prev };
                for (const q of swrDir.initial_quotes) {
                  next[q.canonical_symbol] = q;
                }
                return next;
              });
            }
          }
        }
      } catch {
        // ignore localStorage error
      }
    }

    const fetchDir = async (attempt = 0) => {
      try {
        const dir = await engineApi.getCountryDirectory(selectedCountry, 0, 100);
        if (cancelled) return;
        setInstruments(dir.instruments);
        setDirectoryTotal(dir.total);
        setDirectoryHasMore(dir.has_more);
        setCountryMeta({ total: dir.total, hasMore: dir.has_more });
        if (typeof window !== "undefined" && dir.instruments?.length) {
          try {
            window.localStorage.setItem(`pretell_swr_dir_${selectedCountry}`, JSON.stringify(dir));
          } catch {
            // ignore storage quota errors
          }
        }
        if (dir.initial_quotes?.length) {
          setWatchlistQuotes((prev) => {
            const next = { ...prev };
            for (const q of dir.initial_quotes) {
              next[q.canonical_symbol] = q;
            }
            return next;
          });
        }
        if (
          dir.instruments.length > 0 &&
          !dir.instruments.some((i) => i.canonical_symbol === selectedSymbol)
        ) {
          setSelectedSymbol(dir.instruments[0].canonical_symbol);
          setSelectedInstrumentMeta(dir.instruments[0]);
        }
        // Auto-retry once if transient startup fallback returned tiny baseline
        if (dir.source === "catalog_baseline" && attempt === 0 && selectedCountry !== "MACRO") {
          retryTimer = setTimeout(() => {
            if (!cancelled) void fetchDir(1);
          }, 1800);
        }
      } catch (err) {
        if (!cancelled) {
          setEngineError(
            err instanceof Error ? err.message : "Engine API unreachable at port 8000"
          );
        }
      }
    };

    void fetchDir(0);
    return () => {
      cancelled = true;
      if (retryTimer) clearTimeout(retryTimer);
    };
  }, [selectedCountry]);

  const handleLoadMoreCompanies = async () => {
    if (loadingMore || !directoryHasMore) return;
    setLoadingMore(true);
    try {
      const targetTab: "nse" | "bse" | null =
        assetFilter === "nse" ? "nse" : assetFilter === "bse" ? "bse" : null;
      const useExch = targetTab ? targetTab.toUpperCase() : undefined;
      const offsetNow = targetTab
        ? (assetClassInstruments[targetTab]?.length ?? 0)
        : instruments.length;
      const dir = await engineApi.getCountryDirectory(
        useExch ? "IN" : selectedCountry,
        offsetNow,
        250,
        useExch
      );
      if (targetTab) {
        setAssetClassInstruments((prev) => {
          const existing = prev[targetTab] || [];
          const seen = new Set(existing.map((i) => i.canonical_symbol));
          const merged = [...existing];
          for (const item of dir.instruments) {
            if (!seen.has(item.canonical_symbol)) {
              merged.push(item);
              seen.add(item.canonical_symbol);
            }
          }
          return { ...prev, [targetTab]: merged };
        });
      } else {
        setInstruments((prev) => {
          const seen = new Set(prev.map((i) => i.canonical_symbol));
          const merged = [...prev];
          for (const item of dir.instruments) {
            if (!seen.has(item.canonical_symbol)) {
              merged.push(item);
              seen.add(item.canonical_symbol);
            }
          }
          return merged;
        });
      }
      setDirectoryTotal(dir.total);
      setDirectoryHasMore(dir.has_more);
      if (!useExch) {
        setCountryMeta({ total: dir.total, hasMore: dir.has_more });
      }
      if (dir.initial_quotes?.length) {
        setWatchlistQuotes((prev) => {
          const next = { ...prev };
          for (const q of dir.initial_quotes) {
            next[q.canonical_symbol] = q;
          }
          return next;
        });
      }
    } catch {
      // ignore transient error
    } finally {
      setLoadingMore(false);
    }
  };

  useEffect(() => {
    loadMarketAndVerdict(selectedSymbol, timeframe, horizon);
    setBacktestResult(null);
  }, [selectedSymbol, timeframe, horizon, loadMarketAndVerdict]);

  // Populate ETFs, Forex, Crypto, Futures, Options, Bonds & NSE/BSE from global catalog whenever selected
  useEffect(() => {
    if (assetFilter === "all") {
      setDirectoryTotal(countryMeta.total || instruments.length);
      setDirectoryHasMore(countryMeta.hasMore);
      return;
    }
    let cancelled = false;
    setLoadingAssetTab(true);

    const loadAssetTab = async () => {
      try {
        if (assetFilter === "crypto") {
          const [dir, baseCrypto] = await Promise.all([
            engineApi.getCountryDirectory("CRYPTO", 0, 200).catch(() => null),
            engineApi.listCatalog("crypto"),
          ]);
          if (cancelled) return;
          const seen = new Set<string>();
          const merged: Instrument[] = [];
          for (const item of [...baseCrypto, ...(dir?.instruments || [])]) {
            if (!seen.has(item.canonical_symbol)) {
              seen.add(item.canonical_symbol);
              merged.push(item);
            }
          }
          setAssetClassInstruments((prev) => ({ ...prev, crypto: merged }));
          if (dir) {
            setDirectoryTotal(Math.max(dir.total, merged.length));
            setDirectoryHasMore(dir.has_more);
          }
        } else if (assetFilter === "nse" || assetFilter === "bse") {
          const targetExch = assetFilter.toUpperCase();
          const dir = await engineApi.getCountryDirectory("IN", 0, 250, targetExch);
          if (cancelled) return;
          setAssetClassInstruments((prev) => ({
            ...prev,
            [assetFilter]: dir.instruments,
          }));
          setDirectoryTotal(dir.total);
          setDirectoryHasMore(dir.has_more);
          if (dir.initial_quotes?.length) {
            setWatchlistQuotes((prev) => {
              const next = { ...prev };
              for (const q of dir.initial_quotes) {
                next[q.canonical_symbol] = q;
              }
              return next;
            });
          }
        } else {
          const items = await engineApi.listCatalog(assetFilter);
          if (cancelled) return;
          setAssetClassInstruments((prev) => ({ ...prev, [assetFilter]: items }));
        }
      } catch {
        // ignore transient fetch error
      } finally {
        if (!cancelled) setLoadingAssetTab(false);
      }
    };

    void loadAssetTab();
    return () => {
      cancelled = true;
    };
  }, [assetFilter, countryMeta.total, countryMeta.hasMore, instruments.length]);

  const latestBatchSymbolsRef = useRef<string[]>([]);
  latestBatchSymbolsRef.current = displayedWatchlist.slice(0, 40).map((i) => i.canonical_symbol);

  // Real-time batch quotes refresh for visible companies (Spark-batched on backend, 20s interval)
  useEffect(() => {
    const initialSymbols = latestBatchSymbolsRef.current;
    if (initialSymbols.length === 0) return;
    let cancelled = false;

    const fetchBatch = async () => {
      const symbols = latestBatchSymbolsRef.current;
      if (symbols.length === 0) return;
      try {
        const quotes = await engineApi.getBatchQuotes(symbols);
        if (cancelled) return;
        setWatchlistQuotes((prev) => {
          const next = { ...prev };
          for (const q of quotes) {
            next[q.canonical_symbol] = q;
          }
          return next;
        });
      } catch {
        // ignore transient batch error
      }
    };

    void fetchBatch();
    const timer = setInterval(() => void fetchBatch(), 20000);
    return () => {
      cancelled = true;
      clearInterval(timer);
    };
  }, [watchlistBase, watchlistSort]);

  // Real-time 1s Live Clock anchored to verified atomic/network UTC server time
  useEffect(() => {
    const syncTime = async () => {
      try {
        const t = await engineApi.getServerTime();
        if (t?.utc_epoch_ms) {
          serverOffsetRef.current = t.utc_epoch_ms - Date.now();
          setNowMs(Date.now() + serverOffsetRef.current);
          setClockSource(t.clock_source || "server_utc");
        }
      } catch {
        // retain current offset on transient network blip
      }
    };
    void syncTime();
    const resyncTimer = setInterval(() => void syncTime(), 120000);
    const clockTimer = setInterval(
      () => setNowMs(Date.now() + serverOffsetRef.current),
      1000
    );
    return () => {
      clearInterval(resyncTimer);
      clearInterval(clockTimer);
    };
  }, []);

  // Real-time auto-refresh: 15s live quote + session; 30s live bars/indicators/mood while market is open
  useEffect(() => {
    const refreshLiveQuote = async () => {
      try {
        const [q, sess] = await Promise.all([
          engineApi.getQuote(selectedSymbol, marketSession?.is_open !== false),
          engineApi.getMarketSession(selectedSymbol).catch(() => null),
        ]);
        if (q && q.price !== null) {
          setQuote(q);
          const px = Number(q.price);
          const barsArr = seriesBarsRef.current;
          if (barsArr.length > 0 && Number.isFinite(px) && px > 0) {
            const tfSecMap: Record<string, number> = {
              "1m": 60,
              "5m": 300,
              "15m": 900,
              "1h": 3600,
              "4h": 14400,
              "1d": 86400,
              "1wk": 604800,
            };
            const tfSec = tfSecMap[timeframe] ?? 86400;
            const nowSec = Math.floor(Date.now() / 1000);
            const bucketTime = Math.floor(nowSec / tfSec) * tfSec;
            const last = barsArr[barsArr.length - 1];
            const isIntraday = timeframe === "5m" || timeframe === "15m" || timeframe === "1h" || timeframe === "4h";
            if (isIntraday && bucketTime > last.time) {
              setLiveBar({
                time: bucketTime,
                open: px,
                high: px,
                low: px,
                close: px,
                volume: typeof q.volume === "number" && q.volume > 0 ? q.volume : last.volume,
              });
            } else {
              setLiveBar({
                time: last.time,
                open: last.open,
                high: Math.max(last.high, px),
                low: Math.min(last.low, px),
                close: px,
                volume: typeof q.volume === "number" && q.volume > 0 ? q.volume : last.volume,
              });
            }
          }
        }
        if (sess) {
          setMarketSession(sess);
          if (typeof sess.utc_epoch_ms === "number" && sess.utc_epoch_ms > 0) {
            serverOffsetRef.current = sess.utc_epoch_ms - Date.now();
          }
          if (sess.clock_source) setClockSource(sess.clock_source);
        }
      } catch {
        // ignore transient refresh failure
      }
    };

    const refreshLiveBarsAndIndicators = async () => {
      if (marketSession && marketSession.is_open === false) return;
      try {
        const [s, ind, mood, stPulse] = await Promise.all([
          engineApi.getOhlcv(selectedSymbol, timeframe, 180, true),
          engineApi.getIndicators(
            selectedSymbol,
            timeframe,
            {
              ...c4ConfigRef.current,
              regime_gate: regimeGateRef.current,
            },
            true
          ),
          engineApi.getMarketMood(selectedCountry, true).catch(() => null),
          engineApi.getShortTermAnalysis(selectedSymbol, true).catch(() => null),
        ]);
        if (s.bars && s.bars.length > 0) {
          setSeries(s);
          seriesBarsRef.current = s.bars;
        }
        if (ind.available) setIndicators(ind);
        if (mood) setMarketMood(mood);
        if (stPulse) setShortTermPulse(stPulse);
      } catch {
        // ignore transient background refresh failure
      }
    };

    const isIntradayTf = timeframe === "5m" || timeframe === "15m";
    const quoteTimer = setInterval(() => void refreshLiveQuote(), isIntradayTf ? 5000 : 10000);
    const barsTimer = setInterval(() => void refreshLiveBarsAndIndicators(), isIntradayTf ? 15000 : 25000);
    return () => {
      clearInterval(quoteTimer);
      clearInterval(barsTimer);
    };
  }, [selectedSymbol, timeframe, selectedCountry, marketSession?.is_open]);

  useEffect(() => {
    if (!chartFullscreen) return;
    const onKeyDown = (e: KeyboardEvent) => {
      if (e.key === "Escape") setChartFullscreen(false);
    };
    window.addEventListener("keydown", onKeyDown);
    return () => window.removeEventListener("keydown", onKeyDown);
  }, [chartFullscreen]);

  // Evaluate real-time price alerts whenever live quote ticks arrive
  useEffect(() => {
    const px = quote?.price;
    if (px == null || !Number.isFinite(px) || priceAlerts.length === 0) return;
    let hitMsg: string | null = null;
    setPriceAlerts((prev) =>
      prev.map((a) => {
        if (a.triggered || a.symbol !== selectedSymbol) return a;
        const hit = (a.direction === "above" && px >= a.target) || (a.direction === "below" && px <= a.target);
        if (!hit) return a;
        hitMsg = `ALERT TRIGGERED: ${a.symbol} crossed ${a.direction} ${a.target.toLocaleString()} (Live: ${px.toLocaleString()})`;
        return { ...a, triggered: true };
      })
    );
    if (hitMsg) {
      setTriggeredAlertBanner(hitMsg);
      try {
        if (typeof window !== "undefined" && "AudioContext" in window) {
          const ctx = new window.AudioContext();
          const osc = ctx.createOscillator();
          osc.type = "sine";
          osc.frequency.value = 880;
          osc.connect(ctx.destination);
          osc.start();
          osc.stop(ctx.currentTime + 0.16);
        }
      } catch {
        // ignore audio autoplay restriction
      }
    }
  }, [quote?.price, selectedSymbol, priceAlerts.length]);

  const handleAddPriceAlert = () => {
    const target = Number(alertPriceInput);
    const cur = quote?.price;
    if (!Number.isFinite(target) || target <= 0) return;
    const dir: "above" | "below" = cur != null && target < cur ? "below" : "above";
    setPriceAlerts((prev) => [
      { id: `${Date.now()}`, symbol: selectedSymbol, target, direction: dir, triggered: false },
      ...prev.slice(0, 9),
    ]);
    setAlertPriceInput("");
  };

  // Real-time 15s mark-to-market portfolio & resting limit / SL / TP bracket evaluation
  useEffect(() => {
    const timer = setInterval(() => {
      void refreshAccountState();
    }, 15000);
    return () => clearInterval(timer);
  }, [refreshAccountState]);

  // Debounced live search across ALL companies in selected country (or global)
  useEffect(() => {
    const q = searchQuery.trim();
    if (!q) {
      setSearchResults(null);
      return;
    }
    const timer = setTimeout(async () => {
      setSearching(true);
      try {
        const res = await engineApi.searchInstruments(q, selectedCountry);
        setSearchResults(res);
      } catch {
        // ignore transient search error
      } finally {
        setSearching(false);
      }
    }, 300);
    return () => clearTimeout(timer);
  }, [searchQuery, selectedCountry]);

  // Real-time WebSocket subscription
  useEffect(() => {
    let ws: WebSocket | null = null;
    try {
      ws = new WebSocket(getEngineWsUrl(selectedSymbol, timeframe));
      ws.onmessage = (event) => {
        try {
          const msg = JSON.parse(event.data);
          if (msg.type === "tick") {
            setStreamStatus("live_ws");
            if (msg.bar) setLiveBar(msg.bar as OHLCVBar);
            setQuote((prev) =>
              prev
                ? {
                  ...prev,
                  price: msg.price ?? prev.price,
                  is_delayed: false,
                  status: "ok",
                  source: msg.source || "binance_ws",
                  as_of: msg.as_of || prev.as_of,
                }
                : prev
            );
          } else if (msg.type === "quote") {
            setStreamStatus("polling");
            if (msg.price !== null && msg.price !== undefined) {
              const px = Number(msg.price);
              const barsArr = seriesBarsRef.current;
              if (barsArr.length > 0 && Number.isFinite(px) && px > 0) {
                const last = barsArr[barsArr.length - 1];
                setLiveBar({
                  time: last.time,
                  open: last.open,
                  high: Math.max(last.high, px),
                  low: Math.min(last.low, px),
                  close: px,
                  volume: typeof msg.volume === "number" && msg.volume > 0 ? msg.volume : last.volume,
                });
              }
              setQuote((prev) =>
                prev
                  ? {
                    ...prev,
                    price: px,
                    open_price: msg.open_price ?? prev.open_price,
                    day_high: msg.day_high ?? prev.day_high,
                    day_low: msg.day_low ?? prev.day_low,
                    change_pct: msg.change_pct ?? prev.change_pct,
                    volume: msg.volume ?? prev.volume,
                    is_delayed: Boolean(msg.is_delayed),
                    status: msg.status || prev.status,
                    as_of: msg.as_of || prev.as_of,
                  }
                  : prev
              );
            }
          }
        } catch {
          // ignore malformed frames
        }
      };
      ws.onerror = () => setStreamStatus("offline");
      ws.onclose = () => setStreamStatus("offline");
    } catch {
      setStreamStatus("offline");
    }
    return () => {
      if (ws && ws.readyState < 2) ws.close();
    };
  }, [selectedSymbol, timeframe]);

  const toggleOverlay = (id: OverlayId) => {
    setActiveOverlays((prev) =>
      prev.includes(id) ? prev.filter((x) => x !== id) : [...prev, id]
    );
  };

  const handleSelectInstrument = (inst: Instrument) => {
    const underlyingSym =
      inst.asset_class === "option" &&
      inst.exchange === "NSE" &&
      typeof inst.metadata?.underlying === "string" &&
      inst.metadata.underlying.startsWith("NSE:")
        ? inst.metadata.underlying
        : inst.canonical_symbol;
    setSelectedSymbol(underlyingSym);
    setSelectedInstrumentMeta(inst);
    setStopLossInput("");
    setTakeProfitInput("");
    setConfirmOpen(false);
    setLastOrderResult(null);
    if (inst.asset_class === "option" && inst.exchange === "NSE") {
      const fnoSym =
        typeof inst.metadata?.fno_symbol === "string"
          ? inst.metadata.fno_symbol
          : underlyingSym.replace(/^NSE:/, "").replace("NIFTY50", "NIFTY");
      setFnoFocus((prev) => ({ symbol: fnoSym, nonce: (prev?.nonce ?? 0) + 1 }));
      setActiveTab("quant_lab");
    }
    if (uiMode === "beginner") {
      setOrderType("MARKET");
    }
  };

  const handleRunMarketScan = useCallback(
    async (strategyOverride?: ScanStrategyId) => {
      const strat = strategyOverride ?? scanStrategy;
      if (strategyOverride) setScanStrategy(strategyOverride);
      setLoadingScan(true);
      setEngineError(null);
      try {
        const res = await engineApi.scanMarket(selectedCountry, strat, 14);
        setScanResult(res);
      } catch (err) {
        setEngineError(err instanceof Error ? err.message : "Market scan failed");
      } finally {
        setLoadingScan(false);
      }
    },
    [scanStrategy, selectedCountry]
  );

  const loadOpportunityToTicket = (opp: ScannerOpportunity) => {
    setSelectedSymbol(opp.canonical_symbol);
    setSide(opp.action);
    setOrderType("LIMIT");
    setLimitPrice(String(opp.entry_price));
    setQuantity(String(opp.suggested_qty > 0 ? opp.suggested_qty : 1));
    setStopLossInput(String(opp.stop_loss));
    setTakeProfitInput(String(opp.target_price));
    if (opp.strategy === "intraday_breakout") {
      setTimeframe("15m");
      setHorizon("intraday");
    } else if (opp.strategy === "long_term_trend") {
      setTimeframe("1d");
      setHorizon("long_term");
    } else {
      setTimeframe("1d");
      setHorizon("swing");
    }
  };

  const handleRunBacktest = async (overrideStrategy?: string, compareAll = false) => {
    setLoadingBacktest(true);
    setEngineError(null);
    const chosenStrategy = overrideStrategy ?? strategyName;
    if (overrideStrategy) setStrategyName(overrideStrategy);
    try {
      const res = await engineApi.runBacktest({
        canonical_symbol: selectedSymbol,
        strategy_name: chosenStrategy,
        timeframe,
        lookback: backtestLookback,
        initial_capital: backtestCapital,
        stop_loss_pct: backtestSlPct,
        take_profit_pct: backtestTpPct,
        fee_bps: backtestFeeBps,
        slippage_bps: 5,
        compare_all: compareAll,
        ...(chosenStrategy === "supertrend_macd_rsi_ema200"
          ? { params: c4ConfigRef.current }
          : {}),
      });
      setBacktestResult(res);
      if (compareAll && res.strategy_name) {
        setStrategyName(res.strategy_name);
      }
      await refreshAccountState();
    } catch (err) {
      setEngineError(err instanceof Error ? err.message : "Backtest failed");
    } finally {
      setLoadingBacktest(false);
    }
  };

  const handleToggleKillSwitch = async () => {
    if (!controls) return;
    try {
      const next = await engineApi.toggleKillSwitch(
        !controls.kill_switch_active,
        !controls.kill_switch_active
          ? "Operator emergency stop"
          : "Operator cleared kill switch"
      );
      setControls(next);
      await refreshAccountState();
    } catch (err) {
      setEngineError(err instanceof Error ? err.message : "Failed to toggle kill switch");
    }
  };

  const handleConfirmOrder = async () => {
    setConfirmOpen(false);
    setSubmittingOrder(true);
    setEngineError(null);
    try {
      const qtyNum = Number(quantity);
      const limitNum = orderType === "LIMIT" ? Number(limitPrice) : undefined;
      const slNum = stopLossInput.trim() ? Number(stopLossInput) : undefined;
      const tpNum = takeProfitInput.trim() ? Number(takeProfitInput) : undefined;

      let approvalToken: string | undefined;
      if (executionMode === "live") {
        const approval = await engineApi.requestOrderApproval({
          canonical_symbol: selectedSymbol,
          mode: "live",
          side,
          order_type: orderType,
          quantity: qtyNum,
          limit_price: limitNum,
          idempotency_key: idempotencyKey,
        });
        approvalToken = approval.approval_token;
      }

      if (twapEnabled && executionMode === "paper" && qtyNum >= 2) {
        const twapRes = await engineApi.submitTwapOrder({
          canonical_symbol: selectedSymbol,
          mode: "paper",
          side,
          order_type: orderType,
          total_quantity: qtyNum,
          slices: twapSlices,
          duration_minutes: twapDuration,
          limit_price: limitNum,
          reference_price: quote?.price ?? limitNum,
          stop_loss: Number.isFinite(slNum) && (slNum ?? 0) > 0 ? slNum : undefined,
          take_profit: Number.isFinite(tpNum) && (tpNum ?? 0) > 0 ? tpNum : undefined,
          idempotency_key: idempotencyKey,
          execute_now: true,
        });
        setTwapResult(twapRes);
        if (twapRes.executed_orders.length > 0) {
          setLastOrderResult(twapRes.executed_orders[twapRes.executed_orders.length - 1]);
        }
      } else {
        setTwapResult(null);
        const res = await engineApi.submitOrder({
          canonical_symbol: selectedSymbol,
          mode: executionMode,
          side,
          order_type: orderType,
          quantity: qtyNum,
          limit_price: limitNum,
          reference_price: quote?.price ?? limitNum,
          stop_loss: Number.isFinite(slNum) && (slNum ?? 0) > 0 ? slNum : undefined,
          take_profit: Number.isFinite(tpNum) && (tpNum ?? 0) > 0 ? tpNum : undefined,
          idempotency_key: idempotencyKey,
          approval_token: approvalToken,
        });
        setLastOrderResult(res);
      }
      setIdempotencyKey(generateIdempotencyKey("idem"));
      await refreshAccountState();
      if (executionMode === "live" && brokerStatus?.connected) {
        engineApi
          .getLiveSymbolHolding(selectedSymbol)
          .then((r) => setLiveSymbolHeldQty(r.quantity))
          .catch(() => {});
      }
    } catch (err) {
      setEngineError(err instanceof Error ? err.message : "Order submission failed");
    } finally {
      setSubmittingOrder(false);
    }
  };

  const handleCancelOpenOrder = async (orderId: string) => {
    setEngineError(null);
    try {
      await engineApi.cancelOrder(orderId);
      await refreshAccountState();
    } catch (err) {
      setEngineError(err instanceof Error ? err.message : "Failed to cancel open order");
    }
  };

  const handleClosePosition = async (symbol: string, qty: number, currentPx?: number | null) => {
    setEngineError(null);
    setSubmittingOrder(true);
    try {
      const res = await engineApi.submitOrder({
        canonical_symbol: symbol,
        mode: "paper",
        side: "SELL",
        order_type: "MARKET",
        quantity: qty,
        reference_price: currentPx ?? undefined,
        idempotency_key: generateIdempotencyKey("close"),
      });
      setLastOrderResult(res);
      await refreshAccountState();
    } catch (err) {
      setEngineError(err instanceof Error ? err.message : "Failed to close position");
    } finally {
      setSubmittingOrder(false);
    }
  };

  const handleResetPortfolio = async () => {
    setConfirmReset(false);
    setEngineError(null);
    try {
      await engineApi.resetPortfolio();
      setLastOrderResult(null);
      await refreshAccountState();
    } catch (err) {
      setEngineError(err instanceof Error ? err.message : "Failed to reset paper account");
    }
  };

  const applyProposalToTicket = () => {
    if (!proposal) return;
    if (proposal.proposal.suggested_side) setSide(proposal.proposal.suggested_side);
    if (proposal.proposal.suggested_quantity) {
      setQuantity(String(proposal.proposal.suggested_quantity));
    }
    if (uiMode === "pro" && proposal.proposal.suggested_limit_price) {
      setOrderType("LIMIT");
      setLimitPrice(String(proposal.proposal.suggested_limit_price));
    } else if (uiMode === "beginner") {
      setOrderType("MARKET");
    }
    if (proposal.proposal.stop_loss) setStopLossInput(String(proposal.proposal.stop_loss));
    if (proposal.proposal.take_profit) setTakeProfitInput(String(proposal.proposal.take_profit));
    setConfirmOpen(false);
  };

  const activePosition = useMemo(
    () => portfolio?.positions.find((p) => p.canonical_symbol === selectedSymbol) || null,
    [portfolio, selectedSymbol]
  );

  const ticketPrice = useMemo(() => {
    if (orderType === "LIMIT") {
      const lp = Number(limitPrice);
      return Number.isFinite(lp) && lp > 0 ? lp : quote?.price ?? 0;
    }
    return quote?.price ?? 0;
  }, [orderType, limitPrice, quote]);

  const ticketQty = Number(quantity);
  const validTicketQty = Number.isFinite(ticketQty) && ticketQty > 0 ? ticketQty : 0;
  const ticketNotional = validTicketQty * ticketPrice;
  const isLiveMode = executionMode === "live";
  const liveReady = Boolean(
    brokerStatus?.live_trading_enabled &&
      brokerStatus?.connected &&
      controls?.live_trading_unlocked &&
      !controls?.paper_mode_only
  );
  const cashBalance = isLiveMode
    ? (brokerStatus?.available_balance ?? 0)
    : (portfolio?.cash_balance ?? 1_000_000);
  const heldTicketQty = isLiveMode
    ? (liveSymbolHeldQty ?? 0)
    : (activePosition?.quantity ?? 0);
  const accountEquity = isLiveMode
    ? cashBalance + heldTicketQty * (ticketPrice > 0 ? ticketPrice : 0)
    : (portfolio?.estimated_equity ?? 1_000_000);
  const maxOrderNotional = controls?.max_order_notional ?? 100_000;
  const maxPositionPct = controls?.max_position_pct ?? 10;

  const ticketValidationErrors = useMemo(() => {
    const errs: string[] = [];
    if (controls?.kill_switch_active) errs.push("Kill switch is active.");
    if (isLiveMode && !liveReady) {
      errs.push("Live Broker is locked or disconnected. Open Broker Gateway setup.");
    }
    if (validTicketQty <= 0) errs.push("Enter a valid quantity > 0.");
    if (orderType === "MARKET" && (!quote?.price || quote.price <= 0)) {
      errs.push("Live market quote unavailable for MARKET order.");
    }
    if (orderType === "LIMIT" && (!Number.isFinite(Number(limitPrice)) || Number(limitPrice) <= 0)) {
      errs.push("Enter a valid Limit Price > 0.");
    }
    if (ticketNotional > maxOrderNotional) {
      errs.push(`Order notional (${ticketNotional.toFixed(0)}) exceeds max ${maxOrderNotional.toLocaleString()}.`);
    }
    if (side === "BUY") {
      if ((!isLiveMode || brokerStatus?.available_balance != null) && ticketNotional > cashBalance) {
        errs.push(`Insufficient cash (${cashBalance.toLocaleString()}).`);
      }
      if (accountEquity > 0 && ticketPrice > 0) {
        const heldVal = heldTicketQty * ticketPrice;
        const projPct = ((heldVal + ticketNotional) / accountEquity) * 100;
        if (projPct > maxPositionPct) {
          errs.push(`Projected position (${projPct.toFixed(1)}%) exceeds ${maxPositionPct}% limit.`);
        }
      }
    } else if (
      (!isLiveMode && validTicketQty > heldTicketQty) ||
      (isLiveMode && liveSymbolHeldQty !== null && validTicketQty > liveSymbolHeldQty)
    ) {
      errs.push(`Sell qty (${validTicketQty}) exceeds held shares (${isLiveMode ? liveSymbolHeldQty : heldTicketQty}).`);
    }
    return errs;
  }, [
    controls?.kill_switch_active,
    isLiveMode,
    liveReady,
    brokerStatus?.available_balance,
    liveSymbolHeldQty,
    validTicketQty,
    orderType,
    quote?.price,
    limitPrice,
    ticketNotional,
    maxOrderNotional,
    side,
    cashBalance,
    accountEquity,
    ticketPrice,
    heldTicketQty,
    maxPositionPct,
  ]);

  const snapLotQty = (rawUnits: number, lotSize: number) => {
    const lot = lotSize > 0 ? lotSize : 1;
    const steps = Math.floor((rawUnits + 1e-12) / lot);
    if (steps <= 0) return 0;
    const dec = lot < 1 ? Math.min(8, Math.max(1, Math.ceil(-Math.log10(lot)) + 1)) : 0;
    return Number((steps * lot).toFixed(dec));
  };

  const applyQuickSize = (fraction: number) => {
    const lot = activeInstrument?.lot_size ?? 1;
    if (side === "SELL") {
      const held = heldTicketQty;
      if (held <= 0) {
        setQuantity("0");
        return;
      }
      const snapped = fraction >= 1 ? held : Math.max(lot, snapLotQty(held * fraction, lot));
      setQuantity(String(snapped));
      setConfirmOpen(false);
      return;
    }
    if (ticketPrice <= 0) return;
    const maxPosDollar = (accountEquity * maxPositionPct) / 100;
    const alreadyVal = heldTicketQty * ticketPrice;
    const cap = Math.max(0, Math.min(cashBalance, maxOrderNotional, maxPosDollar - alreadyVal));
    const budget = cap * fraction;
    const snapped = snapLotQty(budget / ticketPrice, lot);
    setQuantity(String(snapped >= lot ? snapped : 0));
    setConfirmOpen(false);
  };

  const snap = indicators?.snapshot;
  const scoreboard = indicators?.scoreboard || [];
  const verdict = proposal?.verdict;
  const verdictIsBuy = verdict?.label?.includes("BUY");
  const verdictIsSell = verdict?.label?.includes("SELL");

  const formatTimestamp = useCallback((value?: string | number | null, timeZone?: string) => {
    if (!value) return "—";
    try {
      const dt = typeof value === "number" ? new Date(value * 1000) : new Date(value);
      if (Number.isNaN(dt.getTime())) return "—";
      return new Intl.DateTimeFormat("en-IN", {
        day: "2-digit",
        month: "short",
        year: "numeric",
        hour: "2-digit",
        minute: "2-digit",
        second: "2-digit",
        hour12: false,
        ...(timeZone ? { timeZone } : {}),
      }).format(dt);
    } catch {
      return "—";
    }
  }, []);

  const currentClockText = useMemo(() => {
    try {
      return new Intl.DateTimeFormat("en-IN", {
        weekday: "short",
        day: "2-digit",
        month: "short",
        year: "numeric",
        hour: "2-digit",
        minute: "2-digit",
        second: "2-digit",
        hour12: false,
      }).format(new Date(nowMs));
    } catch {
      return new Date(nowMs).toLocaleString();
    }
  }, [nowMs]);

  const exchangeClockText = useMemo(() => {
    const tz = marketSession?.timezone;
    if (!tz) return null;
    try {
      return new Intl.DateTimeFormat("en-IN", {
        weekday: "short",
        day: "2-digit",
        month: "short",
        hour: "2-digit",
        minute: "2-digit",
        second: "2-digit",
        hour12: false,
        timeZone: tz,
      }).format(new Date(nowMs));
    } catch {
      return marketSession?.exchange_time || null;
    }
  }, [nowMs, marketSession?.timezone, marketSession?.exchange_time]);

  const latestBarTime = useMemo(() => {
    if (liveBar?.time) return liveBar.time;
    const bars = series?.bars;
    if (!bars || bars.length === 0) return null;
    return bars[bars.length - 1].time;
  }, [liveBar, series?.bars]);

  const sortedScanOpportunities = useMemo(() => {
    const items = scanResult?.opportunities ?? [];
    if (scanSort === "price_asc") {
      return [...items].sort((a, b) => a.entry_price - b.entry_price);
    }
    if (scanSort === "price_desc") {
      return [...items].sort((a, b) => b.entry_price - a.entry_price);
    }
    if (scanSort === "rr") {
      return [...items].sort((a, b) => b.risk_reward - a.risk_reward);
    }
    if (scanSort === "ml") {
      return [...items].sort(
        (a, b) => (b.ml_prob_up_pct ?? -1) - (a.ml_prob_up_pct ?? -1)
      );
    }
    return items;
  }, [scanResult?.opportunities, scanSort]);

  const formatMoney = useCallback(
    (amount?: number | null, currency?: string | null) => {
      if (amount === null || amount === undefined || !Number.isFinite(amount)) return "—";
      const code = (currency || "USD").toUpperCase();
      const info = fxRates?.currencies?.[code];
      const sym =
        info?.symbol ??
        ({
          INR: "₹",
          USD: "$",
          USDT: "₮",
          EUR: "€",
          GBP: "£",
          JPY: "¥",
          KRW: "₩",
          HKD: "HK$",
          CAD: "C$",
          AUD: "A$",
          SGD: "S$",
          CHF: "CHF ",
        }[code] || `${code} `);
      const dec = info?.decimals ?? (code === "JPY" || code === "KRW" ? 0 : 2);
      return `${sym}${amount.toLocaleString(undefined, {
        minimumFractionDigits: amount < 10 && dec > 0 ? Math.min(4, dec + 2) : 0,
        maximumFractionDigits: amount < 10 ? 4 : dec,
      })}`;
    },
    [fxRates]
  );

  const convertAmount = useCallback(
    (amount?: number | null, fromCurr?: string | null, toCurr?: string | null) => {
      if (amount === null || amount === undefined || !Number.isFinite(amount)) return null;
      const f = (fromCurr || "").toUpperCase();
      const t = (toCurr || "").toUpperCase();
      if (!f || !t) return null;
      if (f === t) return amount;
      if ((f === "USD" && t === "USDT") || (f === "USDT" && t === "USD")) return amount;
      if (!fxRates?.available) return null;
      const rf = fxRates.rates_per_usd?.[f];
      const rt = fxRates.rates_per_usd?.[t];
      if (!rf || !rt || rf <= 0 || rt <= 0) return null;
      return (amount * rt) / rf;
    },
    [fxRates]
  );

  const activeCurrency = (quote?.currency || activeInstrument?.currency || "INR").toUpperCase();
  const activeFxToInr = useMemo(
    () => convertAmount(1, activeCurrency, "INR"),
    [convertAmount, activeCurrency]
  );

  const switchUiMode = useCallback(
    (next: "pro" | "beginner") => {
      setUiMode(next);
      setIndicatorsMenuOpen(false);
      if (next === "beginner") {
        setActiveOverlays(["ema20", "levels", "signals"]);
        setActiveOscillator("none");
        setProTicketExpanded(false);
        if (activeTab === "indicators" || activeTab === "audit") {
          setActiveTab("ai");
        }
      } else {
        setActiveOverlays(DEFAULT_OVERLAYS);
        setActiveOscillator("rsi14");
      }
    },
    [activeTab]
  );

  const applyBeginnerBudgetInr = useCallback(
    (inrAmount: number) => {
      setBeginnerBudgetInput(inrAmount > 0 ? String(Math.round(inrAmount)) : "");
      const livePx = quote?.price;
      if (!livePx || livePx <= 0 || inrAmount <= 0) return;
      const nativeBudget =
        activeCurrency === "INR"
          ? inrAmount
          : convertAmount(inrAmount, "INR", activeCurrency);
      if (!nativeBudget || nativeBudget <= 0) return;

      const lot = activeInstrument?.lot_size ?? 1;
      const maxPosDollar = (accountEquity * maxPositionPct) / 100;
      const alreadyVal = (activePosition?.quantity ?? 0) * livePx;
      const cap =
        side === "BUY"
          ? Math.max(0, Math.min(cashBalance, maxOrderNotional, maxPosDollar - alreadyVal))
          : (activePosition?.quantity ?? 0) * livePx;

      // Never auto-select a quantity that exceeds the risk cap
      const maxAffordableUnits = snapLotQty(cap / livePx, lot);
      const desiredUnits = snapLotQty(nativeBudget / livePx, lot);
      let units = Math.min(desiredUnits, maxAffordableUnits);
      if (units <= 0 && maxAffordableUnits >= lot) {
        // Selected budget is slightly smaller than 1 share, allow 1 share if within risk cap
        units = lot;
      }

      setOrderType("MARKET");
      setQuantity(String(units));
      const dec = livePx < 10 ? 4 : 2;
      const aiSl = proposal?.proposal.stop_loss;
      const aiTp = proposal?.proposal.take_profit;
      setStopLossInput(String(aiSl && aiSl > 0 ? aiSl : Number((livePx * 0.95).toFixed(dec))));
      setTakeProfitInput(String(aiTp && aiTp > 0 ? aiTp : Number((livePx * 1.1).toFixed(dec))));
      setConfirmOpen(false);
    },
    [
      quote?.price,
      activeCurrency,
      convertAmount,
      activeInstrument?.lot_size,
      accountEquity,
      maxPositionPct,
      activePosition?.quantity,
      side,
      cashBalance,
      maxOrderNotional,
      proposal?.proposal.stop_loss,
      proposal?.proposal.take_profit,
    ]
  );

  const handleRaisePaperRiskCap = async () => {
    setAdjustingLimits(true);
    setEngineError(null);
    try {
      const next = await engineApi.updateControls({
        max_position_pct: Math.max(maxPositionPct, 25),
        max_order_notional: Math.max(maxOrderNotional, 500000),
      });
      setControls(next);
    } catch (err) {
      setEngineError(err instanceof Error ? err.message : "Failed to update paper risk limits");
    } finally {
      setAdjustingLimits(false);
    }
  };

  const beginnerRiskPreview = useMemo(() => {
    if (ticketPrice <= 0 || validTicketQty <= 0) return null;
    const slNum = Number(stopLossInput) > 0 ? Number(stopLossInput) : proposal?.proposal.stop_loss ?? null;
    const tpNum = Number(takeProfitInput) > 0 ? Number(takeProfitInput) : proposal?.proposal.take_profit ?? null;
    const lossPerUnit = slNum !== null ? Math.abs(ticketPrice - slNum) : null;
    const gainPerUnit = tpNum !== null ? Math.abs(tpNum - ticketPrice) : null;
    return {
      slLevel: slNum,
      tpLevel: tpNum,
      maxLossNative: lossPerUnit !== null ? lossPerUnit * validTicketQty : null,
      expectedGainNative: gainPerUnit !== null ? gainPerUnit * validTicketQty : null,
      slFromManual: Number(stopLossInput) > 0,
      tpFromManual: Number(takeProfitInput) > 0,
    };
  }, [ticketPrice, validTicketQty, stopLossInput, takeProfitInput, proposal?.proposal.stop_loss, proposal?.proposal.take_profit]);

  const renderShortTermBox = ({
    subtitle,
    pulse,
    fallbackBadge,
    fallbackNote,
    priceBlock,
  }: {
    subtitle: string;
    pulse: ShortTermPulseResponse | null | undefined;
    fallbackBadge: string;
    fallbackNote: string;
    priceBlock: React.ReactNode;
  }) => (
    <div
      className={`space-y-2 rounded-lg border p-3 ${
        pulse?.bias === "BULLISH"
          ? "border-emerald-600/40 bg-emerald-500/5"
          : pulse?.bias === "BEARISH"
            ? "border-red-500/40 bg-red-500/5"
            : "border-[var(--border)] bg-[var(--surface-alt)]"
      }`}
    >
      <div className="flex flex-wrap items-center justify-between gap-2">
        <div>
          <div className="text-[10px] font-semibold uppercase text-[var(--muted-foreground)]">{subtitle}</div>
          <div className="mt-0.5 flex flex-wrap items-center gap-2">
            <Badge
              variant={
                pulse?.bias === "BULLISH" ? "default" : pulse?.bias === "BEARISH" ? "danger" : "warning"
              }
            >
              {pulse?.available ? pulse.verdict_badge : fallbackBadge}
            </Badge>
            {pulse?.available && (
              <span className="font-mono text-xs font-bold">
                Score: {pulse.composite_score > 0 ? "+" : ""}
                {pulse.composite_score}/100
              </span>
            )}
          </div>
        </div>
        {priceBlock}
      </div>

      {pulse?.available && pulse.timeframes.length > 0 ? (
        <>
          <div className="grid grid-cols-3 gap-1.5">
            {pulse.timeframes.map((tfItem) => (
              <div
                key={tfItem.timeframe}
                className="rounded border border-[var(--border)] bg-[var(--card)] p-2 text-center"
              >
                <div className="text-[10px] font-semibold text-[var(--muted-foreground)]">{tfItem.label}</div>
                <div
                  className={`font-bold ${
                    tfItem.stance === "BUY"
                      ? "text-emerald-600 dark:text-emerald-400"
                      : tfItem.stance === "SELL"
                        ? "text-red-600 dark:text-red-400"
                        : "text-amber-600 dark:text-amber-300"
                  }`}
                >
                  {tfItem.stance === "BUY" ? "BULLISH" : tfItem.stance === "SELL" ? "BEARISH" : "SIDEWAYS"}
                </div>
                <div className="font-mono text-[10px] text-[var(--muted-foreground)]">
                  {tfItem.score > 0 ? "+" : ""}
                  {tfItem.score} · RSI {tfItem.rsi14 != null ? tfItem.rsi14.toFixed(0) : "—"}
                </div>
              </div>
            ))}
          </div>
          {pulse.live_prediction?.available && (
            <div className="rounded border border-indigo-500/30 bg-[var(--card)] px-2.5 py-2 text-[11px]">
              <div className="flex flex-wrap items-center justify-between gap-2">
                <span className="font-bold text-[var(--foreground)]">
                  Live Intraday ML Prediction ({pulse.live_prediction.bars_trained}×15m bars)
                </span>
                <span className="font-mono font-bold">
                  Target{" "}
                  <span
                    className={
                      pulse.live_prediction.signal === "BULLISH"
                        ? "text-emerald-600 dark:text-emerald-400"
                        : pulse.live_prediction.signal === "BEARISH"
                          ? "text-red-600 dark:text-red-400"
                          : "text-[var(--foreground)]"
                    }
                  >
                    {pulse.live_prediction.predicted_price ?? "—"}
                  </span>{" "}
                  ({(pulse.live_prediction.expected_return_pct ?? 0) >= 0 ? "+" : ""}
                  {pulse.live_prediction.expected_return_pct ?? 0}% · Up {pulse.live_prediction.prob_up_pct ?? 50}% · OOS{" "}
                  {pulse.live_prediction.oos_accuracy_pct ?? 50}%)
                </span>
              </div>
              {pulse.live_prediction.horizons && (
                <div className="mt-1 flex flex-wrap gap-2 font-mono text-[10px] text-[var(--muted-foreground)]">
                  {Object.entries(pulse.live_prediction.horizons).map(([hk, hv]) => (
                    <span key={hk}>
                      <strong>{hk.toUpperCase()}:</strong> {hv.predicted_price} ({hv.expected_return_pct >= 0 ? "+" : ""}
                      {hv.expected_return_pct}%, Up {hv.prob_up_pct}%)
                    </span>
                  ))}
                </div>
              )}
            </div>
          )}
          {pulse.reasons.length > 0 && (
            <ul className="space-y-0.5 text-[11px] text-[var(--muted-foreground)]">
              {pulse.reasons.slice(0, 4).map((r, i) => (
                <li key={i}>• {r}</li>
              ))}
            </ul>
          )}
        </>
      ) : (
        <p className="text-[11px] text-[var(--muted-foreground)]">{pulse?.error_detail || fallbackNote}</p>
      )}
    </div>
  );

  return (
    <div
      className="min-h-screen bg-[#f8fafc] text-[#0f172a] transition-colors dark:bg-[#090b10] dark:text-[#f4f4f5]"
      style={{
        backgroundColor: theme === "light" ? "#f8fafc" : "#090b10",
        color: theme === "light" ? "#0f172a" : "#f4f4f5",
      }}
    >
      <div className="mx-auto flex max-w-[1680px] flex-col gap-3 px-2.5 py-2.5 sm:gap-4 sm:px-4 sm:py-4 lg:px-6">
        {/* Top Safety & Navigation Bar */}
        <header className="flex flex-col gap-3 rounded-xl border border-[var(--border)] bg-[var(--card)] px-3 py-3 shadow-sm sm:px-4 lg:flex-row lg:items-center lg:justify-between">
          <div className="flex items-center gap-3">
            <div className="flex h-9 w-9 shrink-0 items-center justify-center rounded-lg bg-emerald-600/10 text-emerald-700 dark:text-emerald-400">
              <Activity className="h-5 w-5" />
            </div>
            <div className="min-w-0">
              <h1 className="truncate text-sm font-bold tracking-tight sm:text-base">
                Pretell Global &amp; NSE/BSE AI Trading Terminal
              </h1>
              <p className="hidden text-xs text-[var(--muted-foreground)] sm:block">
                Real Market Data · 30+ Technical Indicators · 10Y ML Forecast · Paper Safety First
              </p>
            </div>
          </div>

          <div className="flex flex-wrap items-center gap-1.5 sm:gap-2">
            {/* Top-Down Country Market Selector Dropdown */}
            <div className="relative" ref={countryMenuRef}>
              <Button
                size="sm"
                variant="outline"
                onClick={() => setCountryDropdownOpen((o) => !o)}
                className="gap-1.5 border-emerald-600/40 bg-emerald-500/5 font-semibold"
              >
                <Globe className="h-3.5 w-3.5 text-emerald-600 dark:text-emerald-400" />
                <span>
                  {countries.find((c) => c.code === selectedCountry)?.name ||
                    `Market: ${selectedCountry}`}
                </span>
                <ChevronDown className="h-3.5 w-3.5" />
              </Button>

              {countryDropdownOpen && (
                <div className="absolute left-0 z-50 mt-2 max-h-96 w-[min(18rem,calc(100vw-1.5rem))] overflow-y-auto rounded-xl border border-[var(--border)] bg-[var(--card)] p-2 shadow-xl sm:left-auto sm:right-0 sm:w-72">
                  <div className="px-2 py-1 text-[10px] font-bold uppercase tracking-wider text-[var(--muted-foreground)]">
                    Select Country / Market
                  </div>
                  {countries.map((c) => (
                    <button
                      key={c.code}
                      type="button"
                      onClick={() => {
                        setSelectedCountry(c.code);
                        setSearchQuery("");
                        setSearchResults(null);
                        setAssetFilter("all");
                        setCountryDropdownOpen(false);
                      }}
                      className={`flex w-full items-center justify-between rounded-lg px-2.5 py-2 text-left text-xs transition ${selectedCountry === c.code
                          ? "bg-emerald-600 text-white"
                          : "hover:bg-[var(--muted)]"
                        }`}
                    >
                      <div>
                        <div className="font-semibold">{c.name}</div>
                        <div
                          className={`text-[10px] ${selectedCountry === c.code
                              ? "text-emerald-100"
                              : "text-[var(--muted-foreground)]"
                            }`}
                        >
                          {c.exchanges}
                        </div>
                      </div>
                      <span className="font-mono text-[10px] font-bold">{c.code}</span>
                    </button>
                  ))}
                </div>
              )}
            </div>

            {/* Live Date & Time + Exchange Market Status Pill */}
            <div
              suppressHydrationWarning
              className="flex items-center gap-2 rounded-lg border border-[var(--border)] bg-[var(--surface-alt)] px-2.5 py-1 text-[11px]"
            >
              <Clock className="h-3.5 w-3.5 text-emerald-600 dark:text-emerald-400" />
              <span className="font-mono font-semibold" suppressHydrationWarning>
                {currentClockText}
              </span>
              {marketSession && (
                <span
                  className={`inline-flex items-center gap-1 rounded px-1.5 py-0.5 text-[10px] font-bold ${marketSession.is_open
                      ? "bg-emerald-500/15 text-emerald-700 dark:text-emerald-300"
                      : marketSession.session_state === "PRE_MARKET" ||
                        marketSession.session_state === "AFTER_HOURS"
                        ? "bg-amber-500/15 text-amber-800 dark:text-amber-300"
                        : "bg-red-500/15 text-red-700 dark:text-red-300"
                    }`}
                >
                  <span
                    className={`h-1.5 w-1.5 rounded-full ${marketSession.is_open
                        ? "animate-pulse bg-emerald-500"
                        : marketSession.session_state === "PRE_MARKET" ||
                          marketSession.session_state === "AFTER_HOURS"
                          ? "bg-amber-500"
                          : "bg-red-500"
                      }`}
                  />
                  {marketSession.exchange}: {marketSession.session_label}
                </span>
              )}
            </div>

            {streamStatus === "live_ws" ? (
              <Badge variant="default" className="gap-1">
                <Radio className="h-3 w-3 animate-pulse" />
                REAL-TIME WS STREAM
              </Badge>
            ) : streamStatus === "polling" ? (
              <Badge variant="warning" className="gap-1">
                <Radio className="h-3 w-3" />
                LIVE SESSION POLLING
              </Badge>
            ) : null}
            {fxRates?.available && fxRates.inr_per_usd && (
              <Badge variant="neutral" className="hidden font-mono text-[10px] lg:inline-flex">
                $1 USD = ₹{fxRates.inr_per_usd.toFixed(2)} INR
              </Badge>
            )}
            {marketMood?.available && (
              <Badge
                variant={
                  marketMood.mood === "RISK_ON"
                    ? "default"
                    : marketMood.mood === "RISK_OFF"
                      ? "danger"
                      : "warning"
                }
                className="hidden font-mono text-[10px] md:inline-flex"
              >
                {marketMood.symbol}: {marketMood.mood === "RISK_ON" ? "Risk-ON" : marketMood.mood === "RISK_OFF" ? "Risk-OFF" : "Neutral"}
                {marketMood.change_pct != null ? ` (${marketMood.change_pct >= 0 ? "+" : ""}${marketMood.change_pct.toFixed(2)}%)` : ""}
                {marketMood.short_term?.available
                  ? ` · ST ${marketMood.short_term.bias} (${marketMood.short_term.composite_score > 0 ? "+" : ""}${marketMood.short_term.composite_score})`
                  : ""}
              </Badge>
            )}
            <Button
              size="sm"
              variant={uiMode === "beginner" ? "default" : "outline"}
              onClick={() => switchUiMode(uiMode === "pro" ? "beginner" : "pro")}
              title="Switch between Simple Beginner View (clean chart + INR budgets) and Full Pro Quant Terminal"
            >
              {uiMode === "beginner" ? "Beginner Mode · Simple" : "Pro Mode · Full Quant"}
            </Button>
            <Badge variant="default" className="hidden sm:inline-flex">
              PAPER MODE DEFAULT
            </Badge>
            <Badge variant="warning" className="hidden gap-1 md:inline-flex">
              <Lock className="h-3 w-3" />
              LIVE LOCKED
            </Badge>
            <PwaInstallButton />
            <Button
              size="sm"
              variant="outline"
              onClick={() => setLegalModalOpen(true)}
              className="gap-1.5"
            >
              <Scale className="h-3.5 w-3.5 text-emerald-600 dark:text-emerald-400" />
              <span className="hidden sm:inline">Legal &amp; Security</span>
            </Button>
            <Button
              size="sm"
              variant="outline"
              onClick={() => setTheme((t) => (t === "light" ? "dark" : "light"))}
            >
              {theme === "light" ? <Moon className="h-3.5 w-3.5" /> : <Sun className="h-3.5 w-3.5" />}
              {theme === "light" ? "Dark" : "Light"}
            </Button>
            <Link
              href="/account"
              className="inline-flex h-8 items-center gap-1.5 rounded-md border border-[var(--border)] bg-[var(--card)] px-3 text-xs font-medium text-[var(--foreground)] transition-colors hover:bg-[var(--muted)]"
            >
              <UserRound className="h-3.5 w-3.5 text-emerald-600 dark:text-emerald-400" />
              <span className="hidden sm:inline">Account</span>
            </Link>
            <form action="/auth/signout" method="post">
              <Button size="sm" variant="outline" type="submit" className="gap-1.5" title="Sign out">
                <LogOut className="h-3.5 w-3.5" />
                <span className="hidden lg:inline">Sign out</span>
              </Button>
            </form>
            <Button
              size="sm"
              variant={controls?.kill_switch_active ? "default" : "destructive"}
              onClick={handleToggleKillSwitch}
              className="gap-1.5"
            >
              <Power className="h-3.5 w-3.5" />
              {controls?.kill_switch_active ? "CLEAR KILL SWITCH" : "EMERGENCY STOP"}
            </Button>
          </div>
        </header>

        {triggeredAlertBanner && (
          <div className="flex items-center justify-between gap-2 rounded-lg border border-emerald-500/50 bg-emerald-500/15 px-4 py-2 text-xs font-semibold text-emerald-900 dark:text-emerald-200">
            <div className="flex items-center gap-2">
              <BellRing className="h-4 w-4 animate-bounce" />
              <span>{triggeredAlertBanner}</span>
            </div>
            <Button size="sm" variant="outline" onClick={() => setTriggeredAlertBanner(null)}>
              Dismiss
            </Button>
          </div>
        )}

        {controls?.kill_switch_active && (
          <div className="flex items-center gap-2 rounded-lg border border-red-500/40 bg-red-500/10 px-4 py-2.5 text-sm text-red-700 dark:text-red-200">
            <ShieldAlert className="h-4 w-4 shrink-0" />
            <span>
              <strong>KILL SWITCH ACTIVE:</strong> All new orders are blocked by the Risk Engine (
              {controls.kill_switch_reason || "Manual halt"}).
            </span>
          </div>
        )}

        {engineError && (
          <div className="flex items-center justify-between gap-2 rounded-lg border border-amber-500/40 bg-amber-500/10 px-4 py-2.5 text-xs text-amber-800 dark:text-amber-200">
            <div className="flex items-center gap-2">
              <AlertTriangle className="h-4 w-4 shrink-0" />
              <span>{engineError}</span>
            </div>
            <Button
              size="sm"
              variant="outline"
              onClick={() => loadMarketAndVerdict(selectedSymbol, timeframe, horizon, true)}
            >
              Retry
            </Button>
          </div>
        )}

        {/* Main 3-Column Mobile-First Responsive Terminal Grid */}
        <div className="grid grid-cols-1 gap-4 lg:grid-cols-[270px_minmax(0,1fr)_295px] xl:grid-cols-[295px_minmax(0,1fr)_320px]">
          {/* Watchlist: below ticket on mobile, sticky left column on desktop */}
          <Card className="order-3 min-w-0 lg:order-1 lg:sticky lg:top-4 lg:self-start">
            <CardHeader className="space-y-2.5 border-b border-[var(--border)]">
              <div className="flex items-center justify-between gap-2">
                <CardTitle>Market Watchlist</CardTitle>
                <span className="font-mono text-[10px] font-semibold text-[var(--muted-foreground)]">
                  {displayedWatchlist.length} / {directoryTotal || displayedWatchlist.length}
                </span>
              </div>
              <div className="relative">
                <Search className="pointer-events-none absolute left-2.5 top-2.5 h-3.5 w-3.5 text-[var(--muted-foreground)]" />
                <input
                  type="text"
                  value={searchQuery}
                  onChange={(e) => setSearchQuery(e.target.value)}
                  placeholder="Search any company (Tata Motors, Nvidia, INFY)..."
                  className="w-full rounded-md border border-[var(--border)] bg-[var(--surface-alt)] py-1.5 pl-8 pr-7 text-xs focus:border-emerald-500 focus:outline-none"
                />
                {searchQuery && (
                  <button
                    onClick={() => setSearchQuery("")}
                    className="absolute right-2 top-1.5 text-xs text-[var(--muted-foreground)] hover:text-[var(--foreground)]"
                  >
                    ✕
                  </button>
                )}
              </div>
              {/* Unified Icon Dropdown Menu for Watchlist Sorting */}
              {(() => {
                const activeWatchSort =
                  WATCHLIST_SORT_OPTIONS.find((o) => o.id === watchlistSort) ||
                  WATCHLIST_SORT_OPTIONS[0];
                const ActiveSortIcon = activeWatchSort.icon;
                return (
                  <div className="relative" ref={watchlistSortRef}>
                    <button
                      type="button"
                      onClick={() => setWatchlistSortOpen((o) => !o)}
                      className="flex w-full items-center justify-between gap-2 rounded-md border border-[var(--border)] bg-[var(--surface-alt)] px-2.5 py-1.5 text-xs font-medium transition hover:border-emerald-600/60"
                    >
                      <span className="flex items-center gap-1.5 truncate">
                        <ActiveSortIcon className="h-3.5 w-3.5 shrink-0 text-emerald-600 dark:text-emerald-400" />
                        <span className="text-[var(--muted-foreground)]">Sort:</span>
                        <span className="truncate font-semibold">{activeWatchSort.label}</span>
                      </span>
                      <ChevronDown
                        className={`h-3.5 w-3.5 shrink-0 text-[var(--muted-foreground)] transition-transform ${watchlistSortOpen ? "rotate-180" : ""
                          }`}
                      />
                    </button>

                    {watchlistSortOpen && (
                      <div className="absolute left-0 right-0 z-40 mt-1 rounded-lg border border-[var(--border)] bg-[var(--card)] p-1 shadow-xl">
                        {WATCHLIST_SORT_OPTIONS.map((opt) => {
                          const OptIcon = opt.icon;
                          const selected = watchlistSort === opt.id;
                          return (
                            <button
                              key={opt.id}
                              type="button"
                              onClick={() => {
                                setWatchlistSort(opt.id);
                                setWatchlistSortOpen(false);
                              }}
                              className={`flex w-full items-center justify-between gap-2 rounded-md px-2.5 py-1.5 text-left text-xs transition ${selected
                                  ? "bg-emerald-600 font-semibold text-white"
                                  : "hover:bg-[var(--muted)]"
                                }`}
                            >
                              <span className="flex items-center gap-2">
                                <OptIcon className="h-3.5 w-3.5 shrink-0" />
                                {opt.label}
                              </span>
                              {selected && <CheckCircle2 className="h-3.5 w-3.5 shrink-0" />}
                            </button>
                          );
                        })}
                      </div>
                    )}
                  </div>
                );
              })()}
              {searching && (
                <p className="text-[11px] text-[var(--muted-foreground)]">
                  Searching global &amp; NSE/BSE markets...
                </p>
              )}
              {loadingAssetTab && (
                <p className="text-[11px] text-[var(--muted-foreground)]">
                  Loading real-time {assetFilter.toUpperCase()} instruments...
                </p>
              )}
              {!searchQuery && (
                <div className="flex flex-wrap gap-1">
                  {WATCHLIST_FILTERS.map((f) => (
                    <button
                      key={f.value}
                      onClick={() => setAssetFilter(f.value)}
                      className={`rounded-md px-2 py-1 text-[11px] font-medium transition ${assetFilter === f.value
                          ? "bg-emerald-600 text-white"
                          : "bg-[var(--muted)] text-[var(--muted-foreground)] hover:opacity-80"
                        }`}
                    >
                      {f.label}
                    </button>
                  ))}
                </div>
              )}
            </CardHeader>

            <CardContent
              className="max-h-[420px] space-y-1.5 overflow-y-auto pt-3 lg:max-h-[calc(100vh-230px)]"
              onScroll={(e) => {
                if (searchQuery || loadingMore || !directoryHasMore) return;
                const el = e.currentTarget;
                if (el.scrollHeight - el.scrollTop - el.clientHeight < 160) {
                  void handleLoadMoreCompanies();
                }
              }}
            >
              {displayedWatchlist.map((inst) => {
                const selected = inst.canonical_symbol === selectedSymbol;
                const q = watchlistQuotes[inst.canonical_symbol];
                const pct = q?.change_pct;
                return (
                  <button
                    key={inst.canonical_symbol}
                    onClick={() => handleSelectInstrument(inst)}
                    className={`flex w-full flex-col gap-1 rounded-lg border px-3 py-2 text-left transition ${selected
                        ? "border-emerald-600/60 bg-emerald-500/10"
                        : "border-transparent bg-[var(--surface-alt)] hover:border-[var(--border)]"
                      }`}
                  >
                    <div className="flex w-full items-center justify-between gap-2">
                      <div className="min-w-0">
                        <div className="truncate text-xs font-semibold">
                          {inst.canonical_symbol}
                        </div>
                        <div className="truncate text-[11px] text-[var(--muted-foreground)]">
                          {inst.name}
                        </div>
                      </div>
                      <div className="shrink-0 text-right font-mono">
                        <div className="text-xs font-bold">
                          {q?.price !== null && q?.price !== undefined
                            ? `${q.currency} ${q.price.toLocaleString()}`
                            : "—"}
                        </div>
                        {pct !== null && pct !== undefined ? (
                          <div
                            className={`text-[10px] font-semibold ${pct >= 0
                                ? "text-emerald-600 dark:text-emerald-400"
                                : "text-red-600 dark:text-red-400"
                              }`}
                          >
                            {pct >= 0 ? "+" : ""}
                            {pct.toFixed(2)}%
                          </div>
                        ) : (
                          <div className="text-[10px] text-[var(--muted-foreground)]">
                            {inst.exchange}
                          </div>
                        )}
                      </div>
                    </div>
                    {(q?.day_high || q?.volume) && (
                      <div className="flex items-center justify-between font-mono text-[10px] text-[var(--muted-foreground)]">
                        <span>
                          H/L:{" "}
                          {q.day_high && q.day_low
                            ? `${q.day_high.toLocaleString()} / ${q.day_low.toLocaleString()}`
                            : "—"}
                        </span>
                        <span>
                          Vol: {q.volume ? Math.round(q.volume).toLocaleString() : "—"}
                        </span>
                      </div>
                    )}
                  </button>
                );
              })}

              {!searchQuery && directoryHasMore && (
                <Button
                  size="sm"
                  variant="outline"
                  onClick={handleLoadMoreCompanies}
                  disabled={loadingMore}
                  className="mt-2 w-full text-xs"
                >
                  {loadingMore
                    ? "Loading more companies..."
                    : `Load More (+250 of ${directoryTotal.toLocaleString()})`}
                </Button>
              )}
            </CardContent>
          </Card>

          {/* Center: Live Market Status Strip + AI Verdict + Chart + Indicators + Tabs */}
          <div className="order-1 flex min-w-0 flex-col gap-4 lg:order-2">
            {/* Live Market Session, Current Date/Time & Data/Analysis Freshness Strip */}
            <div className="grid grid-cols-1 gap-2 rounded-xl border border-[var(--border)] bg-[var(--card)] px-3 py-2.5 text-xs shadow-sm sm:grid-cols-2 xl:grid-cols-4">
              <div className="flex items-center gap-2">
                <span
                  className={`h-2.5 w-2.5 shrink-0 rounded-full ${marketSession?.is_open
                      ? "animate-pulse bg-emerald-500"
                      : marketSession?.session_state === "PRE_MARKET" ||
                        marketSession?.session_state === "AFTER_HOURS"
                        ? "bg-amber-500"
                        : "bg-red-500"
                    }`}
                />
                <div className="min-w-0">
                  <div className="text-[10px] font-semibold uppercase tracking-wider text-[var(--muted-foreground)]">
                    {marketSession?.exchange || activeInstrument?.exchange || "MARKET"} Session Status
                  </div>
                  <div className="truncate font-bold">
                    {marketSession?.session_label || "Checking Session..."}
                  </div>
                  <div className="truncate text-[10px] text-[var(--muted-foreground)]">
                    {marketSession?.trading_hours || "Fetching exchange hours..."}
                  </div>
                </div>
              </div>

              <div className="min-w-0">
                <div className="text-[10px] font-semibold uppercase tracking-wider text-[var(--muted-foreground)]">
                  Live Date &amp; Time ({clockSource === "binance_atomic" || clockSource === "http_network_date" ? "Network Synced" : "Live Clock"})
                </div>
                <div className="truncate font-mono font-semibold" suppressHydrationWarning>
                  {currentClockText}
                </div>
                <div className="truncate font-mono text-[10px] text-[var(--muted-foreground)]" suppressHydrationWarning>
                  {exchangeClockText
                    ? `Exchange (${marketSession?.timezone}): ${exchangeClockText}`
                    : "Verified UTC clock active"}
                </div>
              </div>

              <div className="min-w-0">
                <div className="text-[10px] font-semibold uppercase tracking-wider text-[var(--muted-foreground)]">
                  Real Market Feed ({quote?.source || series?.source || "feed"})
                </div>
                <div className="truncate font-mono font-semibold" suppressHydrationWarning>
                  {quote?.as_of ? (() => {
                    const ageS = Math.max(0, Math.round((nowMs - new Date(quote.as_of).getTime()) / 1000));
                    const ageStr = ageS < 60 ? `${ageS}s ago` : ageS < 3600 ? `${Math.round(ageS / 60)}m ago` : `${Math.round(ageS / 3600)}h ago`;
                    return `${marketSession?.is_open === false ? "Last Trade" : "Tick"}: ${formatTimestamp(quote.as_of)} (${ageStr})`;
                  })() : "Fetching exchange tick..."}
                </div>
                <div className="truncate font-mono text-[10px] text-[var(--muted-foreground)]" suppressHydrationWarning>
                  {timeframe === "1d" && latestBarTime && quote?.as_of
                    ? `Candle: ${new Date(Number(latestBarTime) * 1000).toLocaleDateString("en-IN", { day: "2-digit", month: "short", year: "numeric" })} (Daily Live Bar)`
                    : `Last Bar: ${formatTimestamp(latestBarTime)}`}
                </div>
              </div>

              <div className="min-w-0">
                <div className="text-[10px] font-semibold uppercase tracking-wider text-[var(--muted-foreground)]">
                  AI Real-Time Analysis
                </div>
                <div className="truncate font-mono font-semibold" suppressHydrationWarning>
                  {loadingAi ? "Analyzing live bars..." : formatTimestamp(proposal?.analyzed_at)}
                </div>
                <div className="truncate text-[10px] text-[var(--muted-foreground)]">
                  {proposal?.ml_prediction?.available
                    ? `10Y ML (${proposal.ml_prediction.bars_trained} bars) · ${proposal.model_provider}`
                    : proposal?.model_provider || "Multi-factor Quant Engine"}
                </div>
              </div>
            </div>

            {/* Auto-Computed Strong AI BUY / SELL / HOLD Verdict Banner */}
            <Card
              className={
                verdictIsBuy
                  ? "border-emerald-500/50 bg-emerald-500/5"
                  : verdictIsSell
                    ? "border-red-500/50 bg-red-500/5"
                    : "border-amber-500/40 bg-amber-500/5"
              }
            >
              <CardContent className="flex flex-wrap items-center justify-between gap-3 pt-4">
                <div className="flex items-center gap-3">
                  <div
                    className={`flex h-10 w-10 items-center justify-center rounded-lg ${verdictIsBuy
                        ? "bg-emerald-600 text-white"
                        : verdictIsSell
                          ? "bg-red-600 text-white"
                          : "bg-amber-500 text-white"
                      }`}
                  >
                    {verdictIsBuy ? (
                      <TrendingUp className="h-5 w-5" />
                    ) : verdictIsSell ? (
                      <TrendingDown className="h-5 w-5" />
                    ) : (
                      <Bot className="h-5 w-5" />
                    )}
                  </div>
                  <div>
                    <div className="flex flex-wrap items-center gap-2">
                      <span className="text-xs font-semibold uppercase tracking-wider text-[var(--muted-foreground)]">
                        Real-Time AI Verdict ({horizon.replace("_", " ")})
                      </span>
                      <Badge
                        variant={
                          verdictIsBuy ? "default" : verdictIsSell ? "danger" : "warning"
                        }
                      >
                        {loadingAi ? "ANALYZING..." : verdict?.label || "WAITING FOR DATA"}
                      </Badge>
                    </div>
                    {verdict && uiMode === "pro" && (
                      <p className="mt-0.5 text-xs text-[var(--muted-foreground)]">
                        Confluence Score:{" "}
                        <strong className="font-mono text-[var(--foreground)]">
                          {verdict.confluence_score > 0 ? "+" : ""}
                          {verdict.confluence_score}/100
                        </strong>{" "}
                        · {verdict.bullish_count} Bullish · {verdict.bearish_count} Bearish ·{" "}
                        {verdict.neutral_count} Neutral · Confidence{" "}
                        {((proposal?.proposal.confidence || 0) * 100).toFixed(0)}%
                      </p>
                    )}
                    {verdict && uiMode === "beginner" && (
                      <p className="mt-0.5 text-xs text-[var(--foreground)]">
                        {verdictIsBuy
                          ? `Simple Advice: Trend aur safety checks positive hain (${proposal?.pre_trade_checklist?.clarity_score ?? Math.round((proposal?.proposal.confidence || 0) * 100)}% clarity). Chhote budget se BUY aur Stop Loss zaroor lagayein.`
                          : verdictIsSell
                            ? `Simple Advice: Abhi risk zyada hai ya trend weak hai (${proposal?.pre_trade_checklist?.clarity_score ?? Math.round((proposal?.proposal.confidence || 0) * 100)}% clarity). Nayi buying avoid karein ya profit protect karein.`
                            : `Simple Advice: Direction mixed hai (${proposal?.pre_trade_checklist?.clarity_score ?? Math.round((proposal?.proposal.confidence || 0) * 100)}% clarity). Abhi jaldbazi mat karein — clear signal ka wait karein.`}
                      </p>
                    )}
                  </div>
                </div>

                <div className="flex flex-wrap items-center gap-2">
                  <Button
                    size="sm"
                    variant="outline"
                    onClick={() => setActiveTab("guided")}
                    className="gap-1.5 border-emerald-600/40"
                  >
                    <Sparkles className="h-3.5 w-3.5 text-emerald-600 dark:text-emerald-400" />
                    AI Q&amp;A Advisor
                  </Button>
                  <Button
                    size="sm"
                    variant="outline"
                    onClick={() => {
                      setActiveTab("scanner");
                      void handleRunMarketScan();
                    }}
                    disabled={loadingScan}
                    className="gap-1.5 border-emerald-600/40"
                  >
                    <Radar className={`h-3.5 w-3.5 text-emerald-600 dark:text-emerald-400 ${loadingScan ? "animate-spin" : ""}`} />
                    {loadingScan ? "Scanning Market..." : "AI Market Scan"}
                  </Button>
                  {proposal?.proposal.suggested_side && (
                    <Button size="sm" onClick={applyProposalToTicket}>
                      Load {proposal.proposal.suggested_side} into Ticket
                    </Button>
                  )}
                  <Button
                    size="sm"
                    variant="outline"
                    onClick={() => loadMarketAndVerdict(selectedSymbol, timeframe, horizon, true)}
                    disabled={loadingAi}
                  >
                    <RefreshCw className={`h-3.5 w-3.5 ${loadingAi ? "animate-spin" : ""}`} />
                  </Button>
                </div>
              </CardContent>
            </Card>

            {/* Live Short-Term Market Analysis (5m · 15m · 1h Bullish vs Bearish — Real Exchange Data) */}
            <Card className="border-indigo-500/30 bg-[var(--card)]">
              <CardContent className="space-y-3 pt-4 text-xs">
                <div className="flex flex-wrap items-center justify-between gap-2">
                  <div className="flex flex-wrap items-center gap-2">
                    <span className="font-bold uppercase tracking-wide text-[var(--foreground)]">
                      Live Short-Term Market Analysis (5m · 15m · 1h)
                    </span>
                    <Badge variant="neutral">REAL EXCHANGE BARS</Badge>
                    {shortTermPulse?.available && (
                      <span className="font-mono text-[10px] text-[var(--muted-foreground)]">
                        Source: {shortTermPulse.data_source}
                        {shortTermPulse.latest_bar_iso
                          ? ` · Bar ${new Date(shortTermPulse.latest_bar_iso).toLocaleTimeString([], { hour: "2-digit", minute: "2-digit" })}`
                          : ""}
                      </span>
                    )}
                  </div>
                  <Button
                    size="sm"
                    variant="outline"
                    disabled={loadingShortTerm}
                    onClick={async () => {
                      setLoadingShortTerm(true);
                      try {
                        const [st, mm] = await Promise.all([
                          engineApi.getShortTermAnalysis(selectedSymbol, true),
                          engineApi.getMarketMood(selectedCountry, true).catch(() => null),
                        ]);
                        setShortTermPulse(st);
                        if (mm) setMarketMood(mm);
                      } finally {
                        setLoadingShortTerm(false);
                      }
                    }}
                  >
                    <RefreshCw className={`h-3 w-3 ${loadingShortTerm ? "animate-spin" : ""}`} />
                    {loadingShortTerm ? "Syncing..." : "Refresh Live ST"}
                  </Button>
                </div>

                <div className="grid grid-cols-1 gap-3 lg:grid-cols-2">
                  {renderShortTermBox({
                    subtitle: `${selectedSymbol} · Short-Term Direction`,
                    pulse: shortTermPulse,
                    fallbackBadge: loadingShortTerm && !shortTermPulse ? "CHECKING..." : shortTermPulse?.verdict_badge || "LOADING...",
                    fallbackNote: "Fetching real 5m / 15m / 1h intraday bars...",
                    priceBlock: shortTermPulse?.available && shortTermPulse.vwap_15m ? (
                      <div className="text-right font-mono text-[11px]">
                        <div>
                          15m VWAP: <strong>{shortTermPulse.vwap_15m}</strong>
                        </div>
                        <div
                          className={
                            shortTermPulse.vwap_status === "ABOVE VWAP"
                              ? "text-emerald-600 dark:text-emerald-400"
                              : shortTermPulse.vwap_status === "BELOW VWAP"
                                ? "text-red-600 dark:text-red-400"
                                : "text-[var(--muted-foreground)]"
                          }
                        >
                          {shortTermPulse.vwap_status} · RSI {shortTermPulse.rsi14_15m ?? "—"}
                        </div>
                      </div>
                    ) : null,
                  })}

                  {renderShortTermBox({
                    subtitle: `Overall Market Benchmark (${marketMood?.symbol || selectedCountry}) · Short-Term`,
                    pulse: marketMood?.short_term,
                    fallbackBadge: marketMood?.label || "CHECKING MARKET...",
                    fallbackNote: marketMood?.guidance || "Fetching live index 5m / 15m / 1h market direction...",
                    priceBlock: marketMood?.price ? (
                      <div className="text-right font-mono text-[11px]">
                        <div>
                          <strong>{formatMoney(marketMood.price, marketMood.currency || "INR")}</strong>
                        </div>
                        <div
                          className={
                            (marketMood.change_pct ?? 0) >= 0
                              ? "text-emerald-600 dark:text-emerald-400"
                              : "text-red-600 dark:text-red-400"
                          }
                        >
                          {marketMood.change_pct != null
                            ? `${marketMood.change_pct >= 0 ? "+" : ""}${marketMood.change_pct.toFixed(2)}%`
                            : "—"}
                          {marketMood.short_term?.vwap_15m ? ` · VWAP ${marketMood.short_term.vwap_15m}` : ""}
                        </div>
                      </div>
                    ) : null,
                  })}
                </div>
              </CardContent>
            </Card>

            {/* Real-Time Beginner Guided 3-Step Action Card */}
            {uiMode === "beginner" && proposal && (
              <Card className="border-emerald-600/40 bg-emerald-500/5">
                <CardContent className="space-y-3 pt-4 text-xs">
                  <div className="flex flex-wrap items-center justify-between gap-2">
                    <div className="flex items-center gap-2">
                      <Badge variant="default">BEGINNER GUIDED PLAN</Badge>
                      <span className="font-semibold text-[var(--foreground)]">
                        Simple 3-Step Decision Guide ({selectedSymbol})
                      </span>
                    </div>
                    <button
                      type="button"
                      onClick={() => switchUiMode("pro")}
                      className="text-[11px] font-semibold text-emerald-700 hover:underline dark:text-emerald-400"
                    >
                      Switch to Pro Quant View →
                    </button>
                  </div>

                  <div className="grid grid-cols-1 gap-2.5 sm:grid-cols-3">
                    <div className="rounded-lg border border-[var(--border)] bg-[var(--card)] p-3">
                      <div className="text-[10px] font-semibold uppercase text-[var(--muted-foreground)]">
                        1. Kya Karein? (Action)
                      </div>
                      <div
                        className={`mt-1 text-sm font-bold ${verdictIsBuy
                            ? "text-emerald-700 dark:text-emerald-400"
                            : verdictIsSell
                              ? "text-red-600 dark:text-red-400"
                              : "text-amber-700 dark:text-amber-300"
                          }`}
                      >
                        {proposal.action_plan?.action || verdict?.label || proposal.proposal.stance}
                      </div>
                      <p className="mt-1 text-[11px] text-[var(--muted-foreground)]">
                        {proposal.action_plan?.short_selling.status.startsWith("NO")
                          ? "Beginners: Short selling avoid karein, sirf cash delivery focus rakhein."
                          : proposal.action_plan?.short_selling.verdict || "Clear risk-controlled setup."}
                      </p>
                    </div>

                    <div className="rounded-lg border border-[var(--border)] bg-[var(--card)] p-3">
                      <div className="text-[10px] font-semibold uppercase text-[var(--muted-foreground)]">
                        2. Safety Levels &amp; Profit Goal
                      </div>
                      <div className="mt-1 space-y-0.5 font-mono text-[11px]">
                        <div>
                          Entry:{" "}
                          <strong>
                            {formatMoney(
                              proposal.proposal.suggested_limit_price ?? quote?.price,
                              activeCurrency
                            )}
                          </strong>
                        </div>
                        <div className="text-red-600 dark:text-red-400">
                          Safety Exit (SL):{" "}
                          <strong>{formatMoney(proposal.proposal.stop_loss, activeCurrency)}</strong>
                        </div>
                        <div className="text-emerald-700 dark:text-emerald-400">
                          Target Goal (TP):{" "}
                          <strong>{formatMoney(proposal.proposal.take_profit, activeCurrency)}</strong>
                        </div>
                      </div>
                    </div>

                    <div className="rounded-lg border border-[var(--border)] bg-[var(--card)] p-3">
                      <div className="text-[10px] font-semibold uppercase text-[var(--muted-foreground)]">
                        3. Hold Time &amp; Checklist
                      </div>
                      <div className="mt-1 font-semibold text-[var(--foreground)]">
                        {proposal.action_plan?.hold_duration || horizon.replace("_", " ")}
                      </div>
                      {proposal.pre_trade_checklist && (
                        <div className="mt-1 text-[11px] text-[var(--muted-foreground)]">
                          Passed{" "}
                          <strong className="text-[var(--foreground)]">
                            {proposal.pre_trade_checklist.passes}/{proposal.pre_trade_checklist.total_checks}
                          </strong>{" "}
                          checks ({proposal.pre_trade_checklist.clarity_score}% Clarity).
                        </div>
                      )}
                      {proposal.proposal.suggested_side && (
                        <Button
                          size="sm"
                          className="mt-2 h-7 w-full text-[11px]"
                          onClick={applyProposalToTicket}
                        >
                          Auto-Fill Safe Order →
                        </Button>
                      )}
                    </div>
                  </div>

                  {/* Profit Edge: A+ Setup Grade + 2-Stage Trailing Exit Plan + Session Edge Window */}
                  {(proposal.a_plus_setup || proposal.trailing_exit_plan?.available || proposal.session_edge) && (
                    <div className="mt-3 grid grid-cols-1 gap-2 border-t border-[var(--border)] pt-3 text-xs lg:grid-cols-3">
                      {proposal.a_plus_setup && (
                        <div className="rounded-lg border border-[var(--border)] bg-[var(--surface-alt)] p-2.5">
                          <div className="flex items-center justify-between gap-2">
                            <span className="text-[10px] font-semibold uppercase text-[var(--muted-foreground)]">
                              A+ Setup Filter
                            </span>
                            <Badge
                              variant={
                                proposal.a_plus_setup.grade === "A+"
                                  ? "default"
                                  : proposal.a_plus_setup.grade === "A"
                                    ? "neutral"
                                    : proposal.a_plus_setup.grade === "B" || proposal.a_plus_setup.grade === "WAIT"
                                      ? "warning"
                                      : "danger"
                              }
                            >
                              {proposal.a_plus_setup.grade} · {proposal.a_plus_setup.passed_count}/{proposal.a_plus_setup.total_checks}
                            </Badge>
                          </div>
                          <p className="mt-1 text-[11px] text-[var(--foreground)]">
                            {proposal.a_plus_setup.summary}
                          </p>
                          {proposal.a_plus_setup.checks.length > 0 && (
                            <div className="mt-1.5 flex flex-wrap gap-1">
                              {proposal.a_plus_setup.checks.map((c) => (
                                <span
                                  key={c.label}
                                  title={c.detail}
                                  className={`rounded px-1.5 py-0.5 text-[10px] font-medium ${
                                    c.passed
                                      ? "bg-emerald-500/15 text-emerald-700 dark:text-emerald-300"
                                      : "bg-red-500/10 text-red-600 dark:text-red-400"
                                  }`}
                                >
                                  {c.passed ? "✓" : "✕"} {c.label.split(" ")[0]}
                                </span>
                              ))}
                            </div>
                          )}
                        </div>
                      )}

                      {proposal.trailing_exit_plan?.available && (
                        <div className="rounded-lg border border-[var(--border)] bg-[var(--surface-alt)] p-2.5">
                          <div className="flex items-center justify-between gap-2">
                            <span className="text-[10px] font-semibold uppercase text-[var(--muted-foreground)]">
                              2-Stage Trailing Exit
                            </span>
                            <span className="font-mono text-[10px] font-semibold text-emerald-600 dark:text-emerald-400">
                              TP2 {proposal.trailing_exit_plan.rr_tp2}R
                            </span>
                          </div>
                          <div className="mt-1 space-y-0.5 font-mono text-[11px]">
                            <div>
                              TP1 (50% Book):{" "}
                              <strong className="text-emerald-600 dark:text-emerald-400">
                                {formatMoney(proposal.trailing_exit_plan.tp1_price, activeCurrency)}
                              </strong>{" "}
                              → SL to Breakeven
                            </div>
                            <div>
                              TP2 (50% Run):{" "}
                              <strong className="text-emerald-600 dark:text-emerald-400">
                                {formatMoney(proposal.trailing_exit_plan.tp2_price, activeCurrency)}
                              </strong>
                            </div>
                            <div className="text-[10px] text-[var(--muted-foreground)]">
                              Trail ({proposal.trailing_exit_plan.trailing_indicator}):{" "}
                              <strong>{formatMoney(proposal.trailing_exit_plan.trailing_stop_price, activeCurrency)}</strong>
                            </div>
                          </div>
                        </div>
                      )}

                      {proposal.session_edge && (
                        <div className="rounded-lg border border-[var(--border)] bg-[var(--surface-alt)] p-2.5">
                          <div className="flex items-center justify-between gap-2">
                            <span className="text-[10px] font-semibold uppercase text-[var(--muted-foreground)]">
                              Session Timing Edge
                            </span>
                            <Badge
                              variant={
                                proposal.session_edge.quality === "HIGH"
                                  ? "default"
                                  : proposal.session_edge.quality === "LOW" || proposal.session_edge.quality === "CAUTION"
                                    ? "warning"
                                    : "neutral"
                              }
                            >
                              {proposal.session_edge.quality}
                            </Badge>
                          </div>
                          <div className="mt-1 text-[11px] font-semibold text-[var(--foreground)]">
                            {proposal.session_edge.label}
                          </div>
                          <p className="mt-0.5 text-[11px] text-[var(--muted-foreground)]">
                            {proposal.session_edge.guidance}
                          </p>
                        </div>
                      )}
                    </div>
                  )}
                </CardContent>
              </Card>
            )}

            {/* Main Chart Card with Unified Indicators Selection Menu */}
            <Card
              className={
                chartFullscreen
                  ? "fixed inset-0 z-50 m-0 flex flex-col overflow-y-auto rounded-none border-0 bg-[var(--background)] p-3 sm:p-5"
                  : undefined
              }
            >
              <CardHeader className="flex flex-row flex-wrap items-center justify-between gap-2 border-b border-[var(--border)]">
                <div>
                  <div className="flex flex-wrap items-center gap-2">
                    <CardTitle className="text-base">{selectedSymbol}</CardTitle>
                    {quote && (
                      <Badge
                        variant={
                          quote.status === "ok"
                            ? "default"
                            : quote.status === "delayed"
                              ? "warning"
                              : "danger"
                        }
                      >
                        {quote.is_delayed
                          ? "DELAYED (REAL)"
                          : marketSession?.is_open === false
                            ? "OFFICIAL CLOSE"
                            : "REAL-TIME"}
                        {quote.source ? ` · ${quote.source}` : ""}
                      </Badge>
                    )}
                    {snap?.trend_regime && (
                      <Badge
                        variant={
                          snap.trend_regime.includes("Bullish")
                            ? "default"
                            : snap.trend_regime.includes("Bearish")
                              ? "danger"
                              : "neutral"
                        }
                      >
                        {snap.trend_regime}
                      </Badge>
                    )}
                  </div>
                  <div className="mt-1 flex flex-wrap items-center gap-3 text-xs">
                    <span className="font-mono text-base font-bold">
                      {quote?.price !== null && quote?.price !== undefined
                        ? `${formatMoney(quote.price, quote.currency)} (${quote.currency})`
                        : quote?.error_detail || "Price unavailable"}
                    </span>
                    {quote?.price !== null &&
                      quote?.price !== undefined &&
                      activeCurrency !== "INR" &&
                      activeFxToInr !== null && (
                        <span className="rounded bg-[var(--surface-alt)] px-1.5 py-0.5 font-mono text-[11px] text-[var(--muted-foreground)]">
                          ≈ {formatMoney(quote.price * activeFxToInr, "INR")} INR · 1 {activeCurrency} = ₹
                          {activeFxToInr.toFixed(2)}
                        </span>
                      )}
                    {quote?.change_pct !== null && quote?.change_pct !== undefined && (
                      <span
                        className={`font-mono font-semibold ${quote.change_pct >= 0
                            ? "text-emerald-600 dark:text-emerald-400"
                            : "text-red-600 dark:text-red-400"
                          }`}
                      >
                        {quote.change_pct >= 0 ? "+" : ""}
                        {quote.change_pct.toFixed(2)}%
                      </span>
                    )}
                    <span className="text-[var(--muted-foreground)]">
                      {activeInstrument?.name}
                    </span>
                    {selectedSymbol.startsWith("NSE:") && (
                      <Button
                        size="sm"
                        variant="outline"
                        onClick={() => {
                          const fnoSym = selectedSymbol
                            .slice(4)
                            .replace(/_OPT_REF$/, "")
                            .replace("NIFTY50", "NIFTY");
                          setFnoFocus((prev) => ({ symbol: fnoSym, nonce: (prev?.nonce ?? 0) + 1 }));
                          setActiveTab("quant_lab");
                        }}
                      >
                        NSE Options Chain →
                      </Button>
                    )}
                  </div>
                </div>

                <div className="flex flex-wrap items-center gap-1.5">
                  {uiMode === "beginner" ? (
                    <>
                      {[
                        { id: "5m", label: "5m" },
                        { id: "15m", label: "15m" },
                        { id: "1d", label: "Daily" },
                        { id: "1wk", label: "Weekly" },
                      ].map((tf) => (
                        <button
                          key={tf.id}
                          onClick={() => setTimeframe(tf.id)}
                          className={`rounded px-2.5 py-1 text-xs font-medium ${timeframe === tf.id
                              ? "bg-emerald-600 text-white"
                              : "bg-[var(--muted)] text-[var(--muted-foreground)]"
                            }`}
                        >
                          {tf.label}
                        </button>
                      ))}
                      <Button
                        size="sm"
                        variant="outline"
                        onClick={() => switchUiMode("pro")}
                        className="gap-1 text-[11px]"
                        title="Unlock 30+ chart indicators & lower oscillators"
                      >
                        <SlidersHorizontal className="h-3.5 w-3.5 text-emerald-600 dark:text-emerald-400" />
                        Simple Chart (Pro Tools →)
                      </Button>
                    </>
                  ) : (
                    <>
                      {["5m", "15m", "1h", "4h", "1d", "1wk"].map((tf) => (
                        <button
                          key={tf}
                          onClick={() => setTimeframe(tf)}
                          className={`rounded px-2 py-1 text-xs font-medium ${timeframe === tf
                              ? "bg-emerald-600 text-white"
                              : "bg-[var(--muted)] text-[var(--muted-foreground)]"
                            }`}
                        >
                          {tf}
                        </button>
                      ))}

                      {/* Unified Indicators Selection Menu */}
                      <div className="relative" ref={menuRef}>
                        <Button
                          size="sm"
                          variant={regimeGate ? "default" : "outline"}
                          onClick={() => {
                            const nextGate = !regimeGate;
                            regimeGateRef.current = nextGate;
                            setRegimeGate(nextGate);
                            void engineApi
                              .getIndicators(selectedSymbol, timeframe, {
                                ...c4ConfigRef.current,
                                regime_gate: nextGate,
                              })
                              .then((indRes) => setIndicators(indRes))
                              .catch(() => {});
                          }}
                          title="Layer-1 Regime Gate: Sideways/Choppy regime mein false 4-in-1 trend signals auto-block karein"
                          className="gap-1.5"
                        >
                          <ShieldCheck className="h-3.5 w-3.5" />
                          {regimeGate ? "Regime Gate: ON" : "Regime Gate"}
                        </Button>
                        <Button
                          size="sm"
                          variant={confluence4Only ? "default" : "outline"}
                          onClick={() => {
                            if (confluence4Only) {
                              setConfluence4Only(false);
                              setActiveOverlays(DEFAULT_OVERLAYS);
                              setActiveOscillator("rsi14");
                            } else {
                              setConfluence4Only(true);
                              setActiveOverlays(CONFLUENCE_4IN1_OVERLAYS);
                              setActiveOscillator("macd");
                            }
                            setIndicatorsMenuOpen(false);
                          }}
                          title="All-in-One: Strong Buy/Sell sirf tab dikhega jab 200 EMA + Supertrend + MACD + RSI sab agree hon"
                          className="gap-1.5"
                        >
                          <Sparkles className="h-3.5 w-3.5" />
                          {confluence4Only ? "4-in-1 Filter: ON" : "4-in-1 Confluence"}
                        </Button>
                        <Button
                          size="sm"
                          variant="outline"
                          onClick={() => setIndicatorsMenuOpen((o) => !o)}
                          className="gap-1.5"
                        >
                          <SlidersHorizontal className="h-3.5 w-3.5 text-emerald-600 dark:text-emerald-400" />
                          Indicators ({activeOverlays.length + (activeOscillator === "none" ? 0 : 1)})
                          <ChevronDown className="h-3.5 w-3.5" />
                        </Button>

                        {indicatorsMenuOpen && (
                          <div className="absolute left-0 z-50 mt-2 w-[min(21rem,calc(100vw-2rem))] rounded-xl border border-[var(--border)] bg-[var(--card)] p-3 shadow-xl sm:left-auto sm:right-0 sm:w-80">
                            <div className="flex items-center justify-between border-b border-[var(--border)] pb-2">
                              <span className="text-xs font-bold">Select Chart Indicators</span>
                              <div className="flex gap-2 text-[11px]">
                                <button
                                  onClick={() => {
                                    setConfluence4Only(true);
                                    setActiveOverlays(CONFLUENCE_4IN1_OVERLAYS);
                                    setActiveOscillator("macd");
                                  }}
                                  className="font-medium text-sky-600 hover:underline dark:text-sky-400"
                                >
                                  4-in-1
                                </button>
                                <button
                                  onClick={() =>
                                    setActiveOverlays(OVERLAY_OPTIONS.map((o) => o.id))
                                  }
                                  className="font-medium text-emerald-600 hover:underline dark:text-emerald-400"
                                >
                                  Select All
                                </button>
                                <button
                                  onClick={() => {
                                    setConfluence4Only(false);
                                    setActiveOverlays(DEFAULT_OVERLAYS);
                                    setActiveOscillator("rsi14");
                                  }}
                                  className="text-[var(--muted-foreground)] hover:underline"
                                >
                                  Reset
                                </button>
                              </div>
                            </div>

                            <div className="mt-2">
                              <input
                                type="text"
                                value={indicatorSearch}
                                onChange={(e) => setIndicatorSearch(e.target.value)}
                                placeholder="Search Groww indicators (e.g. SMA, Super, Alligator, KST)..."
                                className="w-full rounded-md border border-[var(--border)] bg-[var(--surface-alt)] px-2.5 py-1 text-[11px]"
                              />
                            </div>

                            <div className="mt-2.5 max-h-56 space-y-1 overflow-y-auto pr-1">
                              <div className="text-[10px] font-semibold uppercase tracking-wider text-[var(--muted-foreground)]">
                                Price Chart Overlays ({OVERLAY_OPTIONS.length})
                              </div>
                              {OVERLAY_OPTIONS.filter(
                                (o) =>
                                  !indicatorSearch.trim() ||
                                  o.label.toLowerCase().includes(indicatorSearch.toLowerCase()) ||
                                  o.hint.toLowerCase().includes(indicatorSearch.toLowerCase())
                              ).map((opt) => {
                                const checked = activeOverlays.includes(opt.id);
                                return (
                                  <label
                                    key={opt.id}
                                    className="flex cursor-pointer items-start gap-2 rounded-md px-2 py-1 hover:bg-[var(--muted)]"
                                  >
                                    <input
                                      type="checkbox"
                                      checked={checked}
                                      onChange={() => toggleOverlay(opt.id)}
                                      className="mt-0.5 accent-emerald-600"
                                    />
                                    <div className="leading-tight">
                                      <div className="text-xs font-medium">{opt.label}</div>
                                      <div className="text-[10px] text-[var(--muted-foreground)]">
                                        {opt.hint}
                                      </div>
                                    </div>
                                  </label>
                                );
                              })}
                            </div>

                            <div className="mt-3 border-t border-[var(--border)] pt-2.5">
                              <label className="mb-1 block text-[10px] font-semibold uppercase tracking-wider text-[var(--muted-foreground)]">
                                Lower Oscillator Sub-Chart ({OSCILLATOR_OPTIONS.length - 1} studies)
                              </label>
                              <select
                                value={activeOscillator}
                                onChange={(e) =>
                                  setActiveOscillator(e.target.value as OscillatorId)
                                }
                                className="w-full rounded-md border border-[var(--border)] bg-[var(--surface-alt)] px-2.5 py-1.5 text-xs"
                              >
                                {OSCILLATOR_OPTIONS.filter(
                                  (o) =>
                                    o.id === "none" ||
                                    o.id === activeOscillator ||
                                    !indicatorSearch.trim() ||
                                    o.label.toLowerCase().includes(indicatorSearch.toLowerCase())
                                ).map((osc) => (
                                  <option key={osc.id} value={osc.id}>
                                    {osc.label}
                                  </option>
                                ))}
                              </select>
                            </div>
                          </div>
                        )}
                      </div>
                    </>
                  )}

                  <Button
                    size="sm"
                    variant="ghost"
                    onClick={() => loadMarketAndVerdict(selectedSymbol, timeframe, horizon, true)}
                    disabled={loadingMarket}
                  >
                    <RefreshCw className={`h-3.5 w-3.5 ${loadingMarket ? "animate-spin" : ""}`} />
                  </Button>
                </div>
              </CardHeader>

              <CardContent className="space-y-3 pt-4">
                {/* Clickable Day Session Stats Strip */}
                <div className="grid grid-cols-2 gap-2 text-xs sm:grid-cols-5">
                  {[
                    ["Open", quote?.open_price, "Aaj market khulne par sabse pehla trade kis price par hua."],
                    ["Day High", quote?.day_high, "Aaj ke poore din mein price sabse upar kis level tak gaya."],
                    ["Day Low", quote?.day_low, "Aaj ke poore din mein price sabse neeche kis level tak gira."],
                    ["Prev Close", quote?.prev_close, "Pichhle trading day ke end mein final closing price."],
                    ["Volume", quote?.volume, "Aaj ab tak kitne shares/units buy aur sell hue (zyada volume = strong interest)."],
                  ].map(([label, val, help]) => (
                    <button
                      key={String(label)}
                      type="button"
                      onClick={() =>
                        setStatHint((cur) =>
                          cur?.label === String(label)
                            ? null
                            : { label: String(label), text: String(help) }
                        )
                      }
                      title="Click to understand"
                      className="rounded-md border border-[var(--border)] bg-[var(--surface-alt)] px-2.5 py-1.5 text-left transition hover:border-emerald-600/50"
                    >
                      <div className="text-[10px] text-[var(--muted-foreground)]">{String(label)}</div>
                      <div className="font-mono font-semibold">
                        {val !== null && val !== undefined ? Number(val).toLocaleString() : "—"}
                      </div>
                    </button>
                  ))}
                </div>
                {statHint && (
                  <div className="flex items-center justify-between gap-2 rounded-lg border border-emerald-600/30 bg-emerald-500/5 px-3 py-1.5 text-[11px]">
                    <span>
                      <strong className="text-emerald-700">{statHint.label}:</strong> {statHint.text}
                    </span>
                    <button
                      type="button"
                      onClick={() => setStatHint(null)}
                      className="font-semibold text-[var(--muted-foreground)] hover:text-[var(--foreground)]"
                    >
                      ✕
                    </button>
                  </div>
                )}

                {uiMode === "beginner" && (
                  <div className="flex flex-wrap items-center justify-between gap-2 rounded-lg border border-sky-500/30 bg-sky-500/5 px-3 py-1.5 text-[11px]">
                    <span className="text-[var(--foreground)]">
                      <strong>Simple Chart Guide:</strong> Blue Line = 20-Day Trend · ▲ Green / ▼ Red = AI Signals · Dashed Lines = Floor (Support) &amp; Ceiling (Resistance)
                    </span>
                    <span className="font-mono text-[10px] text-[var(--muted-foreground)]">
                      Extra noise hidden
                    </span>
                  </div>
                )}

                {indicators?.confluence_4in1 && (
                  <div className="space-y-2 rounded-lg border border-[var(--border)] bg-[var(--surface-alt)] px-3 py-2 text-[11px]">
                    <div className="flex flex-wrap items-center justify-between gap-2">
                      <div className="flex flex-wrap items-center gap-1.5">
                        <span className="font-semibold text-[var(--foreground)]">4-in-1 Sync:</span>
                        <Badge
                          variant={
                            indicators.confluence_4in1.signal === "STRONG BUY"
                              ? "default"
                              : indicators.confluence_4in1.signal === "STRONG SELL"
                                ? "danger"
                                : "warning"
                          }
                        >
                          {indicators.confluence_4in1.signal}
                        </Badge>
                        {indicators.regime && (
                          <Badge
                            variant={
                              indicators.regime.is_choppy_or_crash
                                ? "warning"
                                : indicators.regime.state === "TRENDING_BULL"
                                  ? "default"
                                  : "danger"
                            }
                            title={`Bull ${indicators.regime.state_probs.trending_bull}% · Bear ${indicators.regime.state_probs.trending_bear}% · Chop ${indicators.regime.state_probs.sideways_chop}% · VolShock ${indicators.regime.state_probs.high_vol_crash}%`}
                          >
                            Regime: {indicators.regime.state.replace("_", " ")}
                          </Badge>
                        )}
                        {indicators.confluence_4in1.conditions.map((c) => (
                          <span
                            key={c.id}
                            title={`${c.name}: ${c.value}`}
                            className={`rounded border px-1.5 py-0.5 font-mono text-[10px] font-semibold ${
                              c.buy_passed
                                ? "border-emerald-600/40 bg-emerald-500/10 text-emerald-700 dark:text-emerald-300"
                                : c.sell_passed
                                  ? "border-red-600/40 bg-red-500/10 text-red-700 dark:text-red-300"
                                  : "border-[var(--border)] bg-[var(--card)] text-[var(--muted-foreground)]"
                            }`}
                          >
                            {c.buy_passed ? "▲" : c.sell_passed ? "▼" : "•"}{" "}
                            {c.id === "ema200"
                              ? `${indicators.confluence_4in1?.params?.ema_len ?? 200} EMA`
                              : c.id === "supertrend"
                                ? `ST(${indicators.confluence_4in1?.params?.st_period ?? 10},${indicators.confluence_4in1?.params?.st_mult ?? 3})`
                                : c.id === "macd"
                                  ? "MACD"
                                  : `RSI ${indicators.confluence_4in1?.params?.rsi_buy ?? 55}/${indicators.confluence_4in1?.params?.rsi_sell ?? 45}`}
                          </span>
                        ))}
                      </div>
                      <div className="flex flex-wrap items-center gap-2">
                        <button
                          type="button"
                          onClick={() => setC4SettingsOpen((v) => !v)}
                          className="font-semibold text-sky-700 hover:underline dark:text-sky-400"
                        >
                          {c4SettingsOpen ? "Hide Tuning" : "Tune / Pine Script"}
                        </button>
                        <button
                          type="button"
                          onClick={() => {
                            setConfluence4Only(true);
                            setActiveOverlays(CONFLUENCE_4IN1_OVERLAYS);
                            setActiveOscillator("macd");
                            setActiveTab("backtest");
                            void handleRunBacktest("supertrend_macd_rsi_ema200", false);
                          }}
                          className="font-semibold text-emerald-700 hover:underline dark:text-emerald-400"
                        >
                          Backtest 4-in-1 →
                        </button>
                      </div>
                    </div>

                    {c4SettingsOpen && (
                      <div className="space-y-2 border-t border-[var(--border)] pt-2">
                        <div className="flex flex-wrap items-center gap-1.5">
                          <span className="text-[10px] font-semibold uppercase text-[var(--muted-foreground)]">
                            Timeframe Presets:
                          </span>
                          {[
                            {
                              label: "5m/15m Intraday (Strict 55/45)",
                              cfg: { ema_len: 200, st_period: 10, st_mult: 3.0, rsi_buy: 55, rsi_sell: 45 },
                            },
                            {
                              label: "1H/1D Swing (Balanced 50/50)",
                              cfg: { ema_len: 200, st_period: 10, st_mult: 3.0, rsi_buy: 50, rsi_sell: 50 },
                            },
                            {
                              label: "Fast EMA50 (ST 2.5)",
                              cfg: { ema_len: 50, st_period: 10, st_mult: 2.5, rsi_buy: 50, rsi_sell: 50 },
                            },
                          ].map((preset) => (
                            <button
                              key={preset.label}
                              type="button"
                              onClick={() => {
                                c4ConfigRef.current = preset.cfg;
                                setC4Config(preset.cfg);
                                setConfluence4Only(true);
                                setActiveOverlays(CONFLUENCE_4IN1_OVERLAYS);
                                setActiveOscillator("macd");
                                void engineApi
                                  .getIndicators(selectedSymbol, timeframe, preset.cfg)
                                  .then((indRes) => setIndicators(indRes))
                                  .catch(() => {});
                              }}
                              className="rounded border border-[var(--border)] bg-[var(--card)] px-2 py-0.5 text-[10px] font-medium hover:border-emerald-600"
                            >
                              {preset.label}
                            </button>
                          ))}
                        </div>

                        <div className="grid grid-cols-2 gap-2 sm:grid-cols-6">
                          <div>
                            <label className="text-[10px] text-[var(--muted-foreground)]">EMA Len</label>
                            <input
                              type="number"
                              min={10}
                              max={300}
                              value={c4Config.ema_len}
                              onChange={(e) =>
                                setC4Config((p) => ({ ...p, ema_len: Math.max(10, Number(e.target.value) || 200) }))
                              }
                              className="w-full rounded border border-[var(--border)] bg-[var(--card)] px-2 py-1 font-mono text-[11px]"
                            />
                          </div>
                          <div>
                            <label className="text-[10px] text-[var(--muted-foreground)]">ST ATR</label>
                            <input
                              type="number"
                              min={3}
                              max={50}
                              value={c4Config.st_period}
                              onChange={(e) =>
                                setC4Config((p) => ({ ...p, st_period: Math.max(3, Number(e.target.value) || 10) }))
                              }
                              className="w-full rounded border border-[var(--border)] bg-[var(--card)] px-2 py-1 font-mono text-[11px]"
                            />
                          </div>
                          <div>
                            <label className="text-[10px] text-[var(--muted-foreground)]">ST Factor</label>
                            <input
                              type="number"
                              step="0.5"
                              min={0.5}
                              max={10}
                              value={c4Config.st_mult}
                              onChange={(e) =>
                                setC4Config((p) => ({ ...p, st_mult: Math.max(0.5, Number(e.target.value) || 3) }))
                              }
                              className="w-full rounded border border-[var(--border)] bg-[var(--card)] px-2 py-1 font-mono text-[11px]"
                            />
                          </div>
                          <div>
                            <label className="text-[10px] text-[var(--muted-foreground)]">RSI Buy &gt;</label>
                            <input
                              type="number"
                              min={40}
                              max={85}
                              value={c4Config.rsi_buy}
                              onChange={(e) =>
                                setC4Config((p) => ({ ...p, rsi_buy: Math.max(40, Number(e.target.value) || 55) }))
                              }
                              className="w-full rounded border border-[var(--border)] bg-[var(--card)] px-2 py-1 font-mono text-[11px]"
                            />
                          </div>
                          <div>
                            <label className="text-[10px] text-[var(--muted-foreground)]">RSI Sell &lt;</label>
                            <input
                              type="number"
                              min={15}
                              max={60}
                              value={c4Config.rsi_sell}
                              onChange={(e) =>
                                setC4Config((p) => ({ ...p, rsi_sell: Math.min(60, Number(e.target.value) || 45) }))
                              }
                              className="w-full rounded border border-[var(--border)] bg-[var(--card)] px-2 py-1 font-mono text-[11px]"
                            />
                          </div>
                          <div className="flex items-end gap-1">
                            <Button
                              size="sm"
                              onClick={() => {
                                c4ConfigRef.current = c4Config;
                                setConfluence4Only(true);
                                setActiveOverlays(CONFLUENCE_4IN1_OVERLAYS);
                                setActiveOscillator("macd");
                                void engineApi
                                  .getIndicators(selectedSymbol, timeframe, c4Config)
                                  .then((indRes) => setIndicators(indRes))
                                  .catch(() => {});
                              }}
                              className="w-full text-[11px]"
                            >
                              Apply
                            </Button>
                          </div>
                        </div>

                        <div className="flex flex-wrap items-center justify-between gap-2 pt-1">
                          <span className="text-[10px] text-[var(--muted-foreground)]">
                            TradingView Pine Script v5 bhi inhi exact settings ke saath copy kar sakte hain:
                          </span>
                          <Button
                            size="sm"
                            variant="outline"
                            onClick={() => {
                              const pine = `//@version=5
indicator("4-in-1 Confluence (Supertrend + MACD + RSI + ${c4Config.ema_len} EMA)", overlay=true)
emaLen = input.int(${c4Config.ema_len}, "EMA Trend Length")
stAtr = input.int(${c4Config.st_period}, "Supertrend ATR")
stFactor = input.float(${c4Config.st_mult}, "Supertrend Factor", step=0.1)
rsiBuy = input.float(${c4Config.rsi_buy}, "RSI Strong Buy Min")
rsiSell = input.float(${c4Config.rsi_sell}, "RSI Strong Sell Max")
emaTrend = ta.ema(close, emaLen)
[stLine, stDir] = ta.supertrend(stFactor, stAtr)
[macdLine, sigLine, _] = ta.macd(close, 12, 26, 9)
rsiVal = ta.rsi(close, 14)
strongBuy = close > emaTrend and stDir < 0 and macdLine > sigLine and rsiVal > rsiBuy
strongSell = close < emaTrend and stDir > 0 and macdLine < sigLine and rsiVal < rsiSell
plot(emaTrend, title="EMA", color=color.indigo, linewidth=2)
plot(stLine, title="Supertrend", color=stDir < 0 ? color.green : color.red, linewidth=2)
plotshape(strongBuy and not strongBuy[1], style=shape.labelup, location=location.belowbar, color=color.green, textcolor=color.white, text="STRONG BUY", size=size.small)
plotshape(strongSell and not strongSell[1], style=shape.labeldown, location=location.abovebar, color=color.red, textcolor=color.white, text="STRONG SELL", size=size.small)
alertcondition(strongBuy and not strongBuy[1], title="Strong Buy", message="{{ticker}} Strong Buy")
alertcondition(strongSell and not strongSell[1], title="Strong Sell", message="{{ticker}} Strong Sell")`;
                              void navigator.clipboard?.writeText(pine).then(() => {
                                setPineCopied(true);
                                setTimeout(() => setPineCopied(false), 2500);
                              });
                            }}
                          >
                            {pineCopied ? "✅ Pine Script Copied!" : "Copy Pine Script v5"}
                          </Button>
                        </div>
                      </div>
                    )}
                  </div>
                )}

                <CandlestickChart
                  bars={series?.bars || []}
                  liveBar={liveBar}
                  theme={theme}
                  snapshot={snap}
                  overlays={indicators?.overlays}
                  oscillators={indicators?.oscillators}
                  signals={
                    confluence4Only
                      ? indicators?.strong_signals || indicators?.signals
                      : indicators?.signals
                  }
                  strongOnlySignals={confluence4Only}
                  supportLevel={snap?.support_1}
                  resistanceLevel={snap?.resistance_1}
                  fib382={snap?.fib_382}
                  fib500={snap?.fib_500}
                  fib618={snap?.fib_618}
                  stopLoss={proposal?.proposal.stop_loss}
                  takeProfit={proposal?.proposal.take_profit}
                  activeOverlays={activeOverlays}
                  activeOscillator={activeOscillator}
                  onToggleOverlay={toggleOverlay}
                  unavailableReason={series?.error_detail}
                  isFullscreen={chartFullscreen}
                  onToggleFullscreen={() => setChartFullscreen((f) => !f)}
                />

                {/* Comprehensive Real Market Stats & Fundamentals Panel */}
                {fundamentals && Object.keys(fundamentals).length > 0 && (
                  <div className="space-y-2.5 border-t border-[var(--border)] pt-3 text-xs">
                    <div className="flex flex-wrap items-center justify-between gap-2">
                      <span className="text-[11px] font-bold uppercase tracking-wider text-[var(--muted-foreground)]">
                        Real Market Stats &amp; Fundamentals ({selectedSymbol})
                      </span>
                      {typeof fundamentals.recommendation_key === "string" && (
                        <Badge
                          variant={
                            fundamentals.recommendation_key.includes("buy")
                              ? "default"
                              : fundamentals.recommendation_key.includes("sell")
                                ? "danger"
                                : "warning"
                          }
                          className="text-[10px] uppercase"
                        >
                          Analyst Consensus: {fundamentals.recommendation_key.replace(/_/g, " ")}
                        </Badge>
                      )}
                    </div>

                    <div className="grid grid-cols-2 gap-2 sm:grid-cols-4 lg:grid-cols-6">
                      {[
                        ["Sector", fundamentals.sector],
                        ["Industry", fundamentals.industry],
                        [
                          "Market Cap",
                          typeof fundamentals.market_cap === "number"
                            ? activeCurrency === "INR"
                              ? fundamentals.market_cap >= 1e12
                                ? `₹${(fundamentals.market_cap / 1e12).toFixed(2)} L Cr`
                                : `₹${Math.round(fundamentals.market_cap / 1e7).toLocaleString("en-IN")} Cr`
                              : fundamentals.market_cap >= 1e12
                                ? `${(fundamentals.market_cap / 1e12).toFixed(2)}T`
                                : `${(fundamentals.market_cap / 1e9).toFixed(2)}B`
                            : fundamentals.market_cap,
                        ],
                        [
                          "P/E (TTM)",
                          typeof fundamentals.pe_trailing === "number"
                            ? fundamentals.pe_trailing.toFixed(2)
                            : fundamentals.pe_trailing,
                        ],
                        [
                          "P/B Ratio",
                          typeof fundamentals.price_to_book === "number"
                            ? fundamentals.price_to_book.toFixed(2)
                            : fundamentals.price_to_book,
                        ],
                        [
                          "EPS (TTM)",
                          typeof fundamentals.eps_trailing === "number"
                            ? formatMoney(fundamentals.eps_trailing, activeCurrency)
                            : fundamentals.eps_trailing,
                        ],
                        [
                          "ROE %",
                          typeof fundamentals.return_on_equity === "number"
                            ? `${(fundamentals.return_on_equity * 100).toFixed(1)}%`
                            : fundamentals.return_on_equity,
                        ],
                        [
                          "Profit Margin",
                          typeof fundamentals.profit_margins === "number"
                            ? `${(fundamentals.profit_margins * 100).toFixed(1)}%`
                            : fundamentals.profit_margins,
                        ],
                        [
                          "Debt / Equity",
                          typeof fundamentals.debt_to_equity === "number"
                            ? fundamentals.debt_to_equity.toFixed(2)
                            : fundamentals.debt_to_equity,
                        ],
                        [
                          "Div Yield",
                          typeof fundamentals.dividend_yield === "number"
                            ? `${(fundamentals.dividend_yield > 0.25 ? fundamentals.dividend_yield : fundamentals.dividend_yield * 100).toFixed(2)}%`
                            : fundamentals.dividend_yield,
                        ],
                        [
                          "Beta / 30D Vol",
                          typeof fundamentals.beta === "number"
                            ? fundamentals.beta.toFixed(2)
                            : typeof fundamentals.volatility_30d_pct === "number"
                              ? `${fundamentals.volatility_30d_pct.toFixed(1)}% vol`
                              : undefined,
                        ],
                        [
                          "52W High / Low",
                          typeof fundamentals.fifty_two_week_high === "number" &&
                            typeof fundamentals.fifty_two_week_low === "number"
                            ? `${formatMoney(fundamentals.fifty_two_week_high, activeCurrency)} / ${formatMoney(fundamentals.fifty_two_week_low, activeCurrency)}`
                            : typeof fundamentals.fifty_two_week_high === "number"
                              ? formatMoney(fundamentals.fifty_two_week_high, activeCurrency)
                              : undefined,
                        ],
                        [
                          "Analyst Target",
                          typeof fundamentals.target_mean_price === "number" && quote?.price
                            ? `${formatMoney(fundamentals.target_mean_price, activeCurrency)} (${(((fundamentals.target_mean_price - quote.price) / quote.price) * 100) >= 0 ? "+" : ""}${(((fundamentals.target_mean_price - quote.price) / quote.price) * 100).toFixed(1)}%)`
                            : typeof fundamentals.target_mean_price === "number"
                              ? formatMoney(fundamentals.target_mean_price, activeCurrency)
                              : undefined,
                        ],
                      ]
                        .filter(([, val]) => val !== undefined && val !== null && val !== "")
                        .map(([label, val]) => (
                          <div
                            key={String(label)}
                            className="rounded-md border border-[var(--border)] bg-[var(--surface-alt)] px-2.5 py-1.5"
                          >
                            <div className="text-[10px] text-[var(--muted-foreground)]">{String(label)}</div>
                            <div className="truncate font-mono font-semibold" title={String(val)}>
                              {String(val)}
                            </div>
                          </div>
                        ))}
                    </div>

                    {typeof fundamentals.fifty_two_week_high === "number" &&
                      typeof fundamentals.fifty_two_week_low === "number" &&
                      quote?.price &&
                      fundamentals.fifty_two_week_high > fundamentals.fifty_two_week_low && (() => {
                        const lo = fundamentals.fifty_two_week_low as number;
                        const hi = fundamentals.fifty_two_week_high as number;
                        const pos = Math.max(0, Math.min(100, ((quote.price - lo) / (hi - lo)) * 100));
                        return (
                          <div className="rounded-md border border-[var(--border)] bg-[var(--surface-alt)] px-3 py-2 text-[11px]">
                            <div className="mb-1 flex items-center justify-between font-mono text-[10px] text-[var(--muted-foreground)]">
                              <span>52W Low: {formatMoney(lo, activeCurrency)}</span>
                              <span className="font-semibold text-[var(--foreground)]">
                                Current Position in 52W Range: {pos.toFixed(0)}%
                              </span>
                              <span>52W High: {formatMoney(hi, activeCurrency)}</span>
                            </div>
                            <div className="relative h-2 w-full rounded-full bg-[var(--muted)]">
                              <div
                                className="h-2 rounded-full bg-emerald-600"
                                style={{ width: `${pos}%` }}
                              />
                            </div>
                          </div>
                        );
                      })()}
                  </div>
                )}
              </CardContent>
            </Card>

            {/* Lower Workbench Tabs */}
            <Card>
              <CardHeader className="border-b border-[var(--border)] pb-3">
                <div className="flex flex-wrap gap-2">
                  {[
                    { id: "ai", label: "AI Verdict & Checklist", icon: Bot },
                    { id: "guided", label: "AI Q&A Advisor", icon: Sparkles },
                    { id: "scanner", label: "AI Market Scanner", icon: Radar },
                    { id: "quant_lab", label: "Quant Lab (Pairs & Options)", icon: GitCompareArrows },
                    ...(uiMode === "pro"
                      ? [{ id: "indicators", label: `All Indicators (${scoreboard.length})`, icon: SlidersHorizontal }]
                      : []),
                    { id: "backtest", label: "Backtester", icon: FlaskConical },
                    { id: "portfolio", label: "Portfolio & Exit Advisor", icon: Wallet },
                    ...(uiMode === "pro"
                      ? [{ id: "audit", label: "Audit Log", icon: ShieldAlert }]
                      : []),
                  ].map((tab) => {
                    const Icon = tab.icon;
                    return (
                      <Button
                        key={tab.id}
                        size="sm"
                        variant={activeTab === tab.id ? "default" : "secondary"}
                        onClick={() => {
                          const nextTab = tab.id as WorkspaceTab;
                          setActiveTab(nextTab);
                          if (nextTab === "scanner" && (!scanResult || scanResult.country !== selectedCountry)) {
                            void handleRunMarketScan();
                          }
                        }}
                      >
                        <Icon className="h-3.5 w-3.5" />
                        {tab.label}
                      </Button>
                    );
                  })}
                </div>
              </CardHeader>

              <CardContent className="pt-4">
                {activeTab === "quant_lab" && (
                  <QuantLabPanel
                    selectedSymbol={selectedSymbol}
                    selectedCountry={selectedCountry}
                    liveSpot={quote?.price}
                    liveHv20={indicators?.snapshot?.hv20}
                    executionMode={executionMode}
                    liveReady={liveReady}
                    fnoFocus={fnoFocus}
                    onOrderExecuted={() => {
                      void refreshAccountState();
                    }}
                    onSelectSymbol={(sym) => {
                      setSelectedSymbol(sym);
                    }}
                  />
                )}

                {activeTab === "guided" && (
                  <GuidedAdvisorPanel
                    portfolio={portfolio}
                    defaultMarket={selectedCountry}
                    onSelectOpportunity={(opp) => {
                      loadOpportunityToTicket(opp);
                    }}
                  />
                )}

                {activeTab === "ai" && (
                  <div className="space-y-4">
                    <div className="flex flex-wrap items-center justify-between gap-2">
                      <div className="flex items-center gap-2">
                        {(["intraday", "swing", "long_term"] as const).map((h) => (
                          <button
                            key={h}
                            onClick={() => setHorizon(h)}
                            className={`rounded-md px-2.5 py-1 text-xs font-medium ${horizon === h
                                ? "bg-emerald-600 text-white"
                                : "bg-[var(--muted)] text-[var(--muted-foreground)]"
                              }`}
                          >
                            {h.replace("_", " ")}
                          </button>
                        ))}
                      </div>
                      <div className="flex flex-wrap items-center gap-2">
                        <div className="flex items-center rounded-md border border-[var(--border)] bg-[var(--surface-alt)] p-0.5 text-[11px]">
                          {(
                            [
                              { id: "risk_budget", label: "1.5% Risk" },
                              { id: "half_kelly", label: "Half-Kelly AI" },
                            ] as const
                          ).map((sm) => (
                            <button
                              key={sm.id}
                              type="button"
                              onClick={() => {
                                sizingModeRef.current = sm.id;
                                setSizingMode(sm.id);
                                void loadMarketAndVerdict(selectedSymbol, timeframe, horizon, true);
                              }}
                              className={`rounded px-2 py-0.5 font-semibold transition ${
                                sizingMode === sm.id
                                  ? "bg-emerald-600 text-white"
                                  : "text-[var(--muted-foreground)] hover:text-[var(--foreground)]"
                              }`}
                            >
                              {sm.label}
                            </button>
                          ))}
                        </div>
                        <Button
                          size="sm"
                          onClick={() => loadMarketAndVerdict(selectedSymbol, timeframe, horizon, true)}
                          disabled={loadingAi}
                        >
                          {loadingAi ? "Analyzing..." : "Refresh Real-Time Verdict"}
                        </Button>
                      </div>
                    </div>

                    {indicators?.confluence_4in1 && (
                      <div className="space-y-2.5 rounded-lg border border-[var(--border)] bg-[var(--surface-alt)] p-3 text-xs">
                        <div className="flex flex-wrap items-center justify-between gap-2">
                          <div>
                            <div className="font-semibold">
                              All-in-One Custom Confluence (Supertrend + MACD + RSI + 200 EMA)
                            </div>
                            <div className="text-[11px] text-[var(--muted-foreground)]">
                              Strong Buy/Sell sirf tab aata hai jab 4/4 conditions ek saath match hon · Buy {indicators.confluence_4in1.buy_score}/4 · Sell {indicators.confluence_4in1.sell_score}/4
                            </div>
                          </div>
                          <div className="flex flex-wrap items-center gap-1.5">
                            <Badge
                              variant={
                                indicators.confluence_4in1.signal === "STRONG BUY"
                                  ? "default"
                                  : indicators.confluence_4in1.signal === "STRONG SELL"
                                    ? "danger"
                                    : "warning"
                              }
                            >
                              {indicators.confluence_4in1.signal}
                            </Badge>
                            <Button
                              size="sm"
                              variant="outline"
                              onClick={() => {
                                setActiveOverlays(CONFLUENCE_4IN1_OVERLAYS);
                                setActiveOscillator("macd");
                              }}
                            >
                              Plot on Chart
                            </Button>
                            <Button
                              size="sm"
                              variant="secondary"
                              onClick={() => {
                                setActiveTab("backtest");
                                void handleRunBacktest("supertrend_macd_rsi_ema200", false);
                              }}
                            >
                              Backtest 4-in-1 Combo
                            </Button>
                          </div>
                        </div>
                        <div className="grid grid-cols-1 gap-2 sm:grid-cols-2 lg:grid-cols-4">
                          {indicators.confluence_4in1.conditions.map((cond) => (
                            <div
                              key={cond.id}
                              className={`rounded-md border p-2 ${
                                cond.buy_passed
                                  ? "border-emerald-500/40 bg-emerald-500/5"
                                  : cond.sell_passed
                                    ? "border-red-500/40 bg-red-500/5"
                                    : "border-[var(--border)] bg-[var(--card)]"
                              }`}
                            >
                              <div className="flex items-center justify-between gap-1 text-[11px] font-semibold">
                                <span>{cond.name}</span>
                                <span>
                                  {cond.buy_passed ? "✅ BUY" : cond.sell_passed ? "🔻 SELL" : "⏳ WAIT"}
                                </span>
                              </div>
                              <div className="mt-1 font-mono text-[11px] text-[var(--foreground)]">
                                {cond.value}
                              </div>
                              <div className="mt-0.5 text-[10px] text-[var(--muted-foreground)]">
                                Buy: {cond.rule_buy} · Sell: {cond.rule_sell}
                              </div>
                            </div>
                          ))}
                        </div>
                      </div>
                    )}

                    {proposal ? (
                      <div className="space-y-3 rounded-lg border border-[var(--border)] bg-[var(--surface-alt)] p-4">
                        <div className="flex flex-wrap items-center justify-between gap-2">
                          <div className="flex items-center gap-2">
                            <Badge
                              variant={
                                verdictIsBuy ? "default" : verdictIsSell ? "danger" : "warning"
                              }
                            >
                              {verdict?.label || proposal.proposal.stance}
                            </Badge>
                            <span className="text-xs">
                              Confidence: {(proposal.proposal.confidence * 100).toFixed(0)}%
                            </span>
                            <Badge variant="neutral">{proposal.model_provider}</Badge>
                          </div>
                          {proposal.proposal.suggested_side && (
                            <Button size="sm" variant="outline" onClick={applyProposalToTicket}>
                              Load into Paper Ticket
                            </Button>
                          )}
                        </div>

                        {proposal.proposal.suggested_side && (
                          <div className="grid grid-cols-3 gap-2 text-xs">
                            <div className="rounded border border-[var(--border)] bg-[var(--card)] p-2">
                              <div className="text-[10px] text-[var(--muted-foreground)]">Entry Ref</div>
                              <div className="font-mono font-semibold">
                                {proposal.proposal.suggested_limit_price ?? "Market"}
                              </div>
                            </div>
                            <div className="rounded border border-red-500/30 bg-red-500/5 p-2">
                              <div className="text-[10px] text-red-600 dark:text-red-300">
                                Stop Loss (Charted)
                              </div>
                              <div className="font-mono font-semibold text-red-600 dark:text-red-400">
                                {proposal.proposal.stop_loss ?? "—"}
                              </div>
                            </div>
                            <div className="rounded border border-emerald-500/30 bg-emerald-500/5 p-2">
                              <div className="text-[10px] text-emerald-700 dark:text-emerald-300">
                                Take Profit (Charted)
                              </div>
                              <div className="font-mono font-semibold text-emerald-700 dark:text-emerald-400">
                                {proposal.proposal.take_profit ?? "—"}
                              </div>
                            </div>
                          </div>
                        )}

                        {proposal.action_plan && (
                          <div className="space-y-2 rounded-lg border border-emerald-600/30 bg-[var(--card)] p-3 text-xs">
                            <div className="flex flex-wrap items-center justify-between gap-2">
                              <div className="flex flex-wrap items-center gap-2">
                                <span className="font-bold text-[var(--foreground)]">
                                  AI Action Plan (Quantity, Hold Time &amp; Short Selling)
                                </span>
                                {proposal.action_plan.currency_context && (
                                  <Badge variant="neutral" className="font-mono text-[10px]">
                                    {proposal.action_plan.currency_context.instrument_currency} ·{" "}
                                    {proposal.action_plan.currency_context.pair_label}
                                  </Badge>
                                )}
                              </div>
                              <Badge
                                variant={
                                  proposal.action_plan.action.startsWith("BUY")
                                    ? "default"
                                    : proposal.action_plan.action.includes("SELL")
                                      ? "danger"
                                      : "warning"
                                }
                              >
                                {proposal.action_plan.action}
                              </Badge>
                            </div>

                            <div className="grid grid-cols-2 gap-2 sm:grid-cols-4">
                              <div className="rounded border border-[var(--border)] bg-[var(--surface-alt)] p-2">
                                <div className="text-[10px] text-[var(--muted-foreground)]">Recommended Qty</div>
                                <div className="font-mono text-sm font-bold text-[var(--foreground)]">
                                  {proposal.action_plan.recommended_quantity} units
                                </div>
                                <div className="text-[10px] text-[var(--muted-foreground)]">
                                  Cap:{" "}
                                  {formatMoney(
                                    proposal.action_plan.capital_required,
                                    proposal.action_plan.currency_context?.instrument_currency || activeCurrency
                                  )}{" "}
                                  ({proposal.action_plan.portfolio_allocation_pct}%)
                                </div>
                                {proposal.action_plan.capital_required_account != null &&
                                  proposal.action_plan.currency_context &&
                                  proposal.action_plan.currency_context.instrument_currency !==
                                  proposal.action_plan.currency_context.account_currency && (
                                    <div className="font-mono text-[10px] text-[var(--muted-foreground)]">
                                      ≈{" "}
                                      {formatMoney(
                                        proposal.action_plan.capital_required_account,
                                        proposal.action_plan.currency_context.account_currency
                                      )}{" "}
                                      {proposal.action_plan.currency_context.account_currency}
                                    </div>
                                  )}
                              </div>
                              <div className="rounded border border-[var(--border)] bg-[var(--surface-alt)] p-2">
                                <div className="text-[10px] text-[var(--muted-foreground)]">Hold Duration</div>
                                <div className="font-semibold text-[var(--foreground)]">
                                  {proposal.action_plan.hold_duration}
                                </div>
                              </div>
                              <div className="rounded border border-[var(--border)] bg-[var(--surface-alt)] p-2">
                                <div className="text-[10px] text-[var(--muted-foreground)]">Risk / Reward Est.</div>
                                <div className="font-mono font-semibold">
                                  <span className="text-red-600">
                                    -
                                    {formatMoney(
                                      proposal.action_plan.max_loss_at_sl,
                                      proposal.action_plan.currency_context?.instrument_currency || activeCurrency
                                    )}
                                  </span>
                                  {" / "}
                                  <span className="text-emerald-700">
                                    +
                                    {formatMoney(
                                      proposal.action_plan.expected_profit_at_tp,
                                      proposal.action_plan.currency_context?.instrument_currency || activeCurrency
                                    )}
                                  </span>
                                </div>
                                {proposal.action_plan.expected_profit_account != null &&
                                  proposal.action_plan.currency_context &&
                                  proposal.action_plan.currency_context.instrument_currency !==
                                  proposal.action_plan.currency_context.account_currency && (
                                    <div className="font-mono text-[10px] text-[var(--muted-foreground)]">
                                      ≈ -{formatMoney(proposal.action_plan.max_loss_account, proposal.action_plan.currency_context.account_currency)} / +
                                      {formatMoney(proposal.action_plan.expected_profit_account, proposal.action_plan.currency_context.account_currency)}
                                    </div>
                                  )}
                              </div>
                              <div className="rounded border border-[var(--border)] bg-[var(--surface-alt)] p-2">
                                <div className="text-[10px] text-[var(--muted-foreground)]">Short Selling</div>
                                <div
                                  className={`font-semibold ${proposal.action_plan.short_selling.status.startsWith("YES")
                                      ? "text-red-600"
                                      : proposal.action_plan.short_selling.status.startsWith("NO")
                                        ? "text-emerald-700"
                                        : "text-amber-700"
                                    }`}
                                >
                                  {proposal.action_plan.short_selling.status}
                                </div>
                              </div>
                            </div>

                            {proposal.action_plan.kelly_analysis && (
                              <div className="flex flex-wrap items-center justify-between gap-2 rounded border border-indigo-500/30 bg-indigo-500/5 px-2.5 py-1.5 text-[11px]">
                                <span>
                                  <strong>Kelly Sizing Engine ({proposal.action_plan.kelly_analysis.sizing_mode === "half_kelly" ? "Half-Kelly Active" : "1.5% Risk Active"}):</strong>{" "}
                                  Win Prob <span className="font-mono font-bold">{proposal.action_plan.kelly_analysis.win_prob_pct}%</span> · Payoff R:R{" "}
                                  <span className="font-mono font-bold">{proposal.action_plan.kelly_analysis.payoff_ratio}:1</span>
                                </span>
                                <span className="font-mono">
                                  Full Kelly {proposal.action_plan.kelly_analysis.kelly_full_pct}% · Safe Half-Kelly{" "}
                                  <strong>{proposal.action_plan.kelly_analysis.half_kelly_pct}%</strong>
                                  {proposal.action_plan.kelly_analysis.chop_dampener < 1 ? " (Chop 0.5x Dampened)" : ""}
                                </span>
                              </div>
                            )}

                            <p className="text-[11px] text-[var(--muted-foreground)]">
                              <strong>Short-Selling Note:</strong> {proposal.action_plan.short_selling.verdict}
                            </p>
                          </div>
                        )}

                        {/* Multi-Timeframe Alignment + Pre-Trade Decision Checklist + Historical Proof */}
                        {(proposal.pre_trade_checklist || proposal.mtf_confluence || proposal.historical_proof?.available) && (
                          <div className="grid grid-cols-1 gap-3 lg:grid-cols-2">
                            {proposal.pre_trade_checklist && (
                              <div className="space-y-2 rounded-lg border border-[var(--border)] bg-[var(--card)] p-3 text-xs">
                                <div className="flex items-center justify-between gap-2">
                                  <span className="font-bold text-[var(--foreground)]">
                                    Pre-Trade Decision Checklist
                                  </span>
                                  <Badge
                                    variant={
                                      proposal.pre_trade_checklist.clarity_score >= 70
                                        ? "default"
                                        : proposal.pre_trade_checklist.clarity_score >= 45
                                          ? "warning"
                                          : "danger"
                                    }
                                  >
                                    Clarity: {proposal.pre_trade_checklist.clarity_score}% ({proposal.pre_trade_checklist.passes}/{proposal.pre_trade_checklist.total_checks})
                                  </Badge>
                                </div>
                                <p className="text-[11px] font-medium text-[var(--foreground)]">
                                  {proposal.pre_trade_checklist.summary}
                                </p>
                                <div className="space-y-1">
                                  {proposal.pre_trade_checklist.items.map((chk) => (
                                    <div
                                      key={chk.id}
                                      className="flex items-start gap-2 rounded border border-[var(--border)] bg-[var(--surface-alt)] px-2.5 py-1.5 text-[11px]"
                                    >
                                      <span className="shrink-0">
                                        {chk.status === "pass" ? "✅" : chk.status === "warn" ? "⚠️" : "❌"}
                                      </span>
                                      <div className="min-w-0">
                                        <div className="font-semibold text-[var(--foreground)]">{chk.title}</div>
                                        <div className="text-[var(--muted-foreground)]">{chk.detail}</div>
                                      </div>
                                    </div>
                                  ))}
                                </div>
                              </div>
                            )}

                            <div className="space-y-3">
                              {proposal.mtf_confluence && proposal.mtf_confluence.timeframes.length > 0 && (
                                <div className="space-y-2 rounded-lg border border-[var(--border)] bg-[var(--card)] p-3 text-xs">
                                  <div className="flex items-center justify-between gap-2">
                                    <span className="font-bold text-[var(--foreground)]">
                                      Multi-Timeframe Alignment
                                    </span>
                                    <Badge
                                      variant={
                                        proposal.mtf_confluence.aligned_direction === "BUY"
                                          ? "default"
                                          : proposal.mtf_confluence.aligned_direction === "SELL"
                                            ? "danger"
                                            : "warning"
                                      }
                                    >
                                      {proposal.mtf_confluence.alignment_summary}
                                    </Badge>
                                  </div>
                                  <div className="grid grid-cols-2 gap-1.5 sm:grid-cols-4">
                                    {proposal.mtf_confluence.timeframes.map((tfItem) => (
                                      <div
                                        key={tfItem.timeframe}
                                        className="rounded border border-[var(--border)] bg-[var(--surface-alt)] p-2 text-center"
                                      >
                                        <div className="text-[10px] font-semibold text-[var(--muted-foreground)]">
                                          {tfItem.label}
                                        </div>
                                        <div
                                          className={`mt-0.5 text-[11px] font-bold ${tfItem.stance === "BUY"
                                              ? "text-emerald-700 dark:text-emerald-400"
                                              : tfItem.stance === "SELL"
                                                ? "text-red-600 dark:text-red-400"
                                                : "text-amber-700 dark:text-amber-300"
                                            }`}
                                        >
                                          {tfItem.verdict_label}
                                        </div>
                                        <div className="font-mono text-[10px] text-[var(--muted-foreground)]">
                                          Score {tfItem.score > 0 ? "+" : ""}
                                          {tfItem.score}
                                        </div>
                                      </div>
                                    ))}
                                  </div>
                                </div>
                              )}

                              {proposal.historical_proof?.available && (
                                <div className="space-y-2 rounded-lg border border-[var(--border)] bg-[var(--card)] p-3 text-xs">
                                  <div className="flex items-center justify-between gap-2">
                                    <span className="font-bold text-[var(--foreground)]">
                                      Historical Signal Proof ({proposal.historical_proof.strategy?.replace(/_/g, " ")})
                                    </span>
                                    <Badge variant="neutral">
                                      {proposal.historical_proof.bars_tested} bars
                                    </Badge>
                                  </div>
                                  <div className="grid grid-cols-4 gap-1.5 font-mono text-[11px]">
                                    <div className="rounded border border-[var(--border)] bg-[var(--surface-alt)] p-1.5">
                                      <div className="text-[9px] text-[var(--muted-foreground)]">Win Rate</div>
                                      <div className="font-bold text-emerald-700 dark:text-emerald-400">
                                        {proposal.historical_proof.win_rate_pct}%
                                      </div>
                                    </div>
                                    <div className="rounded border border-[var(--border)] bg-[var(--surface-alt)] p-1.5">
                                      <div className="text-[9px] text-[var(--muted-foreground)]">Sharpe</div>
                                      <div className="font-bold">{proposal.historical_proof.sharpe_ratio}</div>
                                    </div>
                                    <div className="rounded border border-[var(--border)] bg-[var(--surface-alt)] p-1.5">
                                      <div className="text-[9px] text-[var(--muted-foreground)]">Hist Return</div>
                                      <div className="font-bold">
                                        {(proposal.historical_proof.total_return_pct ?? 0) >= 0 ? "+" : ""}
                                        {proposal.historical_proof.total_return_pct}%
                                      </div>
                                    </div>
                                    <div className="rounded border border-[var(--border)] bg-[var(--surface-alt)] p-1.5">
                                      <div className="text-[9px] text-[var(--muted-foreground)]">Trades</div>
                                      <div className="font-bold">{proposal.historical_proof.closed_trades}</div>
                                    </div>
                                  </div>
                                </div>
                              )}
                            </div>
                          </div>
                        )}

                        {uiMode === "pro" ? (
                          <>
                            {proposal.ml_prediction?.available && (
                              <div className="space-y-2 rounded-lg border border-sky-600/30 bg-[var(--card)] p-3 text-xs">
                                <div className="flex flex-wrap items-center justify-between gap-2">
                                  <span className="font-bold text-[var(--foreground)]">
                                    Live-Synced 10Y + Intraday ML Prediction ({proposal.ml_prediction.years_covered} yrs /{" "}
                                    {proposal.ml_prediction.bars_trained?.toLocaleString()} daily bars
                                    {proposal.ml_prediction.live_spot != null
                                      ? ` · Live Spot ${proposal.ml_prediction.live_spot}`
                                      : ""}
                                    )
                                  </span>
                                  <div className="flex items-center gap-1.5">
                                    {proposal.ml_prediction.predicted_target_price != null && (
                                      <Badge variant="default">
                                        Target: {proposal.ml_prediction.predicted_target_price}
                                      </Badge>
                                    )}
                                    <Badge variant="neutral">
                                      OOS Accuracy: {proposal.ml_prediction.oos_accuracy_pct}%
                                    </Badge>
                                  </div>
                                </div>

                                <div className="grid grid-cols-2 gap-2 sm:grid-cols-4">
                                  {Object.entries(proposal.ml_prediction.horizons || {}).map(([key, h]) => (
                                    <div
                                      key={key}
                                      className={`rounded border p-2 ${key === proposal.ml_prediction?.active_horizon_key
                                          ? "border-emerald-600/50 bg-emerald-500/5"
                                          : "border-[var(--border)] bg-[var(--surface-alt)]"
                                        }`}
                                    >
                                      <div className="flex items-center justify-between text-[10px] text-[var(--muted-foreground)]">
                                        <span>{h.days}D Horizon</span>
                                        <span
                                          className={`font-bold ${h.signal === "BULLISH"
                                              ? "text-emerald-700"
                                              : h.signal === "BEARISH"
                                                ? "text-red-600"
                                                : "text-amber-700"
                                            }`}
                                        >
                                          {h.signal}
                                        </span>
                                      </div>
                                      <div className="mt-0.5 font-mono font-bold text-[var(--foreground)]">
                                        Up {h.prob_up_pct}% ({h.expected_return_pct >= 0 ? "+" : ""}
                                        {h.expected_return_pct}%)
                                      </div>
                                      {h.predicted_price != null && (
                                        <div className="font-mono text-[10px] font-semibold text-sky-700 dark:text-sky-400">
                                          Target: {h.predicted_price}
                                        </div>
                                      )}
                                      <div className="text-[10px] text-[var(--muted-foreground)]">
                                        Val Acc {h.oos_accuracy_pct}% · Exp {h.oos_expectancy_pct >= 0 ? "+" : ""}
                                        {h.oos_expectancy_pct}%
                                      </div>
                                    </div>
                                  ))}
                                </div>

                                {proposal.ml_prediction.feature_drivers && proposal.ml_prediction.feature_drivers.length > 0 && (
                                  <p className="text-[11px] text-[var(--muted-foreground)]">
                                    <strong>Top 10Y Model Drivers:</strong> {proposal.ml_prediction.feature_drivers.join(" · ")}
                                  </p>
                                )}
                              </div>
                            )}

                            {snap && (
                              <div className="grid grid-cols-2 gap-2 text-xs sm:grid-cols-4">
                                <div className="rounded border border-[var(--border)] bg-[var(--card)] p-2">
                                  <div className="text-[10px] text-[var(--muted-foreground)]">Market Regime</div>
                                  <div className="font-semibold">{snap.market_state ?? snap.trend_regime ?? "—"}</div>
                                </div>
                                <div className="rounded border border-[var(--border)] bg-[var(--card)] p-2">
                                  <div className="text-[10px] text-[var(--muted-foreground)]">Historical Signal Win Rate</div>
                                  <div className="font-mono font-semibold text-emerald-700 dark:text-emerald-400">
                                    {snap.hist_win_rate_pct != null
                                      ? `${snap.hist_win_rate_pct}% (${snap.hist_signal_count ?? 0} signals)`
                                      : "Insufficient crossovers"}
                                  </div>
                                </div>
                                <div className="rounded border border-[var(--border)] bg-[var(--card)] p-2">
                                  <div className="text-[10px] text-[var(--muted-foreground)]">Profit Factor / Z-Score</div>
                                  <div className="font-mono font-semibold">
                                    {snap.hist_profit_factor != null ? `PF ${snap.hist_profit_factor}` : "PF —"} ·{" "}
                                    {snap.zscore20 != null ? `${snap.zscore20 >= 0 ? "+" : ""}${snap.zscore20.toFixed(2)}σ` : "—"}
                                  </div>
                                </div>
                                <div className="rounded border border-[var(--border)] bg-[var(--card)] p-2">
                                  <div className="text-[10px] text-[var(--muted-foreground)]">Chandelier Trailing SL</div>
                                  <div className="font-mono font-semibold">
                                    {snap.chandelier_long != null ? snap.chandelier_long.toFixed(2) : "—"}
                                  </div>
                                </div>
                              </div>
                            )}

                            <p className="rounded border border-amber-500/30 bg-amber-500/10 px-2.5 py-1.5 text-[11px] text-amber-900 dark:text-amber-200">
                              Risk Note: Technical confluence &amp; historical win rate increase statistical edge, but no indicator guarantees 100% profit in live markets. Always respect Stop Loss and avoid entries when Choppiness &gt; 61.8.
                            </p>

                            <pre className="whitespace-pre-wrap font-sans text-xs leading-relaxed">
                              {proposal.proposal.rationale_md}
                            </pre>
                          </>
                        ) : (
                          <div className="space-y-2 rounded-lg border border-sky-500/30 bg-[var(--card)] p-3 text-xs">
                            <div className="flex flex-wrap items-center justify-between gap-2">
                              <span className="font-bold text-[var(--foreground)]">
                                Beginner Plain-Language Summary
                              </span>
                              <Button
                                size="sm"
                                variant="outline"
                                onClick={() => switchUiMode("pro")}
                                className="h-7 text-[11px]"
                              >
                                Open Full Pro Quant View →
                              </Button>
                            </div>
                            <p className="text-[11px] leading-relaxed text-[var(--muted-foreground)]">
                              {proposal.ml_prediction?.available && proposal.ml_prediction.active_horizon_key && proposal.ml_prediction.horizons?.[proposal.ml_prediction.active_horizon_key]
                                ? `10-Year Historical AI checks show a ${proposal.ml_prediction.horizons[proposal.ml_prediction.active_horizon_key].prob_up_pct}% upside probability over ${proposal.ml_prediction.horizons[proposal.ml_prediction.active_horizon_key].days} days (${proposal.ml_prediction.horizons[proposal.ml_prediction.active_horizon_key].signal}). `
                                : ""}
                              {snap?.market_state ? `Current Market Mood: ${snap.market_state}. ` : ""}
                              {snap?.hist_win_rate_pct != null
                                ? `Past similar indicator signals won ${snap.hist_win_rate_pct}% of the time (${snap.hist_signal_count ?? 0} samples). `
                                : ""}
                              Always use a Stop Loss and start small — no AI signal guarantees 100% profit.
                            </p>
                          </div>
                        )}
                      </div>
                    ) : (
                      <p className="text-xs text-[var(--muted-foreground)]">
                        Verdict will appear once real OHLCV market bars load for the active symbol.
                      </p>
                    )}

                    {newsData && (
                      <div className="space-y-2">
                        <div className="flex items-center gap-2 text-xs font-semibold">
                          <Newspaper className="h-3.5 w-3.5 text-emerald-600 dark:text-emerald-400" />
                          News Sentiment: {newsData.overall_sentiment.toUpperCase()} (
                          {newsData.sentiment_score})
                        </div>
                        <div className="space-y-1">
                          {newsData.articles.slice(0, 4).map((a, idx) => (
                            <a
                              key={idx}
                              href={a.link}
                              target="_blank"
                              rel="noreferrer"
                              className="block rounded border border-[var(--border)] px-3 py-1.5 text-xs hover:bg-[var(--muted)]"
                            >
                              <span className="mr-2 text-[10px] font-semibold uppercase text-emerald-700 dark:text-emerald-400">
                                [{a.sentiment}]
                              </span>
                              {a.title}
                            </a>
                          ))}
                        </div>
                      </div>
                    )}

                    {fundamentals && Object.keys(fundamentals).length > 0 && (
                      <div className="grid grid-cols-2 gap-2 sm:grid-cols-4">
                        {Object.entries(fundamentals)
                          .slice(0, 8)
                          .map(([k, v]) => (
                            <div
                              key={k}
                              className="rounded border border-[var(--border)] bg-[var(--surface-alt)] p-2 text-xs"
                            >
                              <div className="text-[10px] text-[var(--muted-foreground)]">{k}</div>
                              <div className="truncate font-mono font-medium">{String(v)}</div>
                            </div>
                          ))}
                      </div>
                    )}
                  </div>
                )}

                {activeTab === "scanner" && (
                  <div className="space-y-4">
                    <div className="flex flex-wrap items-center justify-between gap-2">
                      <div className="flex flex-wrap gap-1.5">
                        {(
                          [
                            { id: "all", label: "All Ways" },
                            { id: "intraday_breakout", label: "Intraday Breakout (15m)" },
                            { id: "swing_momentum", label: "Swing (5–15D)" },
                            { id: "mean_reversion", label: "Oversold Bounce" },
                            { id: "long_term_trend", label: "Long-Term 10Y Trend" },
                            { id: "short_breakdown", label: "Short / Breakdown" },
                          ] as const
                        ).map((st) => (
                          <button
                            key={st.id}
                            type="button"
                            onClick={() => void handleRunMarketScan(st.id)}
                            disabled={loadingScan}
                            className={`rounded-md px-2.5 py-1 text-xs font-medium transition ${scanStrategy === st.id
                                ? "bg-emerald-600 text-white"
                                : "bg-[var(--muted)] text-[var(--muted-foreground)] hover:text-[var(--foreground)]"
                              }`}
                          >
                            {st.label}
                          </button>
                        ))}
                      </div>
                      <Button
                        size="sm"
                        onClick={() => void handleRunMarketScan()}
                        disabled={loadingScan}
                      >
                        <Radar className={`h-3.5 w-3.5 ${loadingScan ? "animate-spin" : ""}`} />
                        {loadingScan ? "Scanning Real Feeds..." : `Scan ${selectedCountry} Market`}
                      </Button>
                    </div>

                    <p className="rounded border border-amber-500/30 bg-amber-500/10 px-3 py-2 text-[11px] text-amber-900 dark:text-amber-200">
                      <strong>Probabilistic AI Screener (No Guaranteed Profit):</strong> Real live OHLCV, 30+ indicators aur 10Y ML historical edge ke base par top setups rank kiye gaye hain. Koi bhi AI 100% guaranteed profit nahi de sakta — hamesha Stop Loss aur risk sizing follow karein.
                    </p>

                    {loadingScan ? (
                      <div className="rounded-lg border border-[var(--border)] bg-[var(--surface-alt)] p-6 text-center text-xs text-[var(--muted-foreground)]">
                        Scanning live 15m intraday, daily &amp; 10Y historical market feeds across {selectedCountry}...
                      </div>
                    ) : scanResult && scanResult.opportunities.length > 0 ? (
                      <div className="space-y-2.5">
                        <div className="flex flex-wrap items-center justify-between gap-2 text-[11px]">
                          <span className="text-[var(--muted-foreground)]">
                            Scanned <strong>{scanResult.scanned_count}</strong> instruments in{" "}
                            <strong>{scanResult.country}</strong> · Found{" "}
                            <strong>{scanResult.opportunities_found}</strong> setups:
                          </span>
                          {(() => {
                            const activeScanSort =
                              SCANNER_SORT_OPTIONS.find((o) => o.id === scanSort) ||
                              SCANNER_SORT_OPTIONS[0];
                            const ActiveScanIcon = activeScanSort.icon;
                            return (
                              <div className="relative" ref={scanSortRef}>
                                <button
                                  type="button"
                                  onClick={() => setScanSortOpen((o) => !o)}
                                  className="inline-flex items-center gap-1.5 rounded-md border border-[var(--border)] bg-[var(--surface-alt)] px-2.5 py-1 text-[11px] font-medium transition hover:border-emerald-600/60"
                                >
                                  <ActiveScanIcon className="h-3.5 w-3.5 text-emerald-600 dark:text-emerald-400" />
                                  <span className="text-[var(--muted-foreground)]">Sort:</span>
                                  <span className="font-semibold">{activeScanSort.label}</span>
                                  <ChevronDown
                                    className={`h-3 w-3 text-[var(--muted-foreground)] transition-transform ${scanSortOpen ? "rotate-180" : ""
                                      }`}
                                  />
                                </button>

                                {scanSortOpen && (
                                  <div className="absolute right-0 z-40 mt-1 w-52 rounded-lg border border-[var(--border)] bg-[var(--card)] p-1 shadow-xl">
                                    {SCANNER_SORT_OPTIONS.map((opt) => {
                                      const OptIcon = opt.icon;
                                      const selected = scanSort === opt.id;
                                      return (
                                        <button
                                          key={opt.id}
                                          type="button"
                                          onClick={() => {
                                            setScanSort(opt.id);
                                            setScanSortOpen(false);
                                          }}
                                          className={`flex w-full items-center justify-between gap-2 rounded-md px-2.5 py-1.5 text-left text-xs transition ${selected
                                              ? "bg-emerald-600 font-semibold text-white"
                                              : "hover:bg-[var(--muted)]"
                                            }`}
                                        >
                                          <span className="flex items-center gap-2">
                                            <OptIcon className="h-3.5 w-3.5 shrink-0" />
                                            {opt.label}
                                          </span>
                                          {selected && <CheckCircle2 className="h-3.5 w-3.5 shrink-0" />}
                                        </button>
                                      );
                                    })}
                                  </div>
                                )}
                              </div>
                            );
                          })()}
                        </div>
                        <div className="grid grid-cols-1 gap-3 xl:grid-cols-2">
                          {sortedScanOpportunities.map((opp, idx) => (
                            <div
                              key={`${opp.canonical_symbol}-${opp.strategy}-${idx}`}
                              className="space-y-2 rounded-lg border border-[var(--border)] bg-[var(--surface-alt)] p-3 text-xs"
                            >
                              <div className="flex items-start justify-between gap-2">
                                <div className="min-w-0">
                                  <div className="flex flex-wrap items-center gap-1.5">
                                    <span className="font-bold">{opp.canonical_symbol}</span>
                                    <Badge variant={opp.action === "BUY" ? "default" : "danger"}>
                                      {opp.action}
                                    </Badge>
                                    {opp.setup_grade && (
                                      <Badge variant={opp.is_a_plus ? "default" : "neutral"}>
                                        {opp.setup_grade}
                                      </Badge>
                                    )}
                                    <Badge variant="neutral">{opp.strategy_label}</Badge>
                                  </div>
                                  <div className="truncate text-[11px] text-[var(--muted-foreground)]">
                                    {opp.name} · Hold: {opp.hold_window}
                                  </div>
                                </div>
                                <div className="shrink-0 text-right">
                                  <div className="font-mono text-sm font-bold text-emerald-700 dark:text-emerald-400">
                                    {opp.score}/100
                                  </div>
                                  <div className="text-[10px] text-[var(--muted-foreground)]">
                                    R:R {opp.risk_reward}x
                                  </div>
                                </div>
                              </div>

                              <div className="grid grid-cols-4 gap-1.5 rounded border border-[var(--border)] bg-[var(--card)] p-2 font-mono text-[11px]">
                                <div>
                                  <div className="text-[10px] text-[var(--muted-foreground)]">Entry ({opp.currency})</div>
                                  <div className="font-semibold">
                                    {formatMoney(opp.entry_price, opp.currency)}
                                  </div>
                                  {opp.entry_price_account != null &&
                                    opp.account_currency &&
                                    opp.currency !== opp.account_currency && (
                                      <div className="text-[9px] text-[var(--muted-foreground)]">
                                        ≈ {formatMoney(opp.entry_price_account, opp.account_currency)}
                                      </div>
                                    )}
                                </div>
                                <div>
                                  <div className="text-[10px] text-[var(--muted-foreground)]">Stop Loss</div>
                                  <div className="font-semibold text-red-600 dark:text-red-400">
                                    {opp.stop_loss.toLocaleString()}
                                  </div>
                                </div>
                                <div>
                                  <div className="text-[10px] text-[var(--muted-foreground)]">Target</div>
                                  <div className="font-semibold text-emerald-600 dark:text-emerald-400">
                                    {opp.target_price.toLocaleString()}
                                  </div>
                                </div>
                                <div>
                                  <div className="text-[10px] text-[var(--muted-foreground)]">Qty / 10Y ML</div>
                                  <div className="font-semibold">
                                    {opp.suggested_qty} · {opp.ml_prob_up_pct != null ? `${opp.ml_prob_up_pct.toFixed(0)}%` : "—"}
                                  </div>
                                </div>
                              </div>

                              <ul className="list-disc space-y-0.5 pl-4 text-[11px] text-[var(--muted-foreground)]">
                                {opp.reasons.map((r, rIdx) => (
                                  <li key={rIdx}>{r}</li>
                                ))}
                              </ul>

                              <div className="flex flex-wrap gap-2 pt-1">
                                <Button
                                  size="sm"
                                  variant="outline"
                                  className="h-7 text-[11px]"
                                  onClick={() => setSelectedSymbol(opp.canonical_symbol)}
                                >
                                  Inspect Chart
                                </Button>
                                <Button
                                  size="sm"
                                  className="h-7 text-[11px]"
                                  onClick={() => loadOpportunityToTicket(opp)}
                                >
                                  Load {opp.action} ({opp.suggested_qty}) to Ticket
                                </Button>
                              </div>
                            </div>
                          ))}
                        </div>
                      </div>
                    ) : (
                      <div className="rounded-lg border border-[var(--border)] bg-[var(--surface-alt)] p-4 text-xs text-[var(--muted-foreground)]">
                        {scanResult
                          ? `No strong setups matched "${scanStrategy}" out of ${scanResult.scanned_count} symbols in ${scanResult.country} right now. Try "All Ways" or another market.`
                          : "Click 'Scan Market' to evaluate live intraday, swing, mean-reversion, and 10Y trend setups."}
                      </div>
                    )}
                  </div>
                )}

                {activeTab === "indicators" && (
                  <div className="space-y-3">
                    <div className="flex flex-wrap items-center justify-between gap-2 text-xs">
                      <span className="text-[var(--muted-foreground)]">
                        Every technical indicator calculated from real market bars (select overlays/oscillator in the chart menu above).
                      </span>
                    </div>
                    <div className="grid grid-cols-1 gap-2 md:grid-cols-2 xl:grid-cols-3">
                      {scoreboard.map((item) => (
                        <div
                          key={item.name}
                          className="rounded-lg border border-[var(--border)] bg-[var(--surface-alt)] p-3 text-xs"
                        >
                          <div className="flex items-center justify-between gap-2">
                            <div>
                              <span className="font-semibold">{item.name}</span>
                              <span className="ml-1.5 text-[10px] text-[var(--muted-foreground)]">
                                ({item.category})
                              </span>
                            </div>
                            <Badge
                              variant={
                                item.signal === "Bullish"
                                  ? "default"
                                  : item.signal === "Bearish"
                                    ? "danger"
                                    : "neutral"
                              }
                            >
                              {item.signal}
                            </Badge>
                          </div>
                          <div className="mt-1 flex items-baseline justify-between gap-2">
                            <span className="font-mono text-sm font-bold">{item.value}</span>
                            <span className="text-[11px] text-[var(--muted-foreground)]">
                              {item.explanation}
                            </span>
                          </div>
                        </div>
                      ))}
                    </div>
                  </div>
                )}

                {activeTab === "backtest" && (
                  <div className="space-y-4">
                    {/* Strategy, Lookback & Risk Configuration Studio */}
                    <div className="space-y-2.5 rounded-lg border border-[var(--border)] bg-[var(--surface-alt)] p-3 text-xs">
                      <div className="grid grid-cols-1 gap-2 sm:grid-cols-2 lg:grid-cols-5">
                        <div>
                          <label className="mb-1 block text-[10px] font-semibold uppercase text-[var(--muted-foreground)]">
                            Strategy Rule
                          </label>
                          <select
                            value={strategyName}
                            onChange={(e) => setStrategyName(e.target.value)}
                            className="w-full rounded-md border border-[var(--border)] bg-[var(--card)] px-2.5 py-1.5 text-xs"
                          >
                            <option value="ema_crossover">EMA Crossover (12/26)</option>
                            <option value="supertrend_macd_rsi_ema200">
                              4-in-1 Confluence (Supertrend + MACD + RSI + EMA200)
                            </option>
                            <option value="supertrend_trend">ATR Supertrend (10, 3x)</option>
                            <option value="macd_momentum">MACD Momentum (12/26/9)</option>
                            <option value="ai_confluence">AI Multi-Factor Confluence</option>
                            <option value="rsi_mean_reversion">RSI Mean Reversion (32/68)</option>
                            <option value="bollinger_breakout">Bollinger Breakout (20, 2σ)</option>
                          </select>
                        </div>

                        <div>
                          <label className="mb-1 block text-[10px] font-semibold uppercase text-[var(--muted-foreground)]">
                            Lookback Window {timeframe !== "1d" ? `(${timeframe})` : ""}
                          </label>
                          <select
                            value={backtestLookback}
                            onChange={(e) => setBacktestLookback(e.target.value as "6m" | "1y" | "3y" | "5y" | "10y")}
                            className="w-full rounded-md border border-[var(--border)] bg-[var(--card)] px-2.5 py-1.5 text-xs"
                          >
                            <option value="6m">6 Months</option>
                            <option value="1y">1 Year (~250 bars)</option>
                            <option value="3y">3 Years (Daily)</option>
                            <option value="5y">5 Years (Daily)</option>
                            <option value="10y">10 Years (Deep History)</option>
                          </select>
                        </div>

                        <div>
                          <label className="mb-1 block text-[10px] font-semibold uppercase text-[var(--muted-foreground)]">
                            Capital ({activeCurrency})
                          </label>
                          <select
                            value={backtestCapital}
                            onChange={(e) => setBacktestCapital(Number(e.target.value))}
                            className="w-full rounded-md border border-[var(--border)] bg-[var(--card)] px-2.5 py-1.5 font-mono text-xs"
                          >
                            <option value={10000}>10,000</option>
                            <option value={100000}>1,00,000</option>
                            <option value={500000}>5,00,000</option>
                            <option value={1000000}>10,00,000</option>
                          </select>
                        </div>

                        <div>
                          <label className="mb-1 block text-[10px] font-semibold uppercase text-[var(--muted-foreground)]">
                            Stop Loss %
                          </label>
                          <select
                            value={backtestSlPct}
                            onChange={(e) => setBacktestSlPct(Number(e.target.value))}
                            className="w-full rounded-md border border-[var(--border)] bg-[var(--card)] px-2.5 py-1.5 font-mono text-xs"
                          >
                            <option value={0}>Off (Signal Exit)</option>
                            <option value={3}>3% Tight SL</option>
                            <option value={5}>5% Balanced SL</option>
                            <option value={8}>8% Swing SL</option>
                            <option value={12}>12% Wide SL</option>
                          </select>
                        </div>

                        <div>
                          <label className="mb-1 block text-[10px] font-semibold uppercase text-[var(--muted-foreground)]">
                            Take Profit %
                          </label>
                          <select
                            value={backtestTpPct}
                            onChange={(e) => setBacktestTpPct(Number(e.target.value))}
                            className="w-full rounded-md border border-[var(--border)] bg-[var(--card)] px-2.5 py-1.5 font-mono text-xs"
                          >
                            <option value={0}>Off (Signal Exit)</option>
                            <option value={6}>6% Quick Target</option>
                            <option value={12}>12% Swing Target</option>
                            <option value={20}>20% Trend Target</option>
                            <option value={35}>35% Runner Target</option>
                          </select>
                        </div>
                      </div>

                      <div className="flex flex-wrap items-center justify-between gap-2 border-t border-[var(--border)] pt-2">
                        <div className="flex flex-wrap items-center gap-2 text-[11px] text-[var(--muted-foreground)]">
                          <span>Brokerage + Tax (bps):</span>
                          {[5, 10, 25].map((bps) => (
                            <button
                              key={bps}
                              type="button"
                              onClick={() => setBacktestFeeBps(bps)}
                              className={`rounded px-2 py-0.5 font-mono text-[10px] ${backtestFeeBps === bps
                                  ? "bg-emerald-600 text-white"
                                  : "border border-[var(--border)] bg-[var(--card)]"
                                }`}
                            >
                              {(bps / 100).toFixed(2)}%
                            </button>
                          ))}
                          <span>(+0.05% slippage)</span>
                        </div>

                        <div className="flex flex-wrap items-center gap-2">
                          <Button
                            size="sm"
                            variant="outline"
                            onClick={() => void handleRunBacktest(undefined, true)}
                            disabled={loadingBacktest}
                          >
                            {loadingBacktest ? "Testing..." : "Compare All 6 Strategies"}
                          </Button>
                          <Button
                            size="sm"
                            onClick={() => void handleRunBacktest(strategyName, false)}
                            disabled={loadingBacktest}
                          >
                            {loadingBacktest ? "Running..." : "Run Backtest"}
                          </Button>
                        </div>
                      </div>
                    </div>

                    {!backtestResult && (
                      <div className="rounded-lg border border-dashed border-[var(--border)] p-5 text-center text-xs text-[var(--muted-foreground)]">
                        Click <strong>Run Backtest</strong> or <strong>Compare All 6 Strategies</strong> to simulate real historical returns vs Buy &amp; Hold benchmark on <strong>{selectedSymbol}</strong>.
                      </div>
                    )}

                    {backtestResult && (
                      <div className="space-y-4">
                        {/* Verdict & Plain-Language Insights Banner */}
                        {backtestResult.insights && (
                          <div
                            className={`space-y-2 rounded-lg border p-3 text-xs ${backtestResult.insights.tone === "positive"
                                ? "border-emerald-500/40 bg-emerald-500/5"
                                : backtestResult.insights.tone === "negative"
                                  ? "border-red-500/40 bg-red-500/5"
                                  : "border-amber-500/40 bg-amber-500/5"
                              }`}
                          >
                            <div className="flex flex-wrap items-center justify-between gap-2">
                              <div className="flex flex-wrap items-center gap-2">
                                <Badge
                                  variant={
                                    backtestResult.insights.tone === "positive"
                                      ? "default"
                                      : backtestResult.insights.tone === "negative"
                                        ? "danger"
                                        : "warning"
                                  }
                                >
                                  {backtestResult.insights.verdict_badge}
                                </Badge>
                                <span className="font-bold text-[var(--foreground)]">
                                  {backtestResult.strategy_label || backtestResult.strategy_name}
                                </span>
                                <Badge variant="neutral">{backtestResult.insights.strategy_style}</Badge>
                              </div>
                              {backtestResult.date_range && (
                                <span className="font-mono text-[10px] text-[var(--muted-foreground)]">
                                  {backtestResult.date_range.start} → {backtestResult.date_range.end} ({backtestResult.bars_tested ?? backtestResult.equity_curve.length} bars · {backtestResult.data_source})
                                </span>
                              )}
                            </div>
                            <p className="font-medium text-[var(--foreground)]">
                              {backtestResult.insights.headline}
                            </p>
                            {backtestResult.strategy_summary && (
                              <p className="text-[11px] text-[var(--muted-foreground)]">
                                Rule: {backtestResult.strategy_summary}
                              </p>
                            )}
                            <ul className="grid grid-cols-1 gap-1 pt-0.5 text-[11px] text-[var(--muted-foreground)] sm:grid-cols-2">
                              {backtestResult.insights.highlights.map((h, i) => (
                                <li key={i} className="flex items-start gap-1.5">
                                  <span className="text-emerald-600 dark:text-emerald-400">•</span>
                                  <span>{h}</span>
                                </li>
                              ))}
                            </ul>
                          </div>
                        )}

                        {/* Primary Performance Scorecard */}
                        <div className="grid grid-cols-2 gap-2 sm:grid-cols-4 lg:grid-cols-6">
                          <div className="rounded border border-[var(--border)] bg-[var(--surface-alt)] p-2.5 text-xs">
                            <div className="text-[10px] text-[var(--muted-foreground)]">Strategy Return</div>
                            <div
                              className={`font-mono text-sm font-bold ${backtestResult.metrics.total_return_pct >= 0
                                  ? "text-emerald-600 dark:text-emerald-400"
                                  : "text-red-600 dark:text-red-400"
                                }`}
                            >
                              {backtestResult.metrics.total_return_pct >= 0 ? "+" : ""}
                              {backtestResult.metrics.total_return_pct}%
                            </div>
                            <div className="font-mono text-[10px] text-[var(--muted-foreground)]">
                              {formatMoney(backtestResult.final_equity, backtestResult.currency || activeCurrency)}
                            </div>
                          </div>

                          <div className="rounded border border-[var(--border)] bg-[var(--surface-alt)] p-2.5 text-xs">
                            <div className="text-[10px] text-[var(--muted-foreground)]">Alpha vs Buy &amp; Hold</div>
                            <div
                              className={`font-mono text-sm font-bold ${(backtestResult.metrics.alpha_pct ?? 0) >= 0
                                  ? "text-emerald-600 dark:text-emerald-400"
                                  : "text-amber-600 dark:text-amber-400"
                                }`}
                            >
                              {(backtestResult.metrics.alpha_pct ?? 0) >= 0 ? "+" : ""}
                              {backtestResult.metrics.alpha_pct ?? 0}%
                            </div>
                            <div className="font-mono text-[10px] text-[var(--muted-foreground)]">
                              B&amp;H: {(backtestResult.metrics.buy_hold_return_pct ?? 0) >= 0 ? "+" : ""}
                              {backtestResult.metrics.buy_hold_return_pct ?? 0}%
                            </div>
                          </div>

                          <div className="rounded border border-[var(--border)] bg-[var(--surface-alt)] p-2.5 text-xs">
                            <div className="text-[10px] text-[var(--muted-foreground)]">Win Rate</div>
                            <div className="font-mono text-sm font-bold">
                              {backtestResult.metrics.win_rate_pct}%
                            </div>
                            <div className="font-mono text-[10px] text-[var(--muted-foreground)]">
                              {backtestResult.metrics.closed_trades} closed trades
                            </div>
                          </div>

                          <div className="rounded border border-[var(--border)] bg-[var(--surface-alt)] p-2.5 text-xs">
                            <div className="text-[10px] text-[var(--muted-foreground)]">Profit Factor</div>
                            <div className="font-mono text-sm font-bold">
                              {backtestResult.metrics.profit_factor ?? "—"}
                            </div>
                            <div className="font-mono text-[10px] text-[var(--muted-foreground)]">
                              Exp: {(backtestResult.metrics.expectancy_pct ?? 0) >= 0 ? "+" : ""}
                              {backtestResult.metrics.expectancy_pct ?? 0}%/trade
                            </div>
                          </div>

                          <div className="rounded border border-[var(--border)] bg-[var(--surface-alt)] p-2.5 text-xs">
                            <div className="text-[10px] text-[var(--muted-foreground)]">Max Drawdown</div>
                            <div className="font-mono text-sm font-bold text-red-600 dark:text-red-400">
                              -{backtestResult.metrics.max_drawdown_pct}%
                            </div>
                            <div className="font-mono text-[10px] text-[var(--muted-foreground)]">
                              Exposure: {backtestResult.metrics.exposure_pct ?? "—"}%
                            </div>
                          </div>

                          <div className="rounded border border-[var(--border)] bg-[var(--surface-alt)] p-2.5 text-xs">
                            <div className="text-[10px] text-[var(--muted-foreground)]">Sharpe / Sortino</div>
                            <div className="font-mono text-sm font-bold">
                              {backtestResult.metrics.sharpe_ratio} / {backtestResult.metrics.sortino_ratio ?? "—"}
                            </div>
                            <div className="font-mono text-[10px] text-[var(--muted-foreground)]">
                              CAGR: {backtestResult.metrics.cagr_pct ?? "—"}%
                            </div>
                          </div>
                        </div>

                        {/* Deep Pro Institutional Stats Strip */}
                        {uiMode === "pro" && (
                          <div className="grid grid-cols-2 gap-2 text-[11px] sm:grid-cols-4 lg:grid-cols-6">
                            <div className="rounded border border-[var(--border)] bg-[var(--card)] px-2.5 py-1.5">
                              <span className="text-[var(--muted-foreground)]">Calmar: </span>
                              <strong className="font-mono">{backtestResult.metrics.calmar_ratio ?? "—"}</strong>
                            </div>
                            <div className="rounded border border-[var(--border)] bg-[var(--card)] px-2.5 py-1.5">
                              <span className="text-[var(--muted-foreground)]">Avg W/L: </span>
                              <strong className="font-mono">
                                +{backtestResult.metrics.avg_win_pct ?? 0}% / {backtestResult.metrics.avg_loss_pct ?? 0}%
                              </strong>
                            </div>
                            <div className="rounded border border-[var(--border)] bg-[var(--card)] px-2.5 py-1.5">
                              <span className="text-[var(--muted-foreground)]">Best / Worst: </span>
                              <strong className="font-mono">
                                +{backtestResult.metrics.best_trade_pct ?? 0}% / {backtestResult.metrics.worst_trade_pct ?? 0}%
                              </strong>
                            </div>
                            <div className="rounded border border-[var(--border)] bg-[var(--card)] px-2.5 py-1.5">
                              <span className="text-[var(--muted-foreground)]">Avg Hold: </span>
                              <strong className="font-mono">{backtestResult.metrics.avg_hold_bars ?? 0} bars</strong>
                            </div>
                            <div className="rounded border border-[var(--border)] bg-[var(--card)] px-2.5 py-1.5">
                              <span className="text-[var(--muted-foreground)]">Streaks W/L: </span>
                              <strong className="font-mono">
                                {backtestResult.metrics.max_consecutive_wins ?? 0} / {backtestResult.metrics.max_consecutive_losses ?? 0}
                              </strong>
                            </div>
                            <div className="rounded border border-[var(--border)] bg-[var(--card)] px-2.5 py-1.5">
                              <span className="text-[var(--muted-foreground)]">Fees Paid: </span>
                              <strong className="font-mono">
                                {formatMoney(backtestResult.metrics.total_fees_paid ?? 0, backtestResult.currency || activeCurrency)}
                              </strong>
                            </div>
                          </div>
                        )}

                        {/* Strategy Equity Curve vs Buy & Hold + Drawdown Sub-Chart */}
                        <EquityChart
                          points={backtestResult.equity_curve}
                          theme={theme}
                          strategyLabel={backtestResult.strategy_label || backtestResult.strategy_name}
                        />

                        {/* All-6 Strategy Comparison Leaderboard (Click any row to switch & inspect) */}
                        {backtestResult.leaderboard && backtestResult.leaderboard.length > 0 && (
                          <div className="space-y-2 rounded-lg border border-[var(--border)] bg-[var(--card)] p-3 text-xs">
                            <div className="flex flex-wrap items-center justify-between gap-2">
                              <span className="font-bold text-[var(--foreground)]">
                                All-Strategy Leaderboard on {selectedSymbol} ({backtestLookback.toUpperCase()})
                              </span>
                              <span className="text-[10px] text-[var(--muted-foreground)]">
                                Click any row to load its Equity Curve &amp; Trades
                              </span>
                            </div>
                            <div className="overflow-x-auto">
                              <table className="w-full text-left text-[11px]">
                                <thead className="border-b border-[var(--border)] text-[10px] uppercase text-[var(--muted-foreground)]">
                                  <tr>
                                    <th className="py-1.5 pr-2">Strategy</th>
                                    <th className="px-2 py-1.5 text-right">Return</th>
                                    <th className="px-2 py-1.5 text-right">Alpha</th>
                                    <th className="px-2 py-1.5 text-right">Win %</th>
                                    <th className="px-2 py-1.5 text-right">PF</th>
                                    <th className="px-2 py-1.5 text-right">Max DD</th>
                                    <th className="px-2 py-1.5 text-right">Sharpe</th>
                                    <th className="px-2 py-1.5 text-right">Trades</th>
                                  </tr>
                                </thead>
                                <tbody className="divide-y divide-[var(--border)]">
                                  {backtestResult.leaderboard.map((row, idx) => {
                                    const isSelected = row.strategy_name === backtestResult.strategy_name;
                                    return (
                                      <tr
                                        key={row.strategy_name}
                                        onClick={() => void handleRunBacktest(row.strategy_name, false)}
                                        className={`cursor-pointer transition hover:bg-[var(--muted)] ${isSelected ? "bg-emerald-500/10 font-semibold" : ""
                                          }`}
                                      >
                                        <td className="py-1.5 pr-2">
                                          <div className="flex items-center gap-1.5">
                                            {idx === 0 && (
                                              <Badge variant="default" className="px-1.5 py-0 text-[9px]">
                                                BEST
                                              </Badge>
                                            )}
                                            <span>{row.strategy_label}</span>
                                          </div>
                                        </td>
                                        <td
                                          className={`px-2 py-1.5 text-right font-mono ${row.total_return_pct >= 0
                                              ? "text-emerald-600 dark:text-emerald-400"
                                              : "text-red-600 dark:text-red-400"
                                            }`}
                                        >
                                          {row.total_return_pct >= 0 ? "+" : ""}
                                          {row.total_return_pct}%
                                        </td>
                                        <td
                                          className={`px-2 py-1.5 text-right font-mono ${row.alpha_pct >= 0 ? "text-emerald-600 dark:text-emerald-400" : "text-amber-600"
                                            }`}
                                        >
                                          {row.alpha_pct >= 0 ? "+" : ""}
                                          {row.alpha_pct}%
                                        </td>
                                        <td className="px-2 py-1.5 text-right font-mono">{row.win_rate_pct}%</td>
                                        <td className="px-2 py-1.5 text-right font-mono">{row.profit_factor}</td>
                                        <td className="px-2 py-1.5 text-right font-mono text-red-600 dark:text-red-400">
                                          -{row.max_drawdown_pct}%
                                        </td>
                                        <td className="px-2 py-1.5 text-right font-mono">{row.sharpe_ratio}</td>
                                        <td className="px-2 py-1.5 text-right font-mono">{row.closed_trades}</td>
                                      </tr>
                                    );
                                  })}
                                </tbody>
                              </table>
                            </div>
                          </div>
                        )}

                        {/* Yearly / Monthly Period Return Breakdown */}
                        {backtestResult.period_returns && backtestResult.period_returns.length > 0 && (
                          <div className="space-y-2 rounded-lg border border-[var(--border)] bg-[var(--card)] p-3 text-xs">
                            <div className="font-bold text-[var(--foreground)]">
                              Period-by-Period Returns (Strategy vs Buy &amp; Hold)
                            </div>
                            <div className="grid grid-cols-2 gap-1.5 sm:grid-cols-4 lg:grid-cols-6">
                              {backtestResult.period_returns.map((pr) => (
                                <div
                                  key={pr.period}
                                  className="rounded border border-[var(--border)] bg-[var(--surface-alt)] p-2 text-[11px]"
                                >
                                  <div className="font-mono text-[10px] font-semibold text-[var(--muted-foreground)]">
                                    {pr.period}
                                  </div>
                                  <div
                                    className={`font-mono font-bold ${pr.strategy_return_pct >= 0
                                        ? "text-emerald-600 dark:text-emerald-400"
                                        : "text-red-600 dark:text-red-400"
                                      }`}
                                  >
                                    {pr.strategy_return_pct >= 0 ? "+" : ""}
                                    {pr.strategy_return_pct}%
                                  </div>
                                  <div className="font-mono text-[10px] text-[var(--muted-foreground)]">
                                    B&amp;H: {pr.buy_hold_return_pct >= 0 ? "+" : ""}
                                    {pr.buy_hold_return_pct}%
                                  </div>
                                </div>
                              ))}
                            </div>
                          </div>
                        )}

                        {/* Complete Round-Trip Simulated Trade Ledger */}
                        {backtestResult.trade_pairs && backtestResult.trade_pairs.length > 0 && (
                          <div className="space-y-2 rounded-lg border border-[var(--border)] bg-[var(--card)] p-3 text-xs">
                            <div className="flex items-center justify-between">
                              <span className="font-bold text-[var(--foreground)]">
                                Simulated Trade Ledger ({backtestResult.trade_pairs.length} recent trades)
                              </span>
                              <span className="font-mono text-[10px] text-[var(--muted-foreground)]">
                                SL exits: {backtestResult.metrics.sl_exits ?? 0} · TP exits: {backtestResult.metrics.tp_exits ?? 0} · Signal: {backtestResult.metrics.signal_exits ?? 0}
                              </span>
                            </div>
                            <div className="max-h-60 overflow-auto">
                              <table className="w-full text-left text-[11px]">
                                <thead className="sticky top-0 border-b border-[var(--border)] bg-[var(--card)] text-[10px] uppercase text-[var(--muted-foreground)]">
                                  <tr>
                                    <th className="py-1.5 pr-2">Entry → Exit</th>
                                    <th className="px-2 py-1.5 text-right">Entry Px</th>
                                    <th className="px-2 py-1.5 text-right">Exit Px</th>
                                    <th className="px-2 py-1.5 text-right">Hold</th>
                                    <th className="px-2 py-1.5 text-right">Return</th>
                                    <th className="px-2 py-1.5 text-right">P&amp;L</th>
                                    <th className="px-2 py-1.5 text-right">Exit Type</th>
                                  </tr>
                                </thead>
                                <tbody className="divide-y divide-[var(--border)]">
                                  {backtestResult.trade_pairs.map((tp, idx) => (
                                    <tr key={`${tp.entry_time}-${idx}`}>
                                      <td className="whitespace-nowrap py-1.5 pr-2 font-mono text-[10px] text-[var(--muted-foreground)]">
                                        {new Date(tp.entry_time * 1000).toISOString().slice(0, 10)} →{" "}
                                        {tp.status === "OPEN"
                                          ? "Open"
                                          : new Date(tp.exit_time * 1000).toISOString().slice(0, 10)}
                                      </td>
                                      <td className="px-2 py-1.5 text-right font-mono">{tp.entry_price}</td>
                                      <td className="px-2 py-1.5 text-right font-mono">{tp.exit_price}</td>
                                      <td className="px-2 py-1.5 text-right font-mono">{tp.hold_bars}b</td>
                                      <td
                                        className={`px-2 py-1.5 text-right font-mono font-semibold ${tp.return_pct >= 0
                                            ? "text-emerald-600 dark:text-emerald-400"
                                            : "text-red-600 dark:text-red-400"
                                          }`}
                                      >
                                        {tp.return_pct >= 0 ? "+" : ""}
                                        {tp.return_pct}%
                                      </td>
                                      <td
                                        className={`px-2 py-1.5 text-right font-mono ${tp.pnl >= 0
                                            ? "text-emerald-600 dark:text-emerald-400"
                                            : "text-red-600 dark:text-red-400"
                                          }`}
                                      >
                                        {tp.pnl >= 0 ? "+" : ""}
                                        {formatMoney(tp.pnl, backtestResult.currency || activeCurrency)}
                                      </td>
                                      <td className="px-2 py-1.5 text-right">
                                        <Badge
                                          variant={
                                            tp.exit_reason === "TAKE_PROFIT"
                                              ? "default"
                                              : tp.exit_reason === "STOP_LOSS"
                                                ? "danger"
                                                : tp.status === "OPEN"
                                                  ? "warning"
                                                  : "neutral"
                                          }
                                          className="text-[9px]"
                                        >
                                          {tp.exit_reason.replace(/_/g, " ")}
                                        </Badge>
                                      </td>
                                    </tr>
                                  ))}
                                </tbody>
                              </table>
                            </div>
                          </div>
                        )}
                      </div>
                    )}
                  </div>
                )}

                {activeTab === "portfolio" && (
                  <div className="space-y-4 text-xs">
                    <div className="flex flex-wrap items-center justify-between gap-2">
                      <span className="font-semibold text-[var(--muted-foreground)]">
                        Live Mark-to-Market Paper Account (Auto-updates every 15s)
                      </span>
                      <div className="flex items-center gap-2">
                        <Button size="sm" variant="outline" onClick={() => void refreshAccountState()}>
                          <RefreshCw className="h-3 w-3" />
                          Refresh Live PnL
                        </Button>
                        {!confirmReset ? (
                          <Button
                            size="sm"
                            variant="ghost"
                            onClick={() => setConfirmReset(true)}
                            className="text-red-600 hover:bg-red-500/10"
                          >
                            Reset Account
                          </Button>
                        ) : (
                          <div className="flex items-center gap-1">
                            <Button size="sm" variant="destructive" onClick={handleResetPortfolio}>
                              Confirm Reset
                            </Button>
                            <Button size="sm" variant="outline" onClick={() => setConfirmReset(false)}>
                              Cancel
                            </Button>
                          </div>
                        )}
                      </div>
                    </div>

                    {portfolio && (
                      <div className="grid grid-cols-2 gap-2 sm:grid-cols-5">
                        <div className="rounded border border-[var(--border)] bg-[var(--surface-alt)] p-2.5">
                          <div className="text-[10px] text-[var(--muted-foreground)]">Available Cash</div>
                          <div className="font-mono font-semibold">
                            {portfolio.currency} {portfolio.cash_balance.toLocaleString()}
                          </div>
                        </div>
                        <div className="rounded border border-[var(--border)] bg-[var(--surface-alt)] p-2.5">
                          <div className="text-[10px] text-[var(--muted-foreground)]">Live Market Value</div>
                          <div className="font-mono font-semibold">
                            {portfolio.currency}{" "}
                            {(portfolio.market_value ?? portfolio.invested_cost).toLocaleString()}
                          </div>
                        </div>
                        <div className="rounded border border-[var(--border)] bg-[var(--surface-alt)] p-2.5">
                          <div className="text-[10px] text-[var(--muted-foreground)]">Total Equity</div>
                          <div className="font-mono font-semibold">
                            {portfolio.currency} {portfolio.estimated_equity.toLocaleString()}
                          </div>
                        </div>
                        <div className="rounded border border-[var(--border)] bg-[var(--surface-alt)] p-2.5">
                          <div className="text-[10px] text-[var(--muted-foreground)]">Unrealized PnL</div>
                          <div
                            className={`font-mono font-semibold ${(portfolio.unrealized_pnl ?? 0) >= 0
                                ? "text-emerald-600 dark:text-emerald-400"
                                : "text-red-600 dark:text-red-400"
                              }`}
                          >
                            {(portfolio.unrealized_pnl ?? 0) >= 0 ? "+" : ""}
                            {(portfolio.unrealized_pnl ?? 0).toFixed(2)}
                          </div>
                        </div>
                        <div className="rounded border border-[var(--border)] bg-[var(--surface-alt)] p-2.5">
                          <div className="text-[10px] text-[var(--muted-foreground)]">Realized PnL</div>
                          <div
                            className={`font-mono font-semibold ${portfolio.realized_pnl >= 0
                                ? "text-emerald-600 dark:text-emerald-400"
                                : "text-red-600 dark:text-red-400"
                              }`}
                          >
                            {portfolio.realized_pnl >= 0 ? "+" : ""}
                            {portfolio.realized_pnl.toFixed(2)}
                          </div>
                        </div>
                      </div>
                    )}

                    <div>
                      {journalAnalytics && (
                        <div className="mb-3 rounded-lg border border-[var(--border)] bg-[var(--surface-alt)] p-3 text-xs">
                          <div className="flex flex-wrap items-center justify-between gap-2">
                            <span className="font-semibold">Personal Edge Journal &amp; Tilt Guard</span>
                            <Badge
                              variant={
                                journalAnalytics.tilt_guard.status === "CLEAR"
                                  ? "default"
                                  : journalAnalytics.tilt_guard.status === "CAUTION"
                                    ? "warning"
                                    : "danger"
                              }
                            >
                              {journalAnalytics.tilt_guard.status}
                            </Badge>
                          </div>
                          <p className="mt-1 text-[11px] text-[var(--muted-foreground)]">
                            {journalAnalytics.tilt_guard.message}
                          </p>
                          {journalAnalytics.has_trades && (
                            <div className="mt-2 grid grid-cols-2 gap-2 font-mono text-[11px] sm:grid-cols-4">
                              <div>
                                <div className="text-[10px] text-[var(--muted-foreground)]">Win Rate</div>
                                <strong>{journalAnalytics.win_rate_pct}% ({journalAnalytics.win_count}W/{journalAnalytics.loss_count}L)</strong>
                              </div>
                              <div>
                                <div className="text-[10px] text-[var(--muted-foreground)]">Profit Factor</div>
                                <strong>{journalAnalytics.profit_factor}</strong>
                              </div>
                              <div>
                                <div className="text-[10px] text-[var(--muted-foreground)]">Expectancy</div>
                                <strong>{formatMoney(journalAnalytics.expectancy, journalAnalytics.currency)}</strong>
                              </div>
                              <div>
                                <div className="text-[10px] text-[var(--muted-foreground)]">Today Realized</div>
                                <strong className={journalAnalytics.today_realized_pnl >= 0 ? "text-emerald-600 dark:text-emerald-400" : "text-red-600 dark:text-red-400"}>
                                  {formatMoney(journalAnalytics.today_realized_pnl, journalAnalytics.currency)}
                                </strong>
                              </div>
                            </div>
                          )}
                        </div>
                      )}
                      <div className="mb-1.5 font-semibold">Open Paper Positions</div>
                      {portfolio && portfolio.positions.length > 0 ? (
                        <div className="space-y-1.5">
                          {portfolio.positions.map((p) => {
                            const unreal = p.unrealized_pnl ?? 0;
                            const unrealPct = p.unrealized_pnl_pct ?? 0;
                            const adv = portfolioAdvice.find((a) => a.canonical_symbol === p.canonical_symbol);
                            return (
                              <div
                                key={p.canonical_symbol}
                                className="space-y-1.5 rounded border border-[var(--border)] bg-[var(--surface-alt)] px-3 py-2"
                              >
                                <div className="flex flex-wrap items-center justify-between gap-2">
                                  <div>
                                    <div className="flex flex-wrap items-center gap-1.5 font-semibold">
                                      <span>{p.canonical_symbol}</span>
                                      {adv && (
                                        <Badge variant={adv.urgency}>
                                          {adv.recommendation}
                                        </Badge>
                                      )}
                                    </div>
                                    <div className="font-mono text-[11px] text-[var(--muted-foreground)]">
                                      Qty {p.quantity} @ Avg {p.avg_entry_price.toLocaleString()}
                                      {p.current_price ? ` · Live ${p.current_price.toLocaleString()}` : ""}
                                      {p.stop_loss ? ` · SL ${p.stop_loss}` : ""}
                                      {p.take_profit ? ` · TP ${p.take_profit}` : ""}
                                    </div>
                                  </div>
                                  <div className="flex flex-wrap items-center gap-2">
                                    <span
                                      className={`font-mono font-semibold ${unreal >= 0
                                          ? "text-emerald-600 dark:text-emerald-400"
                                          : "text-red-600 dark:text-red-400"
                                        }`}
                                    >
                                      {unreal >= 0 ? "+" : ""}
                                      {unreal.toFixed(2)} ({unrealPct >= 0 ? "+" : ""}
                                      {unrealPct.toFixed(2)}%)
                                    </span>
                                    {adv?.suggested_trailing_sl && (
                                      <Button
                                        size="sm"
                                        variant="outline"
                                        onClick={() => {
                                          setSelectedSymbol(p.canonical_symbol);
                                          setSide("SELL");
                                          setOrderType("LIMIT");
                                          setQuantity(String(p.quantity));
                                          setStopLossInput(String(adv.suggested_trailing_sl));
                                        }}
                                      >
                                        Trail SL ({adv.suggested_trailing_sl})
                                      </Button>
                                    )}
                                    <Button
                                      size="sm"
                                      variant="destructive"
                                      disabled={submittingOrder}
                                      onClick={() =>
                                        void handleClosePosition(
                                          p.canonical_symbol,
                                          p.quantity,
                                          p.current_price
                                        )
                                      }
                                    >
                                      Close 100%
                                    </Button>
                                  </div>
                                </div>
                                {adv && (
                                  <p className="text-[11px] text-[var(--muted-foreground)]">
                                    <strong>AI Exit Advisor:</strong> {adv.reason}
                                  </p>
                                )}
                              </div>
                            );
                          })}
                        </div>
                      ) : (
                        <p className="text-[var(--muted-foreground)]">No open paper positions.</p>
                      )}
                    </div>

                    <div>
                      <div className="mb-1.5 font-semibold">Orders Ledger (Filled / Open / Rejected)</div>
                      {orders.length > 0 ? (
                        <div className="space-y-1.5">
                          {orders.slice(0, 12).map((o) => (
                            <div
                              key={o.id}
                              className="flex flex-wrap items-center justify-between gap-2 rounded border border-[var(--border)] bg-[var(--surface-alt)] px-3 py-1.5"
                            >
                              <div className="min-w-0">
                                <span className="font-semibold">
                                  {o.mode === "live" && (
                                    <span className="mr-1.5 rounded bg-red-600 px-1.5 py-0.5 text-[9px] font-bold text-white">
                                      LIVE
                                    </span>
                                  )}
                                  {o.side} {o.quantity} {o.canonical_symbol}
                                </span>{" "}
                                <span className="font-mono text-[11px] text-[var(--muted-foreground)]">
                                  ({o.order_type}
                                  {o.avg_fill_price
                                    ? ` · Filled @ ${o.avg_fill_price.toLocaleString()}`
                                    : o.limit_price
                                      ? ` · Limit @ ${o.limit_price.toLocaleString()}`
                                      : ""}
                                  {o.external_order_id ? ` · ID ${o.external_order_id}` : ""}
                                  )
                                </span>
                              </div>
                              <div className="flex items-center gap-1.5">
                                {o.status === "open" && (
                                  <Button
                                    size="sm"
                                    variant="outline"
                                    onClick={() => void handleCancelOpenOrder(o.id)}
                                  >
                                    Cancel
                                  </Button>
                                )}
                                <Badge
                                  variant={
                                    o.status === "filled" || o.status === "submitted"
                                      ? "default"
                                      : o.status === "open"
                                        ? "warning"
                                        : o.status === "cancelled"
                                          ? "neutral"
                                          : "danger"
                                  }
                                >
                                  {o.status.toUpperCase()}
                                </Badge>
                              </div>
                            </div>
                          ))}
                        </div>
                      ) : (
                        <p className="text-[var(--muted-foreground)]">No orders submitted yet.</p>
                      )}
                    </div>
                  </div>
                )}

                {activeTab === "audit" && (
                  <div className="max-h-72 space-y-1.5 overflow-y-auto text-xs">
                    {auditLogs.length > 0 ? (
                      auditLogs.map((log) => (
                        <div
                          key={log.id}
                          className="rounded border border-[var(--border)] bg-[var(--surface-alt)] px-3 py-2"
                        >
                          <div className="flex items-center justify-between">
                            <span className="font-semibold">{log.event_type}</span>
                            <Badge
                              variant={
                                log.severity === "critical"
                                  ? "danger"
                                  : log.severity === "warning"
                                    ? "warning"
                                    : "neutral"
                              }
                            >
                              {log.severity}
                            </Badge>
                          </div>
                          <div className="mt-1 font-mono text-[11px] text-[var(--muted-foreground)]">
                            {JSON.stringify(log.payload)}
                          </div>
                        </div>
                      ))
                    ) : (
                      <p className="text-[var(--muted-foreground)]">No audit events recorded yet.</p>
                    )}
                  </div>
                )}
              </CardContent>
            </Card>
          </div>

          {/* Right: Real-Time Paper & Approval-Gated Live Broker Order Ticket */}
          <Card
            className={`order-2 min-w-0 lg:order-3 lg:sticky lg:top-4 lg:self-start ${
              isLiveMode ? "border-red-500/50 ring-1 ring-red-500/20" : ""
            }`}
          >
            <CardHeader className="border-b border-[var(--border)]">
              <div className="flex items-center justify-between gap-2">
                <CardTitle>
                  {isLiveMode
                    ? "Real Broker Order Ticket"
                    : uiMode === "beginner"
                      ? "Simple Paper Order"
                      : "Paper Order Ticket"}
                </CardTitle>
                <Badge
                  variant={
                    isLiveMode ? "danger" : uiMode === "beginner" ? "neutral" : "default"
                  }
                >
                  {isLiveMode
                    ? `${brokerStatus?.provider?.toUpperCase() || "BROKER"} LIVE`
                    : uiMode === "beginner"
                      ? "BEGINNER GUIDED"
                      : "LIVE QUOTE SIM"}
                </Badge>
              </div>
              {/* Execution Mode Switcher: Paper Safe Sim vs Real Broker Live */}
              <div className="mt-2 grid grid-cols-2 gap-1.5 rounded-lg border border-[var(--border)] bg-[var(--surface-alt)] p-1 text-[11px]">
                <button
                  type="button"
                  onClick={() => {
                    setExecutionMode("paper");
                    setConfirmOpen(false);
                  }}
                  className={`rounded-md px-2 py-1 font-semibold transition ${
                    !isLiveMode
                      ? "bg-emerald-600 text-white shadow-sm"
                      : "text-[var(--muted-foreground)] hover:text-[var(--foreground)]"
                  }`}
                >
                  Paper (Safe Sim)
                </button>
                <button
                  type="button"
                  onClick={() => {
                    if (liveReady) {
                      setExecutionMode("live");
                      setConfirmOpen(false);
                    } else {
                      setLiveBrokerModalOpen(true);
                    }
                  }}
                  className={`flex items-center justify-center gap-1 rounded-md px-2 py-1 font-semibold transition ${
                    isLiveMode
                      ? "bg-red-600 text-white shadow-sm"
                      : "text-[var(--muted-foreground)] hover:text-[var(--foreground)]"
                  }`}
                >
                  {liveReady ? <Unlock className="h-3 w-3" /> : <Lock className="h-3 w-3" />}
                  Real Broker (Live)
                </button>
              </div>
              <div className="mt-1.5 flex items-center justify-between gap-2 text-[11px] text-[var(--muted-foreground)]">
                <span>
                  {isLiveMode
                    ? `Real orders via ${brokerStatus?.provider?.toUpperCase()} (${brokerStatus?.masked_account || "verified"}) · HMAC approval active.`
                    : uiMode === "beginner"
                      ? "Pick a budget in ₹ below — Stop Loss & Target Goal auto-protected."
                      : "Paper mode active · Real live prices + Risk Engine."}
                </span>
                <button
                  type="button"
                  onClick={() => setLiveBrokerModalOpen(true)}
                  className="inline-flex shrink-0 items-center gap-1 font-semibold text-emerald-700 hover:underline dark:text-emerald-400"
                >
                  <KeyRound className="h-3 w-3" />
                  Broker Setup
                </button>
              </div>
            </CardHeader>
            <CardContent className="space-y-3 pt-4 text-xs">
              {/* Live Symbol & Portfolio Account Strip */}
              <div className="rounded-lg border border-[var(--border)] bg-[var(--surface-alt)] p-2.5">
                <div className="flex items-center justify-between">
                  <span className="font-bold">{selectedSymbol}</span>
                  <span className="font-mono font-bold text-emerald-700 dark:text-emerald-400">
                    {quote?.price ? `${formatMoney(quote.price, quote.currency)} (${quote.currency})` : "Quote N/A"}
                  </span>
                </div>
                <div className="mt-1 flex items-center justify-between text-[11px] text-[var(--muted-foreground)]">
                  <span>
                    {isLiveMode ? "Broker Cash:" : "Cash:"}{" "}
                    <strong className="font-mono text-[var(--foreground)]">
                      {formatMoney(
                        cashBalance,
                        isLiveMode ? (brokerStatus?.currency || "INR") : (portfolio?.currency || "INR")
                      )}
                    </strong>
                    {!isLiveMode && cashBalance < 10000 && (
                      <button
                        type="button"
                        onClick={() => void handleResetPortfolio()}
                        className="ml-1.5 text-[10px] font-semibold text-emerald-700 hover:underline dark:text-emerald-400"
                      >
                        Reset ₹10L
                      </button>
                    )}
                  </span>
                  <span>
                    {isLiveMode ? "Broker Held:" : "Held:"}{" "}
                    <strong>
                      {isLiveMode
                        ? liveSymbolHeldQty === null
                          ? "Checking..."
                          : liveSymbolHeldQty
                        : (activePosition?.quantity ?? 0)}
                    </strong>
                    {!isLiveMode && activePosition && activePosition.unrealized_pnl !== undefined
                      ? ` (${activePosition.unrealized_pnl >= 0 ? "+" : ""}${activePosition.unrealized_pnl.toFixed(1)})`
                      : ""}
                  </span>
                </div>
              </div>

              <div className="grid grid-cols-2 gap-2">
                <Button
                  size="sm"
                  variant={side === "BUY" ? "default" : "secondary"}
                  onClick={() => {
                    setSide("BUY");
                    setConfirmOpen(false);
                  }}
                >
                  BUY
                </Button>
                <Button
                  size="sm"
                  variant={side === "SELL" ? "destructive" : "secondary"}
                  onClick={() => {
                    setSide("SELL");
                    setConfirmOpen(false);
                    if (heldTicketQty > 0) {
                      setQuantity(String(heldTicketQty));
                    }
                  }}
                >
                  SELL
                </Button>
              </div>

              {/* Beginner Quick Budget Picker & Custom INR Invest Box */}
              {uiMode === "beginner" && side === "BUY" && (
                <div className="space-y-2 rounded-lg border border-emerald-600/30 bg-emerald-500/5 p-2.5">
                  <div className="flex items-center justify-between">
                    <span className="text-[11px] font-semibold text-[var(--foreground)]">
                      Invest Budget (Auto Qty + Safety SL)
                    </span>
                    <button
                      type="button"
                      onClick={() => applyQuickSize(1)}
                      disabled={!quote?.price || quote.price <= 0}
                      className="text-[10px] font-semibold text-emerald-700 hover:underline disabled:opacity-40 dark:text-emerald-400"
                    >
                      Max Safe
                    </button>
                  </div>
                  <div className="flex items-center gap-1.5">
                    <span className="font-mono text-xs font-bold text-[var(--muted-foreground)]">₹</span>
                    <input
                      type="number"
                      min="100"
                      step="500"
                      value={beginnerBudgetInput}
                      onChange={(e) => {
                        const val = e.target.value;
                        setBeginnerBudgetInput(val);
                        const num = Number(val);
                        if (Number.isFinite(num) && num > 0) {
                          applyBeginnerBudgetInr(num);
                        }
                      }}
                      placeholder="Enter INR amount e.g. 10000"
                      className="w-full rounded-md border border-[var(--border)] bg-[var(--card)] px-2.5 py-1.5 font-mono text-xs"
                    />
                  </div>
                  <div className="grid grid-cols-3 gap-1.5">
                    {[5000, 15000, 50000].map((amt) => (
                      <button
                        key={amt}
                        type="button"
                        onClick={() => applyBeginnerBudgetInr(amt)}
                        disabled={!quote?.price || quote.price <= 0}
                        className="rounded-md border border-emerald-600/40 bg-[var(--card)] px-2 py-1.5 font-mono text-[11px] font-semibold text-emerald-700 transition hover:bg-emerald-600 hover:text-white disabled:opacity-40 dark:text-emerald-400"
                      >
                        ₹{amt.toLocaleString("en-IN")}
                      </button>
                    ))}
                  </div>
                </div>
              )}

              {/* Beginner SELL Helper: Quick Sell % or Switch to Held Positions */}
              {uiMode === "beginner" && side === "SELL" && (
                <div className="space-y-1.5 rounded-lg border border-red-500/30 bg-red-500/5 p-2.5 text-[11px]">
                  {heldTicketQty > 0 ? (
                    <>
                      <div className="flex items-center justify-between font-semibold text-[var(--foreground)]">
                        <span>{isLiveMode ? "Broker Holding:" : "Holding:"} {heldTicketQty} units</span>
                        {!isLiveMode && activePosition && (
                          <span className="font-mono">
                            Avg {formatMoney(activePosition.avg_entry_price, activeCurrency)}
                          </span>
                        )}
                      </div>
                      <div className="grid grid-cols-3 gap-1.5">
                        {[
                          { label: "Sell 25%", frac: 0.25 },
                          { label: "Sell 50%", frac: 0.5 },
                          { label: "Sell All", frac: 1.0 },
                        ].map((b) => (
                          <button
                            key={b.label}
                            type="button"
                            onClick={() => applyQuickSize(b.frac)}
                            className="rounded-md border border-red-500/40 bg-[var(--card)] px-2 py-1 font-semibold text-red-600 transition hover:bg-red-600 hover:text-white dark:text-red-400"
                          >
                            {b.label}
                          </button>
                        ))}
                      </div>
                    </>
                  ) : (
                    <div className="space-y-1.5 text-[var(--muted-foreground)]">
                      <div>
                        Aapke {isLiveMode ? "broker account" : "paper account"} me abhi <strong>{selectedSymbol}</strong> ki koi holding nahi hai. Pehle BUY karein{!isLiveMode ? " ya held stock select karein" : ""}.
                      </div>
                      {!isLiveMode && portfolio && portfolio.positions.length > 0 && (
                        <div className="flex flex-wrap gap-1">
                          {portfolio.positions.map((pos) => (
                            <button
                              key={pos.canonical_symbol}
                              type="button"
                              onClick={() => {
                                setSelectedSymbol(pos.canonical_symbol);
                                setQuantity(String(pos.quantity));
                              }}
                              className="rounded border border-[var(--border)] bg-[var(--card)] px-2 py-0.5 font-mono text-[10px] font-semibold text-[var(--foreground)] hover:border-emerald-600"
                            >
                              {pos.canonical_symbol} ({pos.quantity})
                            </button>
                          ))}
                        </div>
                      )}
                    </div>
                  )}
                </div>
              )}

              {(uiMode === "pro" || proTicketExpanded) && (
                <div className="space-y-1">
                  <label className="text-[var(--muted-foreground)]">Order Type</label>
                  <div className="grid grid-cols-2 gap-1.5">
                    {(["MARKET", "LIMIT"] as const).map((ot) => (
                      <button
                        key={ot}
                        type="button"
                        onClick={() => {
                          setOrderType(ot);
                          if (ot === "LIMIT" && (!limitPrice || Number(limitPrice) <= 0) && quote?.price) {
                            setLimitPrice(String(quote.price));
                          }
                        }}
                        className={`rounded-md border px-2 py-1.5 font-semibold transition ${orderType === ot
                            ? "border-emerald-600 bg-emerald-600 text-white"
                            : "border-[var(--border)] bg-[var(--surface-alt)] text-[var(--muted-foreground)]"
                          }`}
                      >
                        {ot}
                      </button>
                    ))}
                  </div>
                </div>
              )}

              <div className="space-y-1">
                <div className="flex items-center justify-between">
                  <label className="text-[var(--muted-foreground)]">
                    {uiMode === "beginner" ? "Shares / Units to Trade" : "Quantity"}
                  </label>
                  <div className="flex gap-1">
                    {[
                      { label: "25%", frac: 0.25 },
                      { label: "50%", frac: 0.5 },
                      { label: side === "BUY" ? "Max" : "All", frac: 1.0 },
                    ].map((qBtn) => (
                      <button
                        key={qBtn.label}
                        type="button"
                        onClick={() => applyQuickSize(qBtn.frac)}
                        className="rounded border border-[var(--border)] bg-[var(--surface-alt)] px-1.5 py-0.5 text-[10px] font-medium hover:border-emerald-600"
                      >
                        {qBtn.label}
                      </button>
                    ))}
                  </div>
                </div>
                <input
                  type="number"
                  step="any"
                  min="0"
                  value={quantity}
                  onChange={(e) => setQuantity(e.target.value)}
                  className="w-full rounded-md border border-[var(--border)] bg-[var(--surface-alt)] px-3 py-2 font-mono"
                />
              </div>

              {uiMode === "beginner" && beginnerRiskPreview && (
                <div className="space-y-1.5 rounded-lg border border-sky-500/30 bg-sky-500/5 p-2.5 text-[11px]">
                  <div className="flex items-center justify-between font-semibold text-[var(--foreground)]">
                    <span>Safety &amp; Profit Preview</span>
                    {proposal?.proposal.stop_loss && !beginnerRiskPreview.slFromManual && (
                      <button
                        type="button"
                        onClick={() => {
                          if (proposal.proposal.stop_loss) setStopLossInput(String(proposal.proposal.stop_loss));
                          if (proposal.proposal.take_profit) setTakeProfitInput(String(proposal.proposal.take_profit));
                        }}
                        className="text-[10px] text-emerald-700 hover:underline dark:text-emerald-400"
                      >
                        Lock AI SL/TP
                      </button>
                    )}
                  </div>
                  <div className="flex justify-between">
                    <span className="text-[var(--muted-foreground)]">Total Cost ({activeCurrency})</span>
                    <span className="font-mono font-semibold text-[var(--foreground)]">
                      {formatMoney(ticketNotional, activeCurrency)}
                      {activeCurrency !== "INR" && activeFxToInr !== null
                        ? ` (≈ ${formatMoney(ticketNotional * activeFxToInr, "INR")})`
                        : ""}
                    </span>
                  </div>
                  {beginnerRiskPreview.maxLossNative !== null && (
                    <div className="flex justify-between text-red-600 dark:text-red-400">
                      <span>Max Loss (if Stop Loss hits)</span>
                      <span className="font-mono font-semibold">
                        -{formatMoney(beginnerRiskPreview.maxLossNative, activeCurrency)}
                        {activeCurrency !== "INR" && activeFxToInr !== null
                          ? ` (≈ -${formatMoney(beginnerRiskPreview.maxLossNative * activeFxToInr, "INR")})`
                          : ""}
                      </span>
                    </div>
                  )}
                  {beginnerRiskPreview.expectedGainNative !== null && (
                    <div className="flex justify-between text-emerald-700 dark:text-emerald-400">
                      <span>Target Profit (if Goal hits)</span>
                      <span className="font-mono font-semibold">
                        +{formatMoney(beginnerRiskPreview.expectedGainNative, activeCurrency)}
                        {activeCurrency !== "INR" && activeFxToInr !== null
                          ? ` (≈ +${formatMoney(beginnerRiskPreview.expectedGainNative * activeFxToInr, "INR")})`
                          : ""}
                      </span>
                    </div>
                  )}
                  <div className="text-[10px] text-[var(--muted-foreground)]">
                    {beginnerRiskPreview.slFromManual
                      ? "✅ Stop Loss & Take Profit armed on this order."
                      : "Tip: Click 'Lock AI SL/TP' or a ₹ Budget button to auto-attach Stop Loss."}
                  </div>
                </div>
              )}

              {uiMode === "beginner" && (
                <button
                  type="button"
                  onClick={() => setProTicketExpanded((prev) => !prev)}
                  className="text-[11px] font-medium text-[var(--muted-foreground)] underline hover:text-[var(--foreground)]"
                >
                  {proTicketExpanded ? "Hide Pro Ticket Options" : "Show Limit Price / Manual SL & Alerts"}
                </button>
              )}

              {(uiMode === "pro" || proTicketExpanded) && (
                <>
                  {orderType === "LIMIT" && (
                    <div className="space-y-1">
                      <div className="flex items-center justify-between">
                        <label className="text-[var(--muted-foreground)]">Limit Price</label>
                        {quote?.price && (
                          <button
                            type="button"
                            onClick={() => setLimitPrice(String(quote.price))}
                            className="text-[10px] font-medium text-emerald-700 hover:underline"
                          >
                            Use Live ({quote.price})
                          </button>
                        )}
                      </div>
                      <input
                        type="number"
                        step="any"
                        min="0"
                        value={limitPrice}
                        onChange={(e) => setLimitPrice(e.target.value)}
                        className="w-full rounded-md border border-[var(--border)] bg-[var(--surface-alt)] px-3 py-2 font-mono"
                      />
                      {quote?.price && Number(limitPrice) > 0 && (
                        <div className="text-[10px] text-[var(--muted-foreground)]">
                          {(side === "BUY" && Number(limitPrice) >= quote.price) ||
                            (side === "SELL" && Number(limitPrice) <= quote.price)
                            ? "Marketable — fills immediately at live market price."
                            : `Resting Limit — stays OPEN & auto-fills when live price reaches ${limitPrice}.`}
                        </div>
                      )}
                    </div>
                  )}

                  {/* Institutional TWAP Order Slicer (Paper Mode) */}
                  {!isLiveMode && (
                    <div className="space-y-1.5 rounded-lg border border-[var(--border)] bg-[var(--surface-alt)] p-2.5 text-[11px]">
                      <div className="flex items-center justify-between">
                        <span className="font-semibold text-[var(--foreground)]">
                          TWAP Execution Slicer
                        </span>
                        <button
                          type="button"
                          onClick={() => setTwapEnabled((v) => !v)}
                          className={`rounded px-2 py-0.5 text-[10px] font-bold transition ${
                            twapEnabled
                              ? "bg-emerald-600 text-white"
                              : "border border-[var(--border)] bg-[var(--card)] text-[var(--muted-foreground)]"
                          }`}
                        >
                          {twapEnabled ? "TWAP ON" : "Direct Order"}
                        </button>
                      </div>
                      {twapEnabled && (
                        <div className="grid grid-cols-2 gap-2 pt-1">
                          <div>
                            <label className="text-[10px] text-[var(--muted-foreground)]">Slices (2–12)</label>
                            <input
                              type="number"
                              min={2}
                              max={12}
                              value={twapSlices}
                              onChange={(e) => setTwapSlices(Math.min(12, Math.max(2, Number(e.target.value) || 4)))}
                              className="w-full rounded border border-[var(--border)] bg-[var(--card)] px-2 py-1 font-mono text-[11px]"
                            />
                          </div>
                          <div>
                            <label className="text-[10px] text-[var(--muted-foreground)]">Window (min)</label>
                            <input
                              type="number"
                              min={5}
                              max={240}
                              value={twapDuration}
                              onChange={(e) => setTwapDuration(Math.min(240, Math.max(5, Number(e.target.value) || 30)))}
                              className="w-full rounded border border-[var(--border)] bg-[var(--card)] px-2 py-1 font-mono text-[11px]"
                            />
                          </div>
                        </div>
                      )}
                      {twapResult && twapResult.executed && (
                        <div className="rounded border border-emerald-500/30 bg-emerald-500/5 px-2 py-1 text-[10px] text-emerald-700 dark:text-emerald-300">
                          TWAP Executed: {twapResult.executed_orders.length}/{twapResult.plan.slices_count} slices · Est. Slippage Saved:{" "}
                          {twapResult.plan.est_slippage_reduction_bps} bps
                        </div>
                      )}
                    </div>
                  )}

                  {/* Optional Bracket Stop Loss & Take Profit */}
                  <div className="space-y-1">
                    <div className="flex items-center justify-between">
                      <label className="text-[var(--muted-foreground)]">SL / TP Brackets (Optional)</label>
                      {proposal?.proposal.stop_loss && (
                        <button
                          type="button"
                          onClick={() => {
                            if (proposal.proposal.stop_loss) setStopLossInput(String(proposal.proposal.stop_loss));
                            if (proposal.proposal.take_profit) setTakeProfitInput(String(proposal.proposal.take_profit));
                          }}
                          className="text-[10px] font-medium text-emerald-700 hover:underline"
                        >
                          Use AI SL/TP
                        </button>
                      )}
                    </div>
                    <div className="grid grid-cols-2 gap-2">
                      <input
                        type="number"
                        step="any"
                        min="0"
                        placeholder="Stop Loss"
                        value={stopLossInput}
                        onChange={(e) => setStopLossInput(e.target.value)}
                        className="w-full rounded-md border border-[var(--border)] bg-[var(--surface-alt)] px-2.5 py-1.5 font-mono text-[11px]"
                      />
                      <input
                        type="number"
                        step="any"
                        min="0"
                        placeholder="Take Profit"
                        value={takeProfitInput}
                        onChange={(e) => setTakeProfitInput(e.target.value)}
                        className="w-full rounded-md border border-[var(--border)] bg-[var(--surface-alt)] px-2.5 py-1.5 font-mono text-[11px]"
                      />
                    </div>
                  </div>

                  {/* Live Pre-Trade Estimate & Risk Check */}
                  <div className="rounded-md border border-[var(--border)] bg-[var(--surface-alt)] p-2.5 text-[11px] text-[var(--muted-foreground)]">
                    <div className="flex justify-between">
                      <span>Est. Order Value ({activeCurrency})</span>
                      <span className="font-mono font-semibold text-[var(--foreground)]">
                        {ticketNotional > 0 ? formatMoney(ticketNotional, activeCurrency) : "—"}
                      </span>
                    </div>
                    {ticketNotional > 0 && activeCurrency !== "INR" && activeFxToInr !== null && (
                      <div className="mt-1 flex justify-between">
                        <span>INR Equiv. (1 {activeCurrency} = ₹{activeFxToInr.toFixed(2)})</span>
                        <span className="font-mono">{formatMoney(ticketNotional * activeFxToInr, "INR")}</span>
                      </div>
                    )}
                    <div className="mt-1 flex justify-between">
                      <span>Portfolio Impact</span>
                      <span className="font-mono">
                        {accountEquity > 0 && ticketNotional > 0
                          ? `${((ticketNotional / accountEquity) * 100).toFixed(2)}%`
                          : "—"}
                      </span>
                    </div>
                    <div className="mt-1 flex justify-between">
                      <span>Risk Limits</span>
                      <span className="font-mono">
                        {maxPositionPct}% pos · {maxOrderNotional.toLocaleString()} max
                      </span>
                    </div>
                  </div>

                  {/* Live Price Alert Setter */}
                  <div className="space-y-1.5 rounded-lg border border-[var(--border)] bg-[var(--surface-alt)] p-2.5">
                    <div className="flex items-center justify-between text-[11px] font-semibold">
                      <span className="flex items-center gap-1.5">
                        <Bell className="h-3.5 w-3.5 text-emerald-600 dark:text-emerald-400" />
                        Live Price Alert ({selectedSymbol})
                      </span>
                      <span className="font-mono text-[10px] text-[var(--muted-foreground)]">
                        {priceAlerts.filter((a) => !a.triggered).length} active
                      </span>
                    </div>
                    <div className="flex gap-1.5">
                      <input
                        type="number"
                        step="any"
                        min="0"
                        placeholder={`Target price (${activeCurrency})`}
                        value={alertPriceInput}
                        onChange={(e) => setAlertPriceInput(e.target.value)}
                        className="w-full rounded border border-[var(--border)] bg-[var(--card)] px-2 py-1 font-mono text-[11px]"
                      />
                      <Button size="sm" variant="outline" onClick={handleAddPriceAlert} className="text-[11px]">
                        Set Alert
                      </Button>
                    </div>
                    {priceAlerts.slice(0, 3).map((a) => (
                      <div
                        key={a.id}
                        className="flex items-center justify-between text-[10px] text-[var(--muted-foreground)]"
                      >
                        <span>
                          {a.symbol} {a.direction === "above" ? "≥" : "≤"} {a.target.toLocaleString()}{" "}
                          {a.triggered ? "✅ Triggered" : "⏳ Watching"}
                        </span>
                        <button
                          type="button"
                          onClick={() => setPriceAlerts((prev) => prev.filter((x) => x.id !== a.id))}
                          className="text-red-500 hover:underline"
                        >
                          Remove
                        </button>
                      </div>
                    ))}
                  </div>
                </>
              )}

              {ticketValidationErrors.length > 0 && (
                <div className="space-y-1.5 rounded-md border border-amber-500/40 bg-amber-500/10 px-2.5 py-2 text-[11px] text-amber-800 dark:text-amber-200">
                  <div>{ticketValidationErrors[0]}</div>
                  {(ticketValidationErrors[0].includes("exceeds max") ||
                    ticketValidationErrors[0].includes("exceeds 10%") ||
                    ticketValidationErrors[0].includes("limit")) && (
                    <button
                      type="button"
                      disabled={adjustingLimits}
                      onClick={() => void handleRaisePaperRiskCap()}
                      className="font-semibold text-emerald-700 underline hover:text-emerald-800 dark:text-emerald-300"
                    >
                      {adjustingLimits
                        ? "Updating limits..."
                        : isLiveMode
                          ? "Raise Risk Limit (25% Pos · 5,00,000 Max) →"
                          : "Raise Paper Risk Limit (25% Pos · 5,00,000 Max) →"}
                    </button>
                  )}
                </div>
              )}

              {orders.filter((o) => o.status === "open" && o.canonical_symbol === selectedSymbol).length > 0 && (
                <div className="space-y-1 rounded-md border border-sky-500/30 bg-sky-500/5 p-2 text-[11px]">
                  <div className="font-semibold text-sky-800 dark:text-sky-300">
                    Open Pending Orders ({selectedSymbol})
                  </div>
                  {orders
                    .filter((o) => o.status === "open" && o.canonical_symbol === selectedSymbol)
                    .slice(0, 3)
                    .map((o) => (
                      <div key={o.id} className="flex items-center justify-between gap-2">
                        <span className="font-mono text-[10px]">
                          {o.side} {o.quantity} @ {o.limit_price?.toLocaleString() ?? "MKT"}
                        </span>
                        <button
                          type="button"
                          onClick={() => void handleCancelOpenOrder(o.id)}
                          className="text-[10px] font-semibold text-red-600 hover:underline"
                        >
                          Cancel
                        </button>
                      </div>
                    ))}
                </div>
              )}

              {!confirmOpen ? (
                <Button
                  className="w-full"
                  variant={side === "SELL" ? "destructive" : "default"}
                  onClick={() => {
                    if (
                      uiMode === "beginner" &&
                      side === "BUY" &&
                      !stopLossInput.trim() &&
                      quote?.price
                    ) {
                      const dec = quote.price < 10 ? 4 : 2;
                      setStopLossInput(
                        String(
                          proposal?.proposal.stop_loss ??
                            Number((quote.price * 0.95).toFixed(dec))
                        )
                      );
                      setTakeProfitInput(
                        String(
                          proposal?.proposal.take_profit ??
                            Number((quote.price * 1.1).toFixed(dec))
                        )
                      );
                    }
                    setConfirmOpen(true);
                  }}
                  disabled={submittingOrder || ticketValidationErrors.length > 0}
                >
                  {submittingOrder
                    ? "Submitting Order..."
                    : isLiveMode
                      ? `Review REAL ${side} Order (${validTicketQty} qty)`
                      : uiMode === "beginner"
                        ? `Place Simple ${side} Order (${validTicketQty} qty)`
                        : `Review & Submit ${side} Order`}
                </Button>
              ) : (
                <div
                  className={`space-y-2 rounded-lg border p-3 ${
                    isLiveMode
                      ? "border-red-500/60 bg-red-500/10"
                      : "border-amber-500/40 bg-amber-500/10"
                  }`}
                >
                  <div
                    className={`font-semibold ${
                      isLiveMode
                        ? "text-red-700 dark:text-red-300"
                        : "text-amber-800 dark:text-amber-200"
                    }`}
                  >
                    {isLiveMode
                      ? `Confirm REAL-MONEY Order (${brokerStatus?.provider?.toUpperCase() || "LIVE BROKER"})`
                      : "Confirm Paper Order Execution"}
                  </div>
                  <p
                    className={`text-[11px] ${
                      isLiveMode
                        ? "text-red-900/90 dark:text-red-100/90"
                        : "text-amber-900/80 dark:text-amber-100/80"
                    }`}
                  >
                    {side} {quantity} {selectedSymbol} ({orderType}
                    {orderType === "LIMIT" ? ` @ ${limitPrice}` : ` @ Live ~${quote?.price ?? "—"}`})
                    {stopLossInput ? ` · SL ${stopLossInput}` : ""}
                    {takeProfitInput ? ` · TP ${takeProfitInput}` : ""}
                  </p>
                  {isLiveMode && (
                    <p className="text-[10px] font-medium text-red-700 dark:text-red-300">
                      Real-money execution: generates a single-use HMAC approval token and submits this {side} order directly to {brokerStatus?.provider?.toUpperCase()}.
                    </p>
                  )}
                  <div className="flex gap-2">
                    <Button
                      size="sm"
                      variant={isLiveMode ? "destructive" : "default"}
                      className="flex-1"
                      disabled={submittingOrder}
                      onClick={handleConfirmOrder}
                    >
                      {submittingOrder
                        ? "Executing..."
                        : isLiveMode
                          ? `Approve & Send Real ${side}`
                          : "Confirm Submit"}
                    </Button>
                    <Button
                      size="sm"
                      variant="outline"
                      onClick={() => setConfirmOpen(false)}
                    >
                      Cancel
                    </Button>
                  </div>
                </div>
              )}

              {lastOrderResult && (
                <div
                  className={`rounded-lg border p-3 text-[11px] ${
                    lastOrderResult.status === "filled" || lastOrderResult.status === "submitted"
                      ? "border-emerald-500/40 bg-emerald-500/10 text-emerald-800 dark:text-emerald-200"
                      : lastOrderResult.status === "open"
                        ? "border-sky-500/40 bg-sky-500/10 text-sky-800 dark:text-sky-200"
                        : "border-red-500/40 bg-red-500/10 text-red-800 dark:text-red-200"
                  }`}
                >
                  <div className="flex items-center justify-between gap-1.5 font-semibold">
                    <span className="flex items-center gap-1.5">
                      <CheckCircle2 className="h-3.5 w-3.5" />
                      {lastOrderResult.mode === "live" ? "LIVE " : ""}Order {lastOrderResult.status.toUpperCase()}
                      {lastOrderResult.idempotent_replay ? " (Replay)" : ""}
                    </span>
                    {lastOrderResult.avg_fill_price ? (
                      <span className="font-mono">@ {lastOrderResult.avg_fill_price.toLocaleString()}</span>
                    ) : lastOrderResult.limit_price ? (
                      <span className="font-mono">Limit @ {lastOrderResult.limit_price.toLocaleString()}</span>
                    ) : null}
                  </div>
                  {lastOrderResult.external_order_id && (
                    <p className="mt-1 font-mono text-[10px]">
                      Broker Order ID: {lastOrderResult.external_order_id}
                    </p>
                  )}
                  {lastOrderResult.error_detail && (
                    <p className="mt-1 text-[10px] font-medium">
                      Broker Error: {lastOrderResult.error_detail}
                    </p>
                  )}
                  {lastOrderResult.status === "open" && (
                    <p className="mt-1">
                      Waiting for live price to reach {lastOrderResult.limit_price}. Auto-fills in real time!
                    </p>
                  )}
                  {lastOrderResult.risk_check.reasons.length > 0 && (
                    <ul className="mt-1 list-disc pl-4">
                      {lastOrderResult.risk_check.reasons.map((r, i) => (
                        <li key={i}>{r}</li>
                      ))}
                    </ul>
                  )}
                  <div className="mt-2 flex items-center justify-between gap-2 border-t border-current/15 pt-1.5">
                    <span>
                      Qty: <strong className="font-mono">{lastOrderResult.quantity}</strong>
                      {lastOrderResult.stop_loss ? ` · SL ${lastOrderResult.stop_loss}` : ""}
                      {lastOrderResult.take_profit ? ` · TP ${lastOrderResult.take_profit}` : ""}
                    </span>
                    <button
                      type="button"
                      onClick={() => setActiveTab("portfolio")}
                      className="font-semibold underline"
                    >
                      View Portfolio →
                    </button>
                  </div>
                </div>
              )}
            </CardContent>
          </Card>
        </div>

        {/* Mandatory Regulatory & Risk Disclosure Footer */}
        <footer className="flex flex-col gap-2 rounded-xl border border-[var(--border)] bg-[var(--card)] px-4 py-3 text-[11px] text-[var(--muted-foreground)] sm:flex-row sm:items-center sm:justify-between">
          <div className="flex items-start gap-2 sm:items-center">
            <ShieldCheck className="mt-0.5 h-4 w-4 shrink-0 text-emerald-600 dark:text-emerald-400 sm:mt-0" />
            <span>
              <strong>Legal &amp; Risk Disclosure:</strong> Educational &amp; Paper-Simulation research software only —{" "}
              <strong>NOT</strong> SEBI-registered Investment Advice or SEC/FINRA brokerage. Past 10Y ML/backtest projections do not guarantee future profits.
            </span>
          </div>
          <button
            type="button"
            onClick={() => setLegalModalOpen(true)}
            className="shrink-0 font-semibold text-emerald-700 hover:underline dark:text-emerald-400"
          >
            View Security &amp; Legal Terms
          </button>
        </footer>

        {legalModalOpen && (
          <div
            className="fixed inset-0 z-50 flex items-center justify-center bg-black/50 p-4"
            role="dialog"
            aria-modal="true"
            aria-labelledby="legal-modal-title"
          >
            <div className="max-h-[85vh] w-full max-w-xl overflow-y-auto rounded-xl border border-[var(--border)] bg-[var(--card)] p-5 shadow-2xl">
              <div className="flex items-center justify-between border-b border-[var(--border)] pb-3">
                <div className="flex items-center gap-2">
                  <Scale className="h-5 w-5 text-emerald-600 dark:text-emerald-400" />
                  <h2 id="legal-modal-title" className="text-base font-bold">
                    Legal Compliance &amp; Security Architecture
                  </h2>
                </div>
                <Button size="sm" variant="outline" onClick={() => setLegalModalOpen(false)}>
                  Close
                </Button>
              </div>
              <div className="mt-4 space-y-3 text-xs leading-relaxed text-[var(--muted-foreground)]">
                <div className="rounded-lg border border-amber-500/30 bg-amber-500/10 p-3 text-amber-900 dark:text-amber-100">
                  <p className="font-semibold">1. Regulatory Classification (SEBI / SEC / FINRA)</p>
                  <p className="mt-1">
                    Pretell is strictly an educational market-analytics, charting, backtesting, and simulated paper-trading software tool. It is{" "}
                    <strong>NOT</strong> registered with SEBI (Investment Adviser / Research Analyst) or the US SEC/FINRA, and does not provide personalized investment advice or portfolio management services.
                  </p>
                </div>
                <div className="rounded-lg border border-[var(--border)] bg-[var(--surface-alt)] p-3">
                  <p className="font-semibold text-[var(--foreground)]">2. No Guaranteed Returns &amp; Market Risk</p>
                  <p className="mt-1">
                    Equities, derivatives, forex, and crypto involve substantial risk of financial loss. Technical indicators, backtests, and 10Y statistical ML forecasts are historical probability estimates and{" "}
                    <strong>never guarantee future returns</strong>. Users make all decisions independently and are solely responsible for compliance with local tax and securities laws.
                  </p>
                </div>
                <div className="rounded-lg border border-[var(--border)] bg-[var(--surface-alt)] p-3">
                  <p className="font-semibold text-[var(--foreground)]">3. Authorized Public Market Data Only</p>
                  <p className="mt-1">
                    Market quotes and historical bars use official/public APIs (Yahoo Finance, Binance Public WebSocket/REST, Frankfurter ECB, FRED). Zero unauthorized scraping bypasses or fabricated price feeds are used.
                  </p>
                </div>
                <div className="rounded-lg border border-[var(--border)] bg-[var(--surface-alt)] p-3">
                  <p className="font-semibold text-[var(--foreground)]">4. Hardened Application Security</p>
                  <ul className="mt-1 list-disc space-y-1 pl-4">
                    <li>Default Paper-Only Lock (real-money execution disabled by default server-side).</li>
                    <li>Strict Content-Security-Policy (CSP), X-Frame-Options (anti-clickjacking), nosniff, and Referrer protection.</li>
                    <li>Trusted-Host validation, strict CORS policy, payload cap (256 KB), and per-IP sliding-window rate limiting.</li>
                    <li>Automatic secret redaction in audit logs, strict user-ID sanitization, SSRF host allowlisting, and constant-time API key verification (<code className="font-mono">ENGINE_API_KEY</code>).</li>
                  </ul>
                </div>
              </div>
            </div>
          </div>
        )}

        <LiveBrokerModal
          open={liveBrokerModalOpen}
          onClose={() => setLiveBrokerModalOpen(false)}
          brokerStatus={brokerStatus}
          controls={controls}
          onUpdated={async (autoEnableLive) => {
            await refreshAccountState();
            if (autoEnableLive) {
              setExecutionMode("live");
              setConfirmOpen(false);
            }
          }}
        />
      </div>
    </div>
  );
}
