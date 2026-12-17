import type { IndicatorsResponse, OHLCVBar, SignalMarker } from "@/lib/api/engine";

export type ChartType =
  | "candles"
  | "heikin_ashi"
  | "hollow"
  | "bars"
  | "area"
  | "line"
  | "baseline";

export interface ChartInfoCard {
  badge: string;
  title: string;
  summary: string;
  howToRead: string;
  liveNote?: string;
  overlayId?: string;
}

export const CHART_TYPE_OPTIONS: Array<{
  id: ChartType;
  label: string;
  shortLabel: string;
  summary: string;
  howToRead: string;
}> = [
  {
    id: "candles",
    label: "Candles",
    shortLabel: "Candles",
    summary: "Har candle ek time period ka Open, High, Low aur Close dikhati hai.",
    howToRead:
      "Green candle = buyers jeete (Close > Open). Red candle = sellers jeete (Close < Open). Lambi wick price rejection dikhati hai.",
  },
  {
    id: "heikin_ashi",
    label: "Heikin Ashi",
    shortLabel: "Heikin Ashi",
    summary: "Smoothed trend candles jo market noise aur false dips ko filter karti hain.",
    howToRead:
      "Lagatar Green candles bina lower wick ke = strong uptrend. Lagatar Red candles bina upper wick ke = strong downtrend.",
  },
  {
    id: "hollow",
    label: "Hollow Candles",
    shortLabel: "Hollow",
    summary: "Price direction ke saath pichhle close ke comparison ko dikhata hai.",
    howToRead:
      "Hollow Green = strong bullish continuation. Filled Red = strong selling pressure.",
  },
  {
    id: "bars",
    label: "OHLC Bars",
    shortLabel: "Bars",
    summary: "Institutional Open-High-Low-Close bars bina bhari candle body ke.",
    howToRead:
      "Left tick = Open price, Right tick = Close price, Vertical line = High se Low range.",
  },
  {
    id: "area",
    label: "Area",
    shortLabel: "Area",
    summary: "Closing price ka clean gradient mountain chart — big picture dekhne ke liye best.",
    howToRead:
      "Line upar ja rahi ho toh trend positive hai; niche gir rahi ho toh weakness.",
  },
  {
    id: "line",
    label: "Line",
    shortLabel: "Line",
    summary: "Sirf closing prices ko connect karne wali simple line.",
    howToRead:
      "Support/Resistance levels aur clean trend direction bina candle noise ke samajhne ke liye best hai.",
  },
  {
    id: "baseline",
    label: "Baseline",
    shortLabel: "Baseline",
    summary: "Ek reference baseline ke upar Green (profit zone) aur neeche Red (loss zone) dikhata hai.",
    howToRead:
      "Jab price baseline ke upar Green zone mein ho toh buyers positive mein hain; Red zone mein sellers haavi hain.",
  },
];

export const OVERLAY_GUIDES: Record<
  string,
  { title: string; summary: string; howToRead: string }
