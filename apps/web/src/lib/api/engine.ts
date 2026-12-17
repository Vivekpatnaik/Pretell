export type AssetClass =
  | "equity"
  | "etf"
  | "forex"
  | "crypto"
  | "future"
  | "option"
  | "bond";

export interface CountryOption {
  code: string;
  name: string;
  exchanges: string;
}

export interface DirectoryResponse {
  country: string;
  total: number;
  offset: number;
  limit: number;
  has_more: boolean;
  source: string;
  instruments: Instrument[];
  initial_quotes: QuoteResponse[];
}

export interface Instrument {
  canonical_symbol: string;
  name: string;
  asset_class: AssetClass;
  exchange: string;
  currency: string;
  lot_size: number;
  tick_size: number;
  metadata: Record<string, unknown>;
}

export interface OHLCVBar {
  time: number;
  open: number;
  high: number;
  low: number;
  close: number;
  volume: number;
}

export interface CurrencyContext {
  instrument_currency: string;
  instrument_symbol: string;
  instrument_currency_name: string;
  account_currency: string;
  account_symbol: string;
  fx_available: boolean;
  fx_source: string;
  fx_as_of: string | null;
  rate_inst_to_account: number | null;
  rate_account_to_inst: number | null;
  rate_inst_to_usd: number | null;
  rate_inst_to_inr: number | null;
  pair_label: string;
}

export interface FxRatesSnapshot {
  available: boolean;
  base: string;
  source: string;
  as_of: string;
  rates_per_usd: Record<string, number>;
  inr_per_usd: number | null;
  currencies: Record<string, { code: string; symbol: string; name: string; decimals: number }>;
}

export interface ShortTermTimeframeItem {
  timeframe: string;
  label: string;
  stance: "BUY" | "SELL" | "HOLD";
  verdict_label: string;
  score: number;
  last_close?: number | null;
  ema9?: number | null;
  ema20?: number | null;
  vwap?: number | null;
  rsi14?: number | null;
  macd_hist?: number | null;
  supertrend_dir?: number | null;
  trend_regime?: string;
  bar_change_pct?: number;
}

export interface IntradayPredictionHorizon {
  label: string;
  bars_ahead: number;
  prob_up_pct: number;
  expected_return_pct: number;
  predicted_price: number;
  oos_accuracy_pct: number;
  signal: "BULLISH" | "BEARISH" | "NEUTRAL";
  top_drivers: string[];
}

export interface IntradayLivePrediction {
  available: boolean;
  reason?: string;
  timeframe?: string;
  bars_trained?: number;
  live_spot?: number;
  live_bar_iso?: string;
  active_key?: string;
  signal?: "BULLISH" | "BEARISH" | "NEUTRAL";
  prob_up_pct?: number;
  expected_return_pct?: number;
  predicted_price?: number;
  oos_accuracy_pct?: number;
  top_drivers?: string[];
  horizons?: Record<string, IntradayPredictionHorizon>;
}

export interface ShortTermPulseResponse {
  available: boolean;
  canonical_symbol: string;
  bias: "BULLISH" | "BEARISH" | "SIDEWAYS" | "UNAVAILABLE";
  verdict_badge: string;
  composite_score: number;
  price?: number | null;
  change_pct?: number | null;
  currency?: string;
  vwap_15m?: number | null;
  vwap_status?: string;
  ema9_15m?: number | null;
  ema20_15m?: number | null;
  rsi14_15m?: number | null;
  supertrend_dir_15m?: number | null;
  data_source?: string;
  is_delayed?: boolean;
  latest_bar_iso?: string | null;
  market_session?: MarketSessionStatus;
  live_prediction?: IntradayLivePrediction;
  timeframes: ShortTermTimeframeItem[];
  reasons: string[];
  error_detail?: string;
  evaluated_at?: string;
}

export interface MarketMoodInfo {
  available: boolean;
  country?: string;
  symbol?: string;
  name?: string;
  price?: number | null;
  currency?: string;
  change_pct?: number | null;
  mood: "RISK_ON" | "NEUTRAL" | "RISK_OFF";
  label: string;
  guidance?: string;
  short_term?: ShortTermPulseResponse;
}

export interface MTFConfluenceItem {
  timeframe: string;
  label: string;
  verdict_label: string;
  stance: "BUY" | "SELL" | "HOLD";
  score: number;
  trend_regime: string;
}

export interface MTFConfluenceSummary {
  timeframes: MTFConfluenceItem[];
  buy_count: number;
  sell_count: number;
  total_checked: number;
  aligned_direction: "BUY" | "SELL" | "HOLD";
  alignment_summary: string;
}

export interface PreTradeChecklist {
  clarity_score: number;
  passes: number;
  total_checks: number;
  summary: string;
  items: Array<{
    id: string;
    status: "pass" | "warn" | "fail";
    title: string;
    detail: string;
  }>;
}

export interface HistoricalProofInfo {
  available: boolean;
  reason?: string;
  strategy?: string;
  bars_tested?: number;
  closed_trades?: number;
  win_rate_pct?: number;
  total_return_pct?: number;
  sharpe_ratio?: number;
  max_drawdown_pct?: number;
}

export interface HeldPositionAdvice {
  canonical_symbol: string;
  quantity?: number;
  current_price?: number;
  unrealized_pnl?: number;
  unrealized_pnl_pct?: number;
  confluence_score?: number;
  recommendation: string;
  urgency: "default" | "warning" | "danger" | "neutral";
  suggested_trailing_sl?: number | null;
  reason: string;
}

export interface MarketSessionStatus {
  exchange: string;
  timezone: string;
  is_open: boolean;
  session_state: "OPEN" | "PRE_MARKET" | "AFTER_HOURS" | "CLOSED" | "LIVE_24_7";
  session_label: string;
  trading_hours: string;
  exchange_time: string;
  ist_time: string;
  utc_time_iso: string;
  utc_epoch_ms?: number;
  clock_source?: string;
}

export interface MarketSeriesResponse {
  canonical_symbol: string;
  timeframe: string;
  source: string;
  status: "ok" | "delayed" | "rate_limited" | "unavailable" | "unsupported";
  is_delayed: boolean;
  delay_note: string;
  as_of: string;
  bars: OHLCVBar[];
  error_detail?: string | null;
}

export interface QuoteResponse {
  canonical_symbol: string;
  asset_class: AssetClass;
  currency: string;
  source: string;
  status: "ok" | "delayed" | "rate_limited" | "unavailable" | "unsupported";
  is_delayed: boolean;
  price: number | null;
  open_price?: number | null;
  day_high?: number | null;
  day_low?: number | null;
  prev_close?: number | null;
  change_pct: number | null;
  volume: number | null;
  as_of: string | null;
  error_detail?: string | null;
}

export interface IndicatorPoint {
  time: number;
  value: number;
}

export interface SignalMarker {
  time: number;
  side: "BUY" | "SELL";
  price: number;
  label: string;
  strength?: "strong" | "normal";
}