> = {
  ema9: {
    title: "EMA 9 (Fast Moving Average)",
    summary: "Pichhle 9 candles ka fast average price — short-term momentum pakadne ke liye.",
    howToRead: "Price EMA 9 ke upar rahe toh tez uptrend hai; neeche aaye toh short-term slowdown.",
  },
  ema20: {
    title: "EMA 20 (Short-Term Trend)",
    summary: "20-bar exponential moving average jo active swing trend ka base dikhata hai.",
    howToRead: "Uptrend mein EMA 20 support ka kaam karta hai. EMA 20 > EMA 50 hona bullish signal hai.",
  },
  ema50: {
    title: "EMA 50 (Medium-Term Trend)",
    summary: "50 candles ka trend baseline — positional traders ka favorite.",
    howToRead: "Price EMA 50 ke upar hold kare toh medium-term trend safe aur bullish maana jaata hai.",
  },
  ema100: {
    title: "EMA 100 (Positional Support)",
    summary: "100-bar trend average jo bade pullbacks ko catch karta hai.",
    howToRead: "Strong uptrend stocks aksar EMA 100 se bounce lete hain.",
  },
  ema200: {
    title: "EMA 200 (Institutional Bull/Bear Line)",
    summary: "Big funds aur banks is line ko dekhte hain long-term trend samajhne ke liye.",
    howToRead: "Price EMA 200 se upar = Bull market. Price EMA 200 se neeche = Bearish / Weak zone.",
  },
  hma20: {
    title: "Hull Moving Average (20)",
    summary: "Ultra-fast smooth moving average jo normal EMA se jaldi trend turn dikhata hai.",
    howToRead: "Price Hull MA ke upar nikle toh early buy momentum; neeche gire toh early exit warning.",
  },
  sma200: {
    title: "SMA 200 (200-Bar Simple Average)",
    summary: "200 bars ka long-term simple average.",
    howToRead: "Long-term investment ke liye Price > SMA 200 safe aur healthy maana jaata hai.",
  },
  sma20: {
    title: "SMA 20 (20-Bar Simple Moving Average)",
    summary: "Groww ka classic 20-day simple moving average (Bollinger centerline bhi yahi hota hai).",
    howToRead: "Price SMA 20 ke upar hold kare toh short-term trend positive hai.",
  },
  sma50: {
    title: "SMA 50 (50-Bar Simple Moving Average)",
    summary: "50-bar institutional baseline — SMA 50/200 Golden Cross ke liye famous.",
    howToRead: "SMA 50 > SMA 200 hona Golden Cross bullish trend maana jaata hai.",
  },
  wma20: {
    title: "WMA 20 (Weighted Moving Average)",
    summary: "Recent candles ko zyada weight dene wala moving average.",
    howToRead: "SMA se zyada fast react karta hai; uptrend dips par crisp support deta hai.",
  },
  dema20: {
    title: "DEMA 20 (Double Exponential Moving Average)",
    summary: "Lag ko lagbhag aadha karne wala double-smoothed EMA.",
    howToRead: "Price DEMA 20 ke upar cross karte hi jaldi trend entry signal milta hai.",
  },
  tema20: {
    title: "TEMA 20 (Triple Exponential Moving Average)",
    summary: "Ultra-low lag trend average jo tezi se price turns dikhata hai.",
    howToRead: "Price TEMA 20 ke upar = Tez bullish momentum; neeche = Early exit alert.",
  },
  alligator: {
    title: "Williams Alligator (Jaw 13 / Teeth 8 / Lips 5)",
    summary: "Groww / Bill Williams ka popular 3-line trend predator indicator.",
    howToRead: "Jab Green (Lips) > Red (Teeth) > Blue (Jaw) upar khulein toh trend jaag gaya aur tez chalega!",
  },
  envelope: {
    title: "Moving Average Envelope (20 ±2.5%)",
    summary: "20 SMA ke upar aur neeche ±2.5% percentage channel.",
    howToRead: "Lower band par bounce = support buy zone; Upper band = overextended zone.",
  },
  camarilla: {
    title: "Camarilla Pivot Points (H3 / H4 / L3 / L4)",
    summary: "Intraday & swing traders ka favorite support/resistance reversal & breakout system.",
    howToRead: "H3/L3 ke beech range rebound hota hai; H4 ke upar breakout = strong rally, L4 ke neeche = breakdown!",
  },
  linreg: {
    title: "Linear Regression Channel (50, ±2σ)",
    summary: "Statistical best-fit trend line aur uske upar/neeche ±2σ price boundaries.",
    howToRead: "Lower band (-2σ) ke paas sasta/oversold zone hota hai; Upper band (+2σ) ke paas profit booking zone.",
  },
  chandelier: {
    title: "Chandelier Trailing Stop (22, 3x ATR)",
    summary: "Smart trailing Stop-Loss line jo aapka kamaya hua profit lock karne mein madad karti hai.",
    howToRead: "Long trade mein jab tak price red dotted line ke upar hai tab tak hold karein; neeche close ho toh profit book karein.",
  },
  supertrend: {
    title: "Supertrend (10, 3)",
    summary: "Volatility-based trailing trend line jo clear BUY ya SELL trend direction batati hai.",
    howToRead: "Price Supertrend ke upar = Bullish trend. Price Supertrend ke neeche = Bearish trend.",
  },
  psar: {
    title: "Parabolic SAR",
    summary: "Trend reversal dots jo batate hain momentum kab palat sakta hai.",
    howToRead: "Dots candle ke neeche = Uptrend. Dots candle ke upar = Downtrend / Exit alert.",
  },
  vwap: {
    title: "VWAP (Volume-Weighted Fair Price)",
    summary: "Institutions aur big players ka volume ke hisaab se average kharid price.",
    howToRead: "Price VWAP ke upar = Buyers faayde mein (Strong). Neeche = Sellers haavi (Weak).",
  },
  bb: {
    title: "Bollinger Bands (20, 2σ)",
    summary: "Upper aur Lower volatility bands jo batate hain price kitna stretch hua hai.",
    howToRead: "Bands sikud jayein (squeeze) toh bada move aane wala hota hai. Upper band = overbought, Lower band = oversold.",
  },
  keltner: {
    title: "Keltner Channels (20, 1.5)",
    summary: "ATR volatility envelope — Bollinger ke saath breakout squeeze pakadne ke liye.",
    howToRead: "Upper channel breakout with volume = strong breakout rally.",
  },
  ichimoku: {
    title: "Ichimoku (Tenkan 9 / Kijun 26)",
    summary: "Japanese equilibrium indicator jo trend aur dynamic support ek saath dikhata hai.",
    howToRead: "Blue line (Tenkan) Orange line (Kijun) ke upar = Bullish momentum.",
  },
  donchian: {
    title: "Donchian Channel (20)",
    summary: "Pichhle 20 bars ka Highest High aur Lowest Low breakout band.",
    howToRead: "Upper band todna = 20-day breakout Buy. Lower band todna = breakdown warning.",
  },
  ut_bot: {
    title: "UT Bot ATR Trailing Stop (10, 1.5x)",
    summary: "TradingView ka popular real-time ATR trailing flip indicator jo fake noise filter karke exact trend flip batata hai.",
    howToRead: "Price line ke upar flip = Buy signal & trailing stop; price line ke neeche flip = Sell/Exit.",
  },
  fib: {
    title: "Fibonacci Retracement (38.2% / 50% / 61.8%)",
    summary: "Natural pullback zones jahan se aksar market wapas bounce karta hai.",
    howToRead: "Uptrend pullback mein 38.2% aur 50% strong support hote hain; 61.8% golden bounce zone.",
  },
  levels: {
    title: "Support (S1) & Resistance (R1)",
    summary: "Pivot points jahan price ruk sakta hai (Resistance) ya support le sakta hai (Support).",
    howToRead: "S1 ke paas buyers active hote hain; R1 ke paas log profit book karte hain.",
  },
  signals: {
    title: "Buy / Sell Signals (▲ ▼)",
    summary: "Real market crossovers (Supertrend, EMA 20/50, MACD, RSI) ke automatic arrows.",
    howToRead: "Green ▲ = Buy crossover bana. Red ▼ = Sell crossover bana. Kisi bhi arrow candle par click karke details dekhein.",
  },
};

export const OSCILLATOR_GUIDES: Record<
  string,
  { title: string; summary: string; howToRead: string }
> = {
  rsi14: {
    title: "RSI (14) — Relative Strength Index",
    summary: "0 se 100 ke beech speed meter — batata hai stock overbought hai ya oversold.",
    howToRead: "30 se neeche = Sasta / Oversold (Bounce chance). 70 se upar = Mehnga / Overbought (Profit booking risk). 50–68 = Healthy Uptrend.",
  },
  stoch_rsi: {
    title: "Stochastic RSI (14,14,3)",
    summary: "RSI ka fast version — dip buying aur exact entry timing ke liye.",
    howToRead: "20 ke neeche %K line %D ko upar kaate = Fresh swing entry signal. 80 ke upar = Overheated.",
  },
  macd: {
    title: "MACD (12, 26, 9)",
    summary: "Trend direction aur momentum strength ek saath dikhata hai.",
    howToRead: "Green histogram bars + Blue line Orange ke upar = Strong upward momentum. Red bars = Downward pressure.",
  },
  chop14: {
    title: "Choppiness Index (14) — Loss Protector",
    summary: "Batata hai market trending hai ya sideways trap mein fasa hai.",
    howToRead: "38.2 se neeche = Clean trend (Trade safe). 61.8 se upar = Choppy sideways market — wait karein aur false signals se bachein!",
  },
  zscore20: {
    title: "Price Z-Score (20)",
    summary: "Batata hai price apne 20-bar average se kitne standard deviations (σ) door gaya hai.",
    howToRead: "+2σ se upar = Bahut stretch ho gaya, top par chase na karein. -2σ se neeche = Statistical discount zone.",
  },
  aroon: {
    title: "Aroon (25)",
    summary: "Naya trend kab shuru ho raha hai aur purana kab thak raha hai yeh batata hai.",
    howToRead: "Green (Aroon Up) 70+ aur Red (Down) 30 ke neeche = Fresh strong uptrend.",
  },
  vortex: {
    title: "Vortex Indicator (14)",
    summary: "Buyers (VI+) aur Sellers (VI-) ke beech trend power dikhata hai.",
    howToRead: "Green VI+ line Red VI- ke upar cross kare toh uptrend start hota hai.",
  },
  stoch: {
    title: "Stochastic Oscillator (14, 3)",
    summary: "Closing price apne 14-day range mein kahan hai yeh dikhata hai.",
    howToRead: "20 se neeche = Oversold. 80 se upar = Overbought.",
  },
  adx: {
    title: "ADX (14) +DI / -DI",
    summary: "Trend ki taqat (strength) measure karta hai.",
    howToRead: "ADX 25 se upar = Strong trend. Green (+DI) > Red (-DI) = Buyers dominant.",
  },
  cci20: {
    title: "CCI (20) — Commodity Channel Index",
    summary: "Cyclical breakouts aur extremes dikhata hai.",
    howToRead: "+100 ke upar nikalna = Strong breakout. -100 ke neeche = Deep oversold.",
  },
  mfi14: {
    title: "MFI (14) — Money Flow Index",
    summary: "Volume ke saath RSI — batata hai sach mein paisa stock mein aa raha hai ya nikal raha hai.",
    howToRead: "20 ke neeche = Strong accumulation discount. 80 ke upar = Overbought.",
  },
  cmf20: {
    title: "Chaikin Money Flow (20)",
    summary: "Institutions kharid rahe hain (Accumulation) ya bech rahe hain (Distribution).",
    howToRead: "+0.05 ke upar = Strong smart-money buying. -0.05 ke neeche = Selling pressure.",
  },
  ad_line: {
    title: "Accumulation / Distribution Line",
    summary: "Cumulative volume inflow/outflow curve.",
    howToRead: "Line lagatar upar ja rahi ho toh big players steadily accumulate kar rahe hain.",
  },
  willr14: {
    title: "Williams %R (14)",
    summary: "Fast overbought/oversold momentum gauge (0 se -100).",
    howToRead: "-80 se neeche = Oversold buy zone. -20 se upar = Overbought sell zone.",
  },
  roc12: {
    title: "ROC (12) — Rate of Change %",
    summary: "Pichhle 12 bars ke mukable price kitne % badha ya gira.",
    howToRead: "0% ke upar badhta hua ROC = Accelerating upside speed.",
  },
  ao: {
    title: "Awesome Oscillator (5/34)",
    summary: "5-bar aur 34-bar midpoint momentum wave.",
    howToRead: "0 line ke upar Green bars = Bullish momentum wave.",
  },
  trix15: {
    title: "TRIX (15)",
    summary: "Triple-smoothed momentum jo sirf bade genuine trend shifts dikhata hai.",
    howToRead: "0 ke upar cross karna = Clean bullish trend shift.",
  },
  uo: {
    title: "Ultimate Oscillator (7/14/28)",
    summary: "3 timeframes ko combine karke buying pressure dikhata hai.",
    howToRead: "30 se neeche oversold / 70 se upar overbought.",
  },
  atr14: {
    title: "ATR (14) — Average True Range",
    summary: "Har candle mein stock average kitna move (volatility) karta hai.",
    howToRead: "ATR zyada ho toh Stop Loss thoda wider rakhna chahiye; kam ho toh tight SL kaam karta hai.",
  },
  force13: {
    title: "Elder Force Index (13)",
    summary: "Price move × Volume — batata hai move ke peeche kitna volume conviction hai.",
    howToRead: "0 se upar positive = Volume-backed buying.",
  },
  obv: {
    title: "OBV — On-Balance Volume",
    summary: "Up-days par volume add aur down-days par subtract karke volume trend dikhata hai.",
    howToRead: "Agar price flat ho aur OBV upar ja raha ho toh smart accumulation ho rahi hai.",
  },
  mom10: {
    title: "Momentum (10)",
    summary: "Current price minus 10 bars pehle ka price — pure speed indicator.",
    howToRead: "0 line ke upar badhna = Buyers tezi se control mein hain.",
  },
  rvi10: {
    title: "Relative Vigor Index (RVI 10)",
    summary: "Candle ki closing strength ko High-Low range se compare karta hai.",
    howToRead: "Green RVI line Red Signal ke upar cross kare toh bullish continuation confirm hota hai.",
  },
  chaikin_osc: {
    title: "Chaikin Oscillator (3/10 A/D)",
    summary: "Accumulation/Distribution par MACD jaisa momentum oscillator.",
    howToRead: "0 ke upar breakout = Smart money volume tezi se stock mein aa raha hai.",
  },
  dpo20: {
    title: "Detrended Price Oscillator (20)",
    summary: "Lamba trend hata kar short-term price cycles (tops/bottoms) dikhata hai.",
    howToRead: "0 ke neeche deep bottom se upar mudna short swing entry dikhata hai.",
  },
  eom14: {
    title: "Ease of Movement (14)",
    summary: "Batata hai price kitni aasani se (kam ya zyada volume par) upar move kar raha hai.",
    howToRead: "0 ke upar positive values = Price bina resistance ke aasani se upar ja raha hai.",
  },
  mass25: {
    title: "Mass Index (25)",
    summary: "High-Low range ke phailne se trend reversal bulge detect karta hai.",
    howToRead: "Jab line 27 ke upar jakar wapas 26.5 ke neeche gire toh trend palatne ka signal hota hai!",
  },
  vol_osc: {
    title: "Volume Oscillator (5/10 %)",
    summary: "Fast (5) aur Slow (10) average volume ka percentage difference.",
    howToRead: "0% ke upar +10% ya zyada spike = Asli volume breakout, fakeout nahi!",
  },
  kst: {
    title: "Know Sure Thing (KST)",
    summary: "4 alag timeframes ke Rate-of-Change ko jodkar banaya gaya Martin Pring momentum indicator.",
    howToRead: "Green KST line Red Signal ke upar cross kare (ya >0 ho) toh strong positional uptrend.",
  },
  coppock: {
    title: "Coppock Curve",
    summary: "Classic long-term bull market / market bottom detector.",
    howToRead: "0 ke neeche se upar cross karna aksar major bottom aur naye rally ki shuruat dikhata hai.",
  },
  elder_ray: {
    title: "Elder-Ray Index (Bull Power & Bear Power)",
    summary: "EMA(13) ke around buyers (High - EMA13) aur sellers (Low - EMA13) ki taqat.",
    howToRead: "Green Bull Power > 0 aur Red Bear Power 0 ki taraf upar aata hua = Strong Buy setup.",
  },
  hv20: {
    title: "Historical Volatility (20)",
    summary: "Pichhle 20 bars ki annualized % volatility (Options/F&O traders ke liye crucial).",
    howToRead: "High HV% = Bada price swing & mehnge options. Low HV% = Quiet consolidation before breakout.",
  },
  stddev20: {
    title: "Standard Deviation (20)",
    summary: "Price ka apne 20-bar average se actual dispersion measure.",
    howToRead: "Rising StdDev = Volatility aur trend speed badh rahi hai.",
  },
  squeeze_mom: {
    title: "Squeeze Momentum (LazyBear)",
    summary: "TradingView ka #1 predictive breakout indicator: Bollinger vs Keltner compression aur momentum direction combine karta hai.",
    howToRead: "Zero ke upar rising histogram = bullish breakout expansion; zero ke neeche falling = bearish breakdown.",
  },
};