export interface IndicatorScoreItem {
  name: string;
  category: string;
  value: string;
  signal: "Bullish" | "Bearish" | "Neutral";
  explanation: string;
}

export interface IndicatorsResponse {
  canonical_symbol: string;
  available: boolean;
  reason?: string;
  snapshot: {
    last_close?: number | null;
    ema9?: number | null;
    ema20?: number | null;
    ema50?: number | null;
    ema100?: number | null;
    ema200?: number | null;
    hma20?: number | null;
    wma20?: number | null;
    dema20?: number | null;
    tema20?: number | null;
    sma20?: number | null;
    sma50?: number | null;
    sma200?: number | null;
    alligator_jaw?: number | null;
    alligator_teeth?: number | null;
    alligator_lips?: number | null;
    camarilla_h3?: number | null;
    camarilla_h4?: number | null;
    camarilla_l3?: number | null;
    camarilla_l4?: number | null;
    mom10?: number | null;
    rvi10?: number | null;
    chaikin_osc?: number | null;
    dpo20?: number | null;
    eom14?: number | null;
    mass25?: number | null;
    vol_osc?: number | null;
    kst?: number | null;
    coppock?: number | null;
    bull_power?: number | null;
    bear_power?: number | null;
    hv20?: number | null;
    stddev20?: number | null;
    linreg_mid?: number | null;
    linreg_upper?: number | null;
    linreg_lower?: number | null;
    chandelier_long?: number | null;
    chandelier_short?: number | null;
    vwap?: number | null;
    supertrend?: number | null;
    supertrend_dir?: number | null;
    psar?: number | null;
    psar_dir?: number | null;
    ichimoku_tenkan?: number | null;
    ichimoku_kijun?: number | null;
    donchian_high?: number | null;
    donchian_low?: number | null;
    keltner_upper?: number | null;
    keltner_lower?: number | null;
    keltner_squeeze?: boolean;
    rsi14?: number | null;
    stoch_rsi_k?: number | null;
    stoch_rsi_d?: number | null;
    macd?: number | null;
    macd_signal?: number | null;
    macd_hist?: number | null;
    stoch_k?: number | null;
    stoch_d?: number | null;
    cci20?: number | null;
    willr14?: number | null;
    adx14?: number | null;
    plus_di?: number | null;
    minus_di?: number | null;
    aroon_up?: number | null;
    aroon_down?: number | null;
    vi_plus?: number | null;
    vi_minus?: number | null;
    chop14?: number | null;
    zscore20?: number | null;
    mfi14?: number | null;
    obv_rising?: boolean;
    ad_rising?: boolean;
    roc12?: number | null;
    ao?: number | null;
    trix15?: number | null;
    uo?: number | null;
    cmf20?: number | null;
    force13?: number | null;
    bb_upper?: number | null;
    bb_lower?: number | null;
    atr14?: number | null;
    atr_pct?: number | null;
    volume_ratio_20?: number | null;
    pivot?: number | null;
    resistance_1?: number | null;
    resistance_2?: number | null;
    support_1?: number | null;
    support_2?: number | null;
    swing_high_20?: number | null;
    swing_low_20?: number | null;
    fib_382?: number | null;
    fib_500?: number | null;
    fib_618?: number | null;
    trend_regime?: string;
    market_state?: string;
    hist_signal_count?: number;
    hist_win_rate_pct?: number | null;
    hist_profit_factor?: number | null;
  };
  interpretations?: {
    rsi?: string;
    macd?: string;
    adx?: string;
    stoch?: string;
    volume?: string;
    regime?: string;
  };
  scoreboard?: IndicatorScoreItem[];
  overlays: {
    ema9?: IndicatorPoint[];
    ema20?: IndicatorPoint[];
    ema50?: IndicatorPoint[];
    ema100?: IndicatorPoint[];
    ema200?: IndicatorPoint[];
    hma20?: IndicatorPoint[];
    wma20?: IndicatorPoint[];
    dema20?: IndicatorPoint[];
    tema20?: IndicatorPoint[];
    sma20?: IndicatorPoint[];
    sma50?: IndicatorPoint[];
    sma200?: IndicatorPoint[];
    alligator_jaw?: IndicatorPoint[];
    alligator_teeth?: IndicatorPoint[];
    alligator_lips?: IndicatorPoint[];
    env_upper?: IndicatorPoint[];
    env_lower?: IndicatorPoint[];
    linreg_mid?: IndicatorPoint[];
    linreg_upper?: IndicatorPoint[];
    linreg_lower?: IndicatorPoint[];
    chandelier_long?: IndicatorPoint[];
    chandelier_short?: IndicatorPoint[];
    vwap?: IndicatorPoint[];
    supertrend?: IndicatorPoint[];
    c4_ema?: IndicatorPoint[];
    c4_supertrend?: IndicatorPoint[];
    psar?: IndicatorPoint[];
    bb_upper?: IndicatorPoint[];
    bb_lower?: IndicatorPoint[];
    keltner_upper?: IndicatorPoint[];
    keltner_lower?: IndicatorPoint[];
    ichimoku_tenkan?: IndicatorPoint[];
    ichimoku_kijun?: IndicatorPoint[];
    ichimoku_senkou_a?: IndicatorPoint[];
    ichimoku_senkou_b?: IndicatorPoint[];
    donchian_high?: IndicatorPoint[];
    donchian_low?: IndicatorPoint[];
    ut_bot?: IndicatorPoint[];
  };
  oscillators?: {
    rsi14?: IndicatorPoint[];
    stoch_rsi_k?: IndicatorPoint[];
    stoch_rsi_d?: IndicatorPoint[];
    macd_line?: IndicatorPoint[];
    macd_signal?: IndicatorPoint[];
    macd_hist?: IndicatorPoint[];
    stoch_k?: IndicatorPoint[];
    stoch_d?: IndicatorPoint[];
    adx14?: IndicatorPoint[];
    plus_di?: IndicatorPoint[];
    minus_di?: IndicatorPoint[];
    aroon_up?: IndicatorPoint[];
    aroon_down?: IndicatorPoint[];
    vi_plus?: IndicatorPoint[];
    vi_minus?: IndicatorPoint[];
    chop14?: IndicatorPoint[];
    zscore20?: IndicatorPoint[];
    cci20?: IndicatorPoint[];
    mfi14?: IndicatorPoint[];
    willr14?: IndicatorPoint[];
    obv?: IndicatorPoint[];
    ad_line?: IndicatorPoint[];
    roc12?: IndicatorPoint[];
    ao?: IndicatorPoint[];
    cmf20?: IndicatorPoint[];
    atr14?: IndicatorPoint[];
    trix15?: IndicatorPoint[];
    uo?: IndicatorPoint[];
    force13?: IndicatorPoint[];
    mom10?: IndicatorPoint[];
    rvi_line?: IndicatorPoint[];
    rvi_signal?: IndicatorPoint[];
    chaikin_osc?: IndicatorPoint[];
    dpo20?: IndicatorPoint[];
    eom14?: IndicatorPoint[];
    mass25?: IndicatorPoint[];
    vol_osc?: IndicatorPoint[];
    kst_line?: IndicatorPoint[];
    kst_signal?: IndicatorPoint[];
    coppock?: IndicatorPoint[];
    bull_power?: IndicatorPoint[];
    bear_power?: IndicatorPoint[];
    hv20?: IndicatorPoint[];
    stddev20?: IndicatorPoint[];
    squeeze_mom?: IndicatorPoint[];
  };
  signals?: SignalMarker[];
  strong_signals?: SignalMarker[];
  regime?: {
    state: "TRENDING_BULL" | "TRENDING_BEAR" | "SIDEWAYS_CHOP" | "HIGH_VOL_CRASH";
    label: string;
    is_choppy_or_crash: boolean;
    regime_gate_active: boolean;
    blocked_signals_count: number;
    vol_expansion_ratio: number;
    adx14: number;
    chop14: number;
    state_probs: {
      trending_bull: number;
      trending_bear: number;
      sideways_chop: number;
      high_vol_crash: number;
    };
    recommendation: string;
  };
  confluence_4in1?: {
    signal: string;
    raw_signal?: "STRONG BUY" | "STRONG SELL" | "NEUTRAL (WAIT)";
    regime_blocked?: boolean;
    buy_score: number;
    sell_score: number;
    total_checks: number;
    params?: {
      ema_len: number;
      st_period: number;
      st_mult: number;
      rsi_buy: number;
      rsi_sell: number;
      regime_gate?: boolean;
    };
    conditions: Array<{
      id: string;
      name: string;
      value: string;
      buy_passed: boolean;
      sell_passed: boolean;
      rule_buy: string;
      rule_sell: string;
    }>;
  };
}

export interface TradingControls {
  user_id: string;
  paper_mode_only: boolean;
  live_trading_unlocked: boolean;
  kill_switch_active: boolean;
  kill_switch_reason: string | null;
  max_position_pct: number;
  max_daily_loss_pct: number;
  max_open_orders: number;
  max_order_notional: number;
}

export interface TradeProposalResponse {
  proposal: {
    id: string;
    canonical_symbol: string;
    horizon: "intraday" | "swing" | "long_term";
    stance: "BUY" | "SELL" | "HOLD";
    confidence: number;
    suggested_side: "BUY" | "SELL" | null;
    suggested_order_type: "MARKET" | "LIMIT";
    suggested_quantity: number | null;
    suggested_limit_price: number | null;
    stop_loss: number | null;
    take_profit: number | null;
    rationale_md: string;
    advisory_only: true;
  };
  verdict?: {
    label: string;
    confluence_score: number;
    bullish_count: number;
    bearish_count: number;
    neutral_count: number;
  };
  a_plus_setup?: {
    grade: "A+" | "A" | "B" | "AVOID" | "WAIT";
    is_a_plus: boolean;
    score_pct: number;
    passed_count: number;
    total_checks: number;
    rr_ratio: number;
    summary: string;
    checks: Array<{ label: string; passed: boolean; detail: string }>;
  };
  trailing_exit_plan?: {
    available: boolean;
    stance?: string;
    entry?: number;
    initial_sl?: number;
    tp1_price?: number;
    tp1_qty_pct?: number;
    breakeven_sl_after_tp1?: number;
    tp2_price?: number;
    tp2_qty_pct?: number;
    trailing_stop_price?: number;
    trailing_indicator?: string;
    risk_per_unit?: number;
    rr_tp2?: number;
  };
  session_edge?: {
    window: string;
    label: string;
    quality: string;
    guidance: string;
    is_open: boolean;
    clock_source?: string;
  };
  ml_prediction?: {
    available: boolean;
    reason?: string;
    years_covered?: number;
    bars_trained?: number;
    live_spot?: number;
    live_bar_iso?: string;
    active_horizon_key?: string;
    prob_up_pct?: number;
    expected_return_pct?: number;
    predicted_target_price?: number;
    oos_accuracy_pct?: number;
    predicted_regime?: string;
    optimal_hold_duration?: string;
    feature_drivers?: string[];
    intraday?: IntradayLivePrediction;
    horizons?: Record<
      string,
      {
        days: number;
        prob_up_pct: number;
        expected_return_pct: number;
        predicted_price?: number;
        oos_accuracy_pct: number;
        oos_expectancy_pct: number;
        signal: "BULLISH" | "BEARISH" | "NEUTRAL";
        top_drivers: string[];
      }
    >;
  };
  action_plan?: {
    action: string;
    recommended_quantity: number;
    held_quantity?: number;
    capital_required: number;
    capital_required_account?: number | null;
    capital_required_usd?: number | null;
    portfolio_allocation_pct: number;
    max_loss_at_sl: number;
    max_loss_account?: number | null;
    expected_profit_at_tp: number;
    expected_profit_account?: number | null;
    ml_expected_return_pct?: number | null;
    hold_duration: string;
    currency_context?: CurrencyContext;
    kelly_analysis?: {
      sizing_mode: "risk_budget" | "half_kelly";
      win_prob_pct: number;
      payoff_ratio: number;
      kelly_full_pct: number;
      half_kelly_pct: number;
      chop_dampener: number;
    };
    short_selling: {
      status: string;
      verdict: string;
    };
  };
  scoreboard?: IndicatorScoreItem[];
  regime?: IndicatorsResponse["regime"];
  mtf_confluence?: MTFConfluenceSummary;
  short_term_pulse?: ShortTermPulseResponse;
  market_mood?: MarketMoodInfo;
  pre_trade_checklist?: PreTradeChecklist;
  historical_proof?: HistoricalProofInfo;
  model_provider: string;
  data_source: string;
  is_delayed: boolean;
  analyzed_at?: string;
  market_session?: MarketSessionStatus;
}

export interface PairAnalysisResponse {
  available: boolean;
  reason?: string;
  symbol_a: string;
  symbol_b: string;
  name_a?: string;
  name_b?: string;
  currency_a?: string;
  currency_b?: string;
  sector?: string;
  country?: string;
  aligned_bars?: number;
  price_a?: number;
  price_b?: number;
  hedge_ratio_beta?: number;
  correlation_full?: number;
  correlation_30?: number;
  current_zscore?: number;
  z_entry_threshold?: number;
  z_exit_threshold?: number;
  half_life_bars?: number | null;
  cointegration_quality?: string;
  signal?: string;
  direction?: "LONG_SPREAD" | "SHORT_SPREAD" | "NEUTRAL" | "WATCH";
  rationale?: string;
  leg_sizing?: {
    capital_total: number;
    leg_a_qty: number;
    leg_a_notional: number;
    leg_b_qty: number;
    leg_b_notional: number;
  };
  spread_backtest?: {
    trades: number;
    win_rate_pct: number;
    total_return_pct: number;
    max_drawdown_pct: number;
  };
  series?: Array<{
    time: number;
    zscore: number;
    spread_pct: number;
    price_a: number;
    price_b: number;
  }>;
}