export function explainBarClick(bar: OHLCVBar, signal?: SignalMarker | null): ChartInfoCard {
  const isBull = bar.close >= bar.open;
  const range = Math.max(bar.high - bar.low, 1e-6);
  const body = Math.abs(bar.close - bar.open);
  const upperWick = bar.high - Math.max(bar.open, bar.close);
  const lowerWick = Math.min(bar.open, bar.close) - bar.low;
  const pct = bar.open > 0 ? ((bar.close - bar.open) / bar.open) * 100 : 0;

  let patternNote = "";
  if (body / range < 0.18) {
    patternNote = "Doji / Indecision candle — buyers aur sellers barabar rahe, agle candle par direction confirm hoga.";
  } else if (upperWick > body * 1.4 && upperWick > lowerWick) {
    patternNote = "Upar lamba wick — price upar gaya tha par sellers ne upar se neeche dhakel diya (selling pressure).";
  } else if (lowerWick > body * 1.4 && lowerWick > upperWick) {
    patternNote = "Neeche lamba wick — price neeche gaya par buyers ne neeche se strong support dekar upar khincha!";
  } else if (isBull) {
    patternNote = "Strong Green candle — buyers shuru se end tak control mein rahe.";
  } else {
    patternNote = "Strong Red candle — sellers poore session haavi rahe.";
  }

  const timeStr = new Date(bar.time * 1000).toLocaleString();
  return {
    badge: isBull ? "Bullish Candle" : "Bearish Candle",
    title: `${timeStr} · Close ${bar.close.toLocaleString()} (${pct >= 0 ? "+" : ""}${pct.toFixed(2)}%)`,
    summary: `Open ${bar.open.toLocaleString()} -> High ${bar.high.toLocaleString()} / Low ${bar.low.toLocaleString()} -> Close ${bar.close.toLocaleString()}.`,
    howToRead: patternNote,
    liveNote: signal
      ? `Is bar par automatic "${signal.side}: ${signal.label}" crossover signal bana hai.`
      : undefined,
  };
}