export interface PairsScanResponse {
  country: string;
  timeframe: string;
  pairs_scanned: number;
  active_signals: number;
  pairs: PairAnalysisResponse[];
}

export interface BlackScholesResponse {
  canonical_symbol?: string | null;
  currency?: string;
  option_type: "CE" | "PE";
  option_label: string;
  moneyness: "ATM" | "ITM" | "OTM";
  spot: number;
  strike: number;
  days_to_expiry: number;
  volatility_pct: number;
  risk_free_rate_pct: number;
  lot_size: number;
  fair_value: number;
  other_leg_fair_value: number;
  straddle_fair_value: number;
  intrinsic_value: number;
  time_value: number;
  market_price: number | null;
  implied_volatility_pct: number | null;
  mispricing_diff: number | null;
  mispricing_pct: number | null;
  edge_verdict: string;
  edge_detail: string;
  greeks: {
    delta: number;
    gamma: number;
    theta_daily: number;
    vega_per_1pct: number;
    rho_per_1pct: number;
  };
  delta_neutral_hedge: {
    hedge_units_per_1_lot: number;
    hedge_units_per_10_lots: number;
    hedge_action: string;
  };
  expected_move_1sd: {
    points: number;
    lower_bound: number;
    upper_bound: number;
  };
  payoff_curve: Array<{
    spot: number;
    expiry_pnl_lot: number;
    current_bs_pnl_lot: number;
    delta: number;
  }>;
}

export type OptionSpreadStrategyType =
  | "BULL_CALL_SPREAD"
  | "BEAR_PUT_SPREAD"
  | "STRADDLE_LONG"
  | "IRON_CONDOR";

export interface SpreadStrategyResponse {
  strategy_type: OptionSpreadStrategyType;
  title: string;
  spot: number;
  lot_size: number;
  net_debit_per_unit: number;
  is_credit: boolean;
  capital_required_1_lot: number;
  max_loss_1_lot: number;
  max_profit_1_lot: number | "Unlimited";
  breakeven: number | null;
  theta_decay_saved_pct: number;
  net_greeks: {
    delta: number;
    gamma: number;
    theta_daily: number;
    vega_per_1pct: number;
  };
  legs: Array<{
    action: "BUY" | "SELL";
    type: "CE" | "PE";
    strike: number;
    fair_price: number;
    delta: number;
    theta_daily: number;
  }>;
  payoff_curve: Array<{
    spot: number;
    expiry_pnl_lot: number;
    current_bs_pnl_lot: number;
    delta: number;
  }>;
}

export interface StrikeLadderRow {
  strike: number;
  is_atm: boolean;
  ce_fair_value: number;
  ce_delta: number;
  ce_theta: number;
  ce_tag: string;
  ce_oi: number | null;
  ce_chg_oi: number | null;
  ce_ltp: number | null;
  ce_bid?: number | null;
  ce_ask?: number | null;
  ce_iv?: number | null;
  ce_canonical_symbol?: string | null;
  ce_trading_symbol?: string | null;
  ce_lot_size?: number | null;
  pe_fair_value: number;
  pe_delta: number;
  pe_theta: number;
  pe_tag: string;
  pe_oi: number | null;
  pe_chg_oi: number | null;
  pe_ltp: number | null;
  pe_bid?: number | null;
  pe_ask?: number | null;
  pe_iv?: number | null;
  pe_canonical_symbol?: string | null;
  pe_trading_symbol?: string | null;
  pe_lot_size?: number | null;
}

export interface FnoUnderlyingEntry {
  exchange: "NSE" | "BSE";
  fno_segment: "NFO" | "BFO";
  symbol: string;
  name: string;
  asset_type: string;
  spot_symbol: string;
  lot_size: number;
  contracts_count: number;
  expiries_count: number;
}

export interface FnoUniverseResponse {
  exchange_filter: string;
  asset_type_filter?: string;
  source: string;
  total: number;
  indices_count: number;
  stocks_count: number;
  underlyings: FnoUnderlyingEntry[];
}

export interface FnoExpiryOption {
  expiry_iso: string;
  expiry_nse: string;
  days_to_expiry: number;
  lot_size: number;
  weekly: boolean;
}

export interface IndiaFnoDeskResponse {
  underlying: string;
  exchange?: "NSE" | "BSE";
  fno_segment?: "NFO" | "BFO";
  asset_type?: "INDEX" | "EQUITY";
  label: string;
  canonical_symbol: string;
  spot: number;
  benchmark_vol_pct: number;
  vol_source: string;
  hv20: number | null;
  expiries?: FnoExpiryOption[];
  selected_expiry?: string;
  sebi_expiry: {
    underlying: string;
    exchange?: string;
    fno_segment?: string;
    label: string;
    canonical_symbol: string;
    expiry_cycle: string;
    lot_size: number;
    strike_step: number;
    ist_now_str: string;
    next_expiry_date: string;
    next_expiry_label: string;
    days_to_expiry: number;
    is_expiry_day: boolean;
    in_vwap_settlement_window: boolean;
    sebi_rule_note: string;
  };
  spot_structure_15m: {
    vwap_15m: number | null;
    ema20_15m: number | null;
    rsi14_15m: number | null;
    supertrend_dir_15m: number | null;
    pdh: number | null;
    pdl: number | null;
    pdc: number | null;
    vwap_bias: string;
    range_context: string;
  };
  india_vix: {
    available: boolean;
    value: number | null;
    change_pct?: number;
    regime: string;
    guidance: string;
  };
  option_chain: {
    available: boolean;
    reason?: string;
    source?: string;
    expiry_used?: string;
    expiry_dates?: string[];
    underlying_value?: number | null;
    total_ce_oi?: number;
    total_pe_oi?: number;
    pcr?: number | null;
    pcr_signal?: string;
    max_call_oi_strike?: number | null;
    max_call_oi?: number | null;
    max_put_oi_strike?: number | null;
    max_put_oi?: number | null;
    max_pain_strike?: number | null;
  };
  strike_ladder: {
    atm_strike: number;
    recommended_ce_buy: {
      strike: number;
      fair_value: number;
      ltp?: number | null;
      delta: number;
      theta_daily: number;
      canonical_symbol?: string | null;
      lot_size?: number | null;
    } | null;
    recommended_pe_buy: {
      strike: number;
      fair_value: number;
      ltp?: number | null;
      delta: number;
      theta_daily: number;
      canonical_symbol?: string | null;
      lot_size?: number | null;
    } | null;
    ladder: StrikeLadderRow[];
  };
  spread_preview: SpreadStrategyResponse;
  four_pillar_verdict: {
    headline: string;
    summary: string;
  };
}

export interface TwapOrderResponse {
  plan: {
    canonical_symbol: string;
    side: "BUY" | "SELL";
    order_type: "MARKET" | "LIMIT";
    total_quantity: number;
    total_notional: number;
    slices_count: number;
    duration_minutes: number;
    interval_minutes: number;
    est_slippage_reduction_bps: number;
    schedule: Array<{
      slice_index: number;
      quantity: number;
      estimated_notional: number;
      scheduled_utc: string;
      offset_minutes: number;
    }>;
  };
  executed: boolean;
  executed_orders: OrderRecord[];
}

export interface BacktestLeaderboardRow {
  strategy_name: string;
  strategy_label: string;
  strategy_style: string;
  total_return_pct: number;
  alpha_pct: number;
  buy_hold_return_pct: number;
  win_rate_pct: number;
  profit_factor: number;
  max_drawdown_pct: number;
  sharpe_ratio: number;
  closed_trades: number;
  verdict_badge: string;
  composite_score: number;
}

export interface BacktestTradePair {
  entry_time: number;
  exit_time: number;
  entry_price: number;
  exit_price: number;
  quantity: number;
  pnl: number;
  return_pct: number;
  hold_bars: number;
  exit_reason: string;
  status: "CLOSED" | "OPEN";
}

export interface BacktestResponse {
  canonical_symbol: string;
  currency?: string;
  timeframe?: string;
  lookback?: string;
  strategy_name: string;
  strategy_label?: string;
  strategy_summary?: string;
  bars_tested?: number;
  date_range?: { start: string; end: string; days: number };
  initial_capital: number;
  final_equity: number;
  data_source: string;
  best_strategy?: string;
  risk_settings?: {
    stop_loss_pct: number;
    take_profit_pct: number;
    fee_bps: number;
    slippage_bps: number;
  };
  metrics: {
    total_return_pct: number;
    cagr_pct?: number;
    buy_hold_return_pct?: number;
    buy_hold_final_equity?: number;
    alpha_pct?: number;
    max_drawdown_pct: number;
    sharpe_ratio: number;
    sortino_ratio?: number;
    calmar_ratio?: number;
    profit_factor?: number;
    win_rate_pct: number;
    expectancy_pct?: number;
    avg_win_pct?: number;
    avg_loss_pct?: number;
    best_trade_pct?: number;
    worst_trade_pct?: number;
    avg_hold_bars?: number;
    max_consecutive_wins?: number;
    max_consecutive_losses?: number;
    exposure_pct?: number;
    total_fees_paid?: number;
    trade_count: number;
    closed_trades: number;
    sl_exits?: number;
    tp_exits?: number;
    signal_exits?: number;
  };
  insights?: {
    verdict_badge: string;
    tone: "positive" | "warning" | "negative";
    headline: string;
    strategy_label: string;
    strategy_style: string;
    highlights: string[];
  };
  period_returns?: Array<{
    period: string;
    strategy_return_pct: number;
    buy_hold_return_pct: number;
    alpha_pct: number;
  }>;
  leaderboard?: BacktestLeaderboardRow[];
  equity_curve: Array<{
    time: number;
    equity: number;
    benchmark_equity?: number;
    drawdown_pct?: number;
  }>;
  trades: Array<{
    time: number;
    side: "BUY" | "SELL";
    price: number;
    quantity: number;
    pnl?: number;
    reason?: string;
  }>;
  trade_pairs?: BacktestTradePair[];
}

export interface PortfolioResponse {
  user_id: string;
  mode: string;
  currency: string;
  initial_cash: number;
  cash_balance: number;
  invested_cost: number;
  market_value?: number;
  unrealized_pnl?: number;
  estimated_equity: number;
  realized_pnl: number;
  positions: Array<{
    canonical_symbol: string;
    quantity: number;
    avg_entry_price: number;
    realized_pnl: number;
    stop_loss?: number | null;
    take_profit?: number | null;
    current_price?: number | null;
    market_value?: number;
    unrealized_pnl?: number;
    unrealized_pnl_pct?: number;
  }>;
}

export interface OrderRecord {
  id: string;
  canonical_symbol: string;
  mode: "paper" | "live";
  side: "BUY" | "SELL";
  order_type: string;
  quantity: number;
  filled_quantity?: number;
  avg_fill_price?: number | null;
  limit_price?: number | null;
  stop_loss?: number | null;
  take_profit?: number | null;
  external_order_id?: string;
  error_detail?: string;
  status: string;
  idempotency_key: string;
  idempotent_replay?: boolean;
  risk_check: {
    passed: boolean;
    reasons: string[];
  };
  created_at: string;
}

export interface AuditLogRecord {
  id: string;
  event_type: string;
  severity: "info" | "warning" | "critical";
  entity_type: string;
  entity_id: string | null;
  payload: Record<string, unknown>;
  created_at: string;
}

export interface BrokerStatus {
  live_trading_enabled: boolean;
  default_execution_mode: "paper" | "live";
  provider: "none" | "dhan" | "upstox" | "alpaca";
  configured: boolean;
  connected: boolean;
  masked_account: string;
  available_balance: number | null;
  currency: string;
  error_detail: string | null;
}

export type ScanStrategyId =
  | "all"
  | "intraday_breakout"
  | "swing_momentum"
  | "mean_reversion"
  | "long_term_trend"
  | "short_breakdown";

export interface ScannerOpportunity {
  canonical_symbol: string;
  name: string;
  exchange: string;
  currency: string;
  strategy: Exclude<ScanStrategyId, "all">;
  strategy_label: string;
  action: "BUY" | "SELL";
  score: number;
  entry_price: number;
  stop_loss: number;
  target_price: number;
  risk_reward: number;
  suggested_qty: number;
  hold_window: string;
  ml_prob_up_pct: number | null;
  ml_expected_return_pct: number | null;
  ml_oos_accuracy_pct: number | null;
  confluence_score: number;
  reasons: string[];
  currency_symbol?: string;
  account_currency?: string;
  fx_rate_to_account?: number | null;
  entry_price_account?: number | null;
  setup_grade?: string;
  is_a_plus?: boolean;
  hist_win_rate_pct?: number | null;
  hist_profit_factor?: number | null;
  squeeze_state?: string | null;
  ut_bot_flip?: string | null;
  tp1_price?: number | null;
  trailing_stop_price?: number | null;
}

export interface JournalAnalyticsResponse {
  has_trades: boolean;
  currency: string;
  total_orders: number;
  closed_trades: number;
  win_count: number;
  loss_count: number;
  win_rate_pct: number | null;
  profit_factor: number | null;
  expectancy: number | null;
  realized_pnl: number;
  today_realized_pnl: number;
  consecutive_losses: number;
  best_symbol: { symbol: string; pnl: number } | null;
  worst_symbol: { symbol: string; pnl: number } | null;
  tilt_guard: { status: "CLEAR" | "CAUTION" | "STOP_TRADING"; message: string };
  recent_trades: Array<{
    symbol: string;
    qty: number;
    entry_price: number;
    exit_price: number;
    pnl: number;
    closed_at: string;
  }>;
}