export function getLiveIndicatorNote(
  id: string,
  snap?: IndicatorsResponse["snapshot"]
): string | undefined {
  if (!snap) return undefined;
  const px = snap.last_close;
  switch (id) {
    case "ema9":
    case "ema20":
    case "ema50":
    case "ema100":
    case "ema200":
    case "hma20":
    case "wma20":
    case "dema20":
    case "tema20":
    case "sma20":
    case "sma50":
    case "sma200": {
      const v = snap[id as keyof typeof snap] as number | null | undefined;
      if (v && px) {
        return `Live: ${id.toUpperCase()} = ${v.toFixed(2)} (${px > v ? "Price iske UPAR hai -> Bullish" : "Price iske NEECHE hai -> Weak"}).`;
      }
      return undefined;
    }
    case "alligator":
      return snap.alligator_lips && snap.alligator_jaw
        ? `Live Alligator: Lips ${snap.alligator_lips.toFixed(2)} · Teeth ${snap.alligator_teeth?.toFixed(2)} · Jaw ${snap.alligator_jaw.toFixed(2)}.`
        : undefined;
    case "camarilla":
      return snap.camarilla_l3 && snap.camarilla_h3
        ? `Camarilla: L4=${snap.camarilla_l4?.toFixed(2)} · L3=${snap.camarilla_l3.toFixed(2)} · H3=${snap.camarilla_h3.toFixed(2)} · H4=${snap.camarilla_h4?.toFixed(2)}.`
        : undefined;
    case "mom10":
      return snap.mom10 != null ? `Live Momentum(10): ${snap.mom10 >= 0 ? "+" : ""}${snap.mom10.toFixed(2)}.` : undefined;
    case "kst":
      return snap.kst != null ? `Live KST: ${snap.kst >= 0 ? "+" : ""}${snap.kst.toFixed(2)}.` : undefined;
    case "hv20":
      return snap.hv20 != null ? `Live Annualized Volatility (20): ${snap.hv20.toFixed(1)}%.` : undefined;
    case "supertrend":
      return snap.supertrend
        ? `Live: Supertrend = ${snap.supertrend.toFixed(2)} (${snap.supertrend_dir === 1 ? "ACTIVE BUY TREND" : "ACTIVE SELL TREND"}).`
        : undefined;
    case "vwap":
      return snap.vwap && px
        ? `Live: VWAP = ${snap.vwap.toFixed(2)} (${px > snap.vwap ? "Buyers in profit" : "Below VWAP"}).`
        : undefined;
    case "chandelier":
      return snap.chandelier_long
        ? `Live: Chandelier Trailing SL = ${snap.chandelier_long.toFixed(2)}.`
        : undefined;
    case "rsi14":
      return snap.rsi14 !== undefined && snap.rsi14 !== null
        ? `Live RSI(14): ${snap.rsi14.toFixed(1)} (${snap.rsi14 < 30 ? "Oversold" : snap.rsi14 > 70 ? "Overbought" : "Healthy Zone"}).`
        : undefined;
    case "chop14":
      return snap.chop14 !== undefined && snap.chop14 !== null
        ? `Live Choppiness: ${snap.chop14.toFixed(1)} (${snap.chop14 >= 61.8 ? "Choppy — Wait" : snap.chop14 <= 38.2 ? "Clean Trend" : "Moderate"}).`
        : undefined;
    case "zscore20":
      return snap.zscore20 !== undefined && snap.zscore20 !== null
        ? `Live Z-Score: ${snap.zscore20 >= 0 ? "+" : ""}${snap.zscore20.toFixed(2)}σ.`
        : undefined;
    case "cmf20":
      return snap.cmf20 !== undefined && snap.cmf20 !== null
        ? `Live CMF(20): ${snap.cmf20 >= 0 ? "+" : ""}${snap.cmf20.toFixed(2)} (${snap.cmf20 > 0.05 ? "Accumulation" : snap.cmf20 < -0.05 ? "Distribution" : "Neutral"}).`
        : undefined;
    case "fib":
      return snap.fib_500
        ? `Live Fib Zones: 38.2% = ${snap.fib_382?.toFixed(2)} · 50% = ${snap.fib_500.toFixed(2)} · 61.8% = ${snap.fib_618?.toFixed(2)}.`
        : undefined;
    case "levels":
      return snap.support_1 && snap.resistance_1
        ? `Live Levels: Support S1 = ${snap.support_1.toFixed(2)} · Resistance R1 = ${snap.resistance_1.toFixed(2)}.`
        : undefined;
    default:
      return undefined;
  }
}