export interface MarketScanResponse {
  country: string;
  strategy: ScanStrategyId;
  scanned_count: number;
  opportunities_found: number;
  opportunities: ScannerOpportunity[];
  strategies: Record<string, { label: string; hold_window: string; description: string }>;
  fx_rates?: FxRatesSnapshot;
  probabilistic_disclaimer: string;
  scanned_at?: string;
}

export interface GuidedAdvisorRequest {
  capital: number;
  capital_currency: string;
  use_paper_balance: boolean;
  market: string;
  horizon: "intraday" | "swing" | "long_term";
  risk_profile: "low" | "balanced" | "high";
  goal: "capital_safety" | "steady_growth" | "quick_momentum";
  experience: "beginner" | "active";
}

export interface GuidedAdvisorRecommendation extends ScannerOpportunity {
  matches_horizon: boolean;
  confidence_label: string;
  easy_reason: string;
  simple_steps: string[];
  user_currency: string;
  user_currency_symbol: string;
  capital_required_user: number;
  max_loss_user: number;
  expected_gain_user: number;
  risk_pct_used: number;
  alloc_pct_used: number;
}

export interface GuidedAdvisorAvoidItem {
  canonical_symbol: string;
  name: string;
  action: "BUY" | "SELL";
  entry_price: number;
  currency_symbol?: string;
  reason: string;
}

export interface GuidedAdvisorResponse {
  generated_at: string;
  user_profile: {
    capital: number;
    capital_currency: string;
    capital_currency_symbol: string;
    market: string;
    horizon: "intraday" | "swing" | "long_term";
    risk_profile: "low" | "balanced" | "high";
    risk_label: string;
    goal: "capital_safety" | "steady_growth" | "quick_momentum";
    experience: "beginner" | "active";
  };
  agent_1_market_study: {
    agent_name: string;
    scanned_count: number;
    opportunities_found: number;
    market: string;
    benchmark_symbol?: string;
    benchmark_name: string;
    benchmark_price?: number | null;
    benchmark_currency?: string;
    benchmark_change_pct?: number | null;
    mood: "RISK_ON" | "NEUTRAL" | "RISK_OFF";
    mood_label: string;
    is_open: boolean;
    session_label: string;
    trading_hours?: string;
    headline: string;
    simple_explanation: string;
    global_context?: string;
  };
  agent_2_user_advisor: {
    agent_name: string;
    matched_count: number;
    recommendations: GuidedAdvisorRecommendation[];
    avoid_list: GuidedAdvisorAvoidItem[];
    beginner_rules: string[];
  };
  honest_disclaimer: string;
}

export function generateIdempotencyKey(prefix = "idem"): string {
  if (typeof globalThis !== "undefined" && typeof globalThis.crypto?.randomUUID === "function") {
    return globalThis.crypto.randomUUID();
  }
  if (typeof globalThis !== "undefined" && typeof globalThis.crypto?.getRandomValues === "function") {
    const bytes = new Uint8Array(16);
    globalThis.crypto.getRandomValues(bytes);
    bytes[6] = (bytes[6] & 0x0f) | 0x40;
    bytes[8] = (bytes[8] & 0x3f) | 0x80;
    const hex = Array.from(bytes, (b) => b.toString(16).padStart(2, "0")).join("");
    return `${hex.slice(0, 8)}-${hex.slice(8, 12)}-${hex.slice(12, 16)}-${hex.slice(16, 20)}-${hex.slice(20)}`;
  }
  return `${prefix}-${Date.now()}-${Math.random().toString(36).slice(2, 10)}`;
}

function getApiBase(): string {
  if (typeof window !== "undefined") {
    const win = window as unknown as { __PRETELL_ENGINE_URL__?: string };
    if (win.__PRETELL_ENGINE_URL__) {
      return win.__PRETELL_ENGINE_URL__.replace(/\/+$/, "");
    }
    try {
      const q = new URLSearchParams(window.location.search).get("engineUrl");
      if (q && /^https?:\/\/(127\.0\.0\.1|localhost)(:\d+)?$/i.test(q)) {
        return q.replace(/\/+$/, "");
      }
    } catch {
      // ignore URL parse error
    }
    const host = window.location.hostname;
    if (
      host &&
      host !== "localhost" &&
      host !== "127.0.0.1" &&
      !process.env.NEXT_PUBLIC_ENGINE_API_URL
    ) {
      return "/engine-api";
    }
  }
  return (process.env.NEXT_PUBLIC_ENGINE_API_URL || "http://127.0.0.1:8000").replace(/\/+$/, "");
}

export function getEngineWsUrl(symbol: string, timeframe = "1d"): string {
  const base = getApiBase();
  let wsBase: string;
  if (base.startsWith("/") && typeof window !== "undefined") {
    const host = window.location.hostname;
    if (host.endsWith(".vercel.app")) {
      wsBase = "wss://pretell-engine.onrender.com";
    } else {
      wsBase = `${window.location.protocol === "https:" ? "wss:" : "ws:"}//${host}:8000`;
    }
  } else {
    wsBase = base.replace(/^http/i, "ws");
  }
  return `${wsBase}/v1/market/ws/${encodeURIComponent(symbol)}?timeframe=${encodeURIComponent(timeframe)}`;
}

const _inflightGet = new Map<string, Promise<unknown>>();

async function apiFetch<T>(path: string, init?: RequestInit): Promise<T> {
  const method = (init?.method || "GET").toUpperCase();
  const url = `${getApiBase()}${path}`;
  if (method === "GET" && !path.includes("refresh=true")) {
    const existing = _inflightGet.get(url);
    if (existing) {
      return (await existing) as T;
    }
  }

  const exec = (async () => {
    const res = await fetch(url, {
      ...init,
      headers: {
        "Content-Type": "application/json",
        ...(init?.headers || {}),
      },
      cache: "no-store",
    });
    if (!res.ok) {
      let detail = `HTTP ${res.status}`;
      try {
        const body = await res.json();
        detail = body.detail || detail;
      } catch {
        // ignore json parse error
      }
      throw new Error(detail);
    }
    return (await res.json()) as T;
  })();

  if (method === "GET" && !path.includes("refresh=true")) {
    _inflightGet.set(url, exec);
    exec.finally(() => _inflightGet.delete(url)).catch(() => {});
  }

  return await exec;
}

export const engineApi = {
  getSafetyStatus: () =>
    apiFetch<{
      paper_trading_default: boolean;
      live_trading_enabled: boolean;
      ai_advisory_only: boolean;
      risk_engine_mandatory: boolean;
    }>("/v1/meta/safety-status"),

  listCountries: () =>
    apiFetch<CountryOption[]>("/v1/instruments/countries"),

  listByCountry: (countryCode: string) =>
    apiFetch<Instrument[]>(
      `/v1/instruments/by-country/${encodeURIComponent(countryCode)}`
    ),

  getCountryDirectory: (countryCode: string, offset = 0, limit = 250, exchange?: string) =>
    apiFetch<DirectoryResponse>(
      `/v1/instruments/directory/${encodeURIComponent(countryCode)}?offset=${offset}&limit=${limit}${exchange ? `&exchange=${encodeURIComponent(exchange)}` : ""
      }`
    ),

  listCatalog: (assetClass?: AssetClass) =>
    apiFetch<Instrument[]>(
      assetClass
        ? `/v1/instruments/catalog?asset_class=${encodeURIComponent(assetClass)}`
        : "/v1/instruments/catalog"
    ),

  searchInstruments: (query: string, country?: string) =>
    apiFetch<Instrument[]>(
      `/v1/instruments/search?q=${encodeURIComponent(query)}&limit=16${country && country !== "ALL" ? `&country=${encodeURIComponent(country)}` : ""
      }`
    ),

  getBatchQuotes: (symbols: string[]) =>
    apiFetch<QuoteResponse[]>("/v1/market/quotes/batch", {
      method: "POST",
      body: JSON.stringify({ symbols }),
    }),

  getServerTime: () =>
    apiFetch<{
      utc_iso: string;
      utc_epoch_ms: number;
      ist_time: string;
      clock_source: string;
    }>("/v1/market/time"),

  getQuote: (symbol: string, refresh = false) =>
    apiFetch<QuoteResponse>(
      `/v1/market/quote/${encodeURIComponent(symbol)}${refresh ? "?refresh=true" : ""}`
    ),

  getFxRates: () => apiFetch<FxRatesSnapshot>("/v1/market/fx-rates"),

  getMarketSession: (symbol: string) =>
    apiFetch<MarketSessionStatus>(`/v1/market/session/${encodeURIComponent(symbol)}`),

  getMarketMood: (country: string, refresh = false) =>
    apiFetch<MarketMoodInfo>(
      `/v1/analysis/market-mood?country=${encodeURIComponent(country)}${refresh ? "&refresh=true" : ""}`
    ),

  getShortTermAnalysis: (symbol: string, refresh = false) =>
    apiFetch<ShortTermPulseResponse>(
      `/v1/analysis/short-term/${encodeURIComponent(symbol)}${refresh ? "?refresh=true" : ""}`
    ),

  getPortfolioAdvisor: () =>
    apiFetch<{
      user_id: string;
      evaluated_count: number;
      positions: HeldPositionAdvice[];
      evaluated_at: string;
    }>("/v1/analysis/portfolio-advisor"),

  getOhlcv: (symbol: string, timeframe = "1d", limit = 180, refresh = false) =>
    apiFetch<MarketSeriesResponse>(
      `/v1/market/ohlcv/${encodeURIComponent(symbol)}?timeframe=${encodeURIComponent(
        timeframe
      )}&limit=${limit}${refresh ? "&refresh=true" : ""}`
    ),

  getIndicators: (
    symbol: string,
    timeframe = "1d",
    c4Params?: {
      ema_len?: number;
      st_period?: number;
      st_mult?: number;
      rsi_buy?: number;
      rsi_sell?: number;
      regime_gate?: boolean;
    },
    refresh = false
  ) => {
    const qs = new URLSearchParams({ timeframe });
    if (c4Params?.ema_len) qs.set("c4_ema_len", String(c4Params.ema_len));
    if (c4Params?.st_period) qs.set("c4_st_period", String(c4Params.st_period));
    if (c4Params?.st_mult) qs.set("c4_st_mult", String(c4Params.st_mult));
    if (c4Params?.rsi_buy) qs.set("c4_rsi_buy", String(c4Params.rsi_buy));
    if (c4Params?.rsi_sell) qs.set("c4_rsi_sell", String(c4Params.rsi_sell));
    if (c4Params?.regime_gate !== undefined) qs.set("regime_gate", String(c4Params.regime_gate));
    if (refresh) qs.set("refresh", "true");
    return apiFetch<IndicatorsResponse>(
      `/v1/analysis/indicators/${encodeURIComponent(symbol)}?${qs.toString()}`
    );
  },

  getFundamentals: (symbol: string) =>
    apiFetch<{
      status: string;
      source?: string;
      note?: string;
      metrics: Record<string, unknown>;
      error_detail?: string;
    }>(`/v1/analysis/fundamentals/${encodeURIComponent(symbol)}`),

  getNews: (symbol: string) =>
    apiFetch<{
      status: string;
      overall_sentiment: string;
      sentiment_score: number;
      articles: Array<{
        title: string;
        link: string;
        published: string;
        sentiment: string;
        score: number;
      }>;
    }>(`/v1/analysis/news/${encodeURIComponent(symbol)}`),

  proposeTrade: (
    symbol: string,
    horizon: "intraday" | "swing" | "long_term",
    timeframe = "1d",
    opts?: { sizing_mode?: "risk_budget" | "half_kelly"; regime_gate?: boolean; refresh?: boolean }
  ) =>
    apiFetch<TradeProposalResponse>("/v1/analysis/propose", {
      method: "POST",
      body: JSON.stringify({
        canonical_symbol: symbol,
        horizon,
        timeframe,
        sizing_mode: opts?.sizing_mode ?? "risk_budget",
        regime_gate: opts?.regime_gate ?? false,
        refresh: opts?.refresh ?? false,
      }),
    }),

  scanPairs: (country: string, timeframe = "1d", lookback = 120, zEntry = 2.0) =>
    apiFetch<PairsScanResponse>(
      `/v1/analysis/pairs/scan?country=${encodeURIComponent(country)}&timeframe=${encodeURIComponent(timeframe)}&lookback=${lookback}&z_entry=${zEntry}`
    ),

  analyzePair: (
    symbolA: string,
    symbolB: string,
    timeframe = "1d",
    lookback = 120,
    zEntry = 2.0,
    capital = 100000
  ) =>
    apiFetch<PairAnalysisResponse>(
      `/v1/analysis/pairs/analyze?symbol_a=${encodeURIComponent(symbolA)}&symbol_b=${encodeURIComponent(symbolB)}&timeframe=${encodeURIComponent(timeframe)}&lookback=${lookback}&z_entry=${zEntry}&capital=${capital}`
    ),

  priceBlackScholes: (payload: {
    canonical_symbol?: string;
    spot?: number;
    strike: number;
    days_to_expiry: number;
    volatility_pct?: number;
    risk_free_rate_pct?: number;
    dividend_yield_pct?: number;
    option_type: "CE" | "PE";
    market_price?: number;
    lot_size: number;
  }) =>
    apiFetch<BlackScholesResponse>("/v1/analysis/options/pricer", {
      method: "POST",
      body: JSON.stringify(payload),
    }),

  getFnoUniverse: (
    exchange: "ALL" | "NSE" | "BSE" = "ALL",
    query = "",
    assetType: "ALL" | "INDEX" | "EQUITY" = "ALL"
  ) =>
    apiFetch<FnoUniverseResponse>(
      `/v1/analysis/options/fno-universe?exchange=${encodeURIComponent(exchange)}&query=${encodeURIComponent(query)}&asset_type=${encodeURIComponent(assetType)}`
    ),

  getOptionContractQuote: (canonicalSymbol: string) =>
    apiFetch<{ instrument: Instrument; quote: QuoteResponse }>(
      `/v1/analysis/options/contract-quote/${encodeURIComponent(canonicalSymbol)}`
    ),

  getIndiaFnoDesk: (params: {
    underlying: string;
    exchange?: "NSE" | "BSE";
    expiry?: string;
    volatility_pct?: number;
    days_to_expiry?: number;
    strategy_type?: OptionSpreadStrategyType;
    width_steps?: number;
  }) => {
    const qs = new URLSearchParams({ underlying: params.underlying });
    if (params.exchange) qs.set("exchange", params.exchange);
    if (params.expiry) qs.set("expiry", params.expiry);
    if (params.volatility_pct) qs.set("volatility_pct", String(params.volatility_pct));
    if (params.days_to_expiry) qs.set("days_to_expiry", String(params.days_to_expiry));
    if (params.strategy_type) qs.set("strategy_type", params.strategy_type);
    if (params.width_steps) qs.set("width_steps", String(params.width_steps));
    return apiFetch<IndiaFnoDeskResponse>(`/v1/analysis/options/india-desk?${qs.toString()}`);
  },

  buildOptionSpread: (payload: {
    underlying: string;
    canonical_symbol?: string;
    spot?: number;
    strike_step?: number;
    days_to_expiry?: number;
    volatility_pct?: number;
    risk_free_rate_pct?: number;
    lot_size?: number;
    strategy_type: OptionSpreadStrategyType;
    width_steps: number;
  }) =>
    apiFetch<SpreadStrategyResponse>("/v1/analysis/options/spread", {
      method: "POST",
      body: JSON.stringify(payload),
    }),

  scanMarket: (country: string, strategy: ScanStrategyId = "all", limit = 14) =>
    apiFetch<MarketScanResponse>(
      `/v1/analysis/scan?country=${encodeURIComponent(country)}&strategy=${encodeURIComponent(strategy)}&limit=${limit}`
    ),

  runGuidedAdvisor: (payload: GuidedAdvisorRequest) =>
    apiFetch<GuidedAdvisorResponse>("/v1/analysis/guided-advisor", {
      method: "POST",
      body: JSON.stringify(payload),
    }),

  runBacktest: (payload: {
    canonical_symbol: string;
    strategy_name: string;
    timeframe: string;
    lookback?: string;
    initial_capital: number;
    stop_loss_pct?: number;
    take_profit_pct?: number;
    fee_bps?: number;
    slippage_bps?: number;
    compare_all?: boolean;
    params?: Record<string, number>;
  }) =>
    apiFetch<BacktestResponse>("/v1/backtest/run", {
      method: "POST",
      body: JSON.stringify(payload),
    }),

  getControls: () => apiFetch<TradingControls>("/v1/trading/controls"),

  toggleKillSwitch: (active: boolean, reason: string) =>
    apiFetch<TradingControls>("/v1/trading/kill-switch", {
      method: "POST",
      body: JSON.stringify({ active, reason }),
    }),

  submitOrder: (order: {
    canonical_symbol: string;
    mode: "paper" | "live";
    side: "BUY" | "SELL";
    order_type: "MARKET" | "LIMIT";
    quantity: number;
    limit_price?: number;
    reference_price?: number;
    stop_loss?: number;
    take_profit?: number;
    idempotency_key: string;
    approval_token?: string;
  }) =>
    apiFetch<OrderRecord>("/v1/trading/orders", {
      method: "POST",
      body: JSON.stringify({ order }),
    }),

  submitTwapOrder: (payload: {
    canonical_symbol: string;
    mode: "paper" | "live";
    side: "BUY" | "SELL";
    order_type: "MARKET" | "LIMIT";
    total_quantity: number;
    slices: number;
    duration_minutes: number;
    limit_price?: number;
    reference_price?: number;
    stop_loss?: number;
    take_profit?: number;
    idempotency_key: string;
    execute_now: boolean;
  }) =>
    apiFetch<TwapOrderResponse>("/v1/trading/orders/twap", {
      method: "POST",
      body: JSON.stringify(payload),
    }),

  requestOrderApproval: (order: {
    canonical_symbol: string;
    mode: "paper" | "live";
    side: "BUY" | "SELL";
    order_type: "MARKET" | "LIMIT";
    quantity: number;
    limit_price?: number;
    idempotency_key: string;
  }) =>
    apiFetch<{ approval_token: string; expires_at: string }>("/v1/trading/approvals/request", {
      method: "POST",
      body: JSON.stringify({ order }),
    }),

  getBrokerStatus: () => apiFetch<BrokerStatus>("/v1/trading/broker/status"),

  getLiveSymbolHolding: (symbol: string) =>
    apiFetch<{ canonical_symbol: string; quantity: number | null }>(
      `/v1/trading/broker/holding/${encodeURIComponent(symbol)}`
    ),

  connectBroker: (payload: {
    provider: "dhan" | "upstox" | "alpaca";
    dhan_client_id?: string;
    dhan_access_token?: string;
    upstox_access_token?: string;
    alpaca_api_key?: string;
    alpaca_api_secret?: string;
    alpaca_base_url?: string;
  }) =>
    apiFetch<BrokerStatus>("/v1/trading/broker/connect", {
      method: "POST",
      body: JSON.stringify(payload),
    }),

  disconnectBroker: () =>
    apiFetch<{ connected: boolean; provider: string; paper_mode_only: boolean }>(
      "/v1/trading/broker/disconnect",
      { method: "POST" }
    ),

  unlockLiveMode: (unlock: boolean) =>
    apiFetch<TradingControls>("/v1/trading/broker/unlock", {
      method: "POST",
      body: JSON.stringify({ unlock }),
    }),

  cancelOrder: (orderId: string) =>
    apiFetch<OrderRecord>(`/v1/trading/orders/${encodeURIComponent(orderId)}/cancel`, {
      method: "POST",
    }),

  listOrders: () => apiFetch<OrderRecord[]>("/v1/trading/orders"),

  getJournalAnalytics: () => apiFetch<JournalAnalyticsResponse>("/v1/trading/journal-analytics"),

  getPortfolio: () => apiFetch<PortfolioResponse>("/v1/trading/portfolio"),

  resetPortfolio: () =>
    apiFetch<PortfolioResponse>("/v1/trading/portfolio/reset", {
      method: "POST",
    }),

  updateControls: (updates: {
    max_position_pct?: number;
    max_order_notional?: number;
  }) =>
    apiFetch<TradingControls>("/v1/trading/controls", {
      method: "PATCH",
      body: JSON.stringify(updates),
    }),

  getAuditLogs: () => apiFetch<AuditLogRecord[]>("/v1/trading/audit-logs"),
};
