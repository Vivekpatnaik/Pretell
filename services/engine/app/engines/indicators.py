"""Comprehensive deterministic technical indicator suite using pandas & numpy."""

import math
import numpy as np
import pandas as pd

from app.domain.models import OHLCVBar


def bars_to_dataframe(bars: list[OHLCVBar]) -> pd.DataFrame:
    if not bars:
        return pd.DataFrame(columns=["time", "open", "high", "low", "close", "volume"])
    df = pd.DataFrame([b.model_dump() for b in bars])
    df = df.dropna(subset=["time", "open", "high", "low", "close"]).sort_values("time").reset_index(drop=True)
    return df


def _wma(series: pd.Series, period: int) -> pd.Series:
    weights = np.arange(1, period + 1, dtype=float)
    denom = weights.sum()
    return series.rolling(window=period).apply(lambda x: float(np.dot(x, weights) / denom), raw=True)


def _compute_hull_ma(close: pd.Series, period: int = 20) -> pd.Series:
    half = max(1, period // 2)
    sqrt_p = max(1, int(round(math.sqrt(period))))
    wma_half = _wma(close, half)
    wma_full = _wma(close, period)
    raw = 2.0 * wma_half - wma_full
    return _wma(raw, sqrt_p)


def _compute_linreg_channel(close: pd.Series, period: int = 50, dev: float = 2.0) -> tuple[pd.Series, pd.Series, pd.Series]:
    """Rolling linear regression endpoint +/- dev*sigma channel."""
    n = len(close)
    p = min(period, max(10, n))
    mid = np.full(n, np.nan, dtype=float)
    upper = np.full(n, np.nan, dtype=float)
    lower = np.full(n, np.nan, dtype=float)
    arr = np.array(close, dtype=float, copy=False)
    x = np.arange(p, dtype=float)
    x_mean = x.mean()
    x_var = np.sum((x - x_mean) ** 2)
    if x_var > 0:
        for i in range(p - 1, n):
            y = arr[i - p + 1 : i + 1]
            if np.isnan(y).any():
                continue
            y_mean = y.mean()
            slope = float(np.sum((x - x_mean) * (y - y_mean)) / x_var)
            intercept = float(y_mean - slope * x_mean)
            fitted = slope * x + intercept
            std_err = float(np.std(y - fitted))
            val = float(fitted[-1])
            mid[i] = val
            upper[i] = val + dev * std_err
            lower[i] = val - dev * std_err
    return (
        pd.Series(mid, index=close.index),
        pd.Series(upper, index=close.index),
        pd.Series(lower, index=close.index),
    )


def _compute_aroon(high: pd.Series, low: pd.Series, period: int = 25) -> tuple[pd.Series, pd.Series]:
    """Aroon Up / Aroon Down (0-100) using bars since highest high / lowest low."""
    p = min(period, max(5, len(high) - 1))
    win = p + 1
    aroon_up = high.rolling(window=win).apply(
        lambda x: float(np.argmax(x)) / p * 100.0, raw=True
    ).fillna(50.0)
    aroon_down = low.rolling(window=win).apply(
        lambda x: float(np.argmin(x)) / p * 100.0, raw=True
    ).fillna(50.0)
    return aroon_up, aroon_down


def _compute_parabolic_sar(
    high: pd.Series, low: pd.Series, af_start: float = 0.02, af_step: float = 0.02, af_max: float = 0.20
) -> tuple[pd.Series, pd.Series]:
    n = len(high)
    if n < 2:
        return pd.Series(np.nan, index=high.index), pd.Series(1, index=high.index)
    h = np.array(high, dtype=float, copy=False)
    l = np.array(low, dtype=float, copy=False)
    sar = np.full(n, np.nan, dtype=float)
    trend = np.ones(n, dtype=int)

    bull = True
    ep = h[0]
    sar_val = l[0]
    af = af_start
    sar[0] = sar_val

    for i in range(1, n):
        prev_sar = sar_val
        if bull:
            sar_val = prev_sar + af * (ep - prev_sar)
            sar_val = min(sar_val, l[i - 1], l[i - 2] if i >= 2 else l[i - 1])
            if l[i] < sar_val:
                bull = False
                sar_val = ep
                ep = l[i]
                af = af_start
            else:
                if h[i] > ep:
                    ep = h[i]
                    af = min(af_max, af + af_step)
        else:
            sar_val = prev_sar + af * (ep - prev_sar)
            sar_val = max(sar_val, h[i - 1], h[i - 2] if i >= 2 else h[i - 1])
            if h[i] > sar_val:
                bull = True
                sar_val = ep
                ep = h[i]
                af = af_start
            else:
                if l[i] < ep:
                    ep = l[i]
                    af = min(af_max, af + af_step)
        sar[i] = sar_val
        trend[i] = 1 if bull else -1

    return pd.Series(sar, index=high.index), pd.Series(trend, index=high.index)


def _compute_supertrend(
    high: pd.Series, low: pd.Series, close: pd.Series, atr: pd.Series, multiplier: float = 3.0
) -> tuple[pd.Series, pd.Series]:
    """Compute Supertrend line and direction (+1 bullish, -1 bearish)."""
    hl2 = (high + low) / 2.0
    upper_basic = hl2 + multiplier * atr
    lower_basic = hl2 - multiplier * atr

    n = len(close)
    final_upper = np.array(upper_basic, dtype=float, copy=True)
    final_lower = np.array(lower_basic, dtype=float, copy=True)
    c_arr = np.array(close, dtype=float, copy=False)
    st = np.full(n, np.nan, dtype=float)
    direction = np.ones(n, dtype=int)

    for i in range(1, n):
        if np.isnan(final_upper[i]) or np.isnan(final_lower[i]):
            continue
        if np.isnan(final_upper[i - 1]):
            st[i] = final_lower[i]
            direction[i] = 1
            continue

        if not (final_upper[i] < final_upper[i - 1] or c_arr[i - 1] > final_upper[i - 1]):
            final_upper[i] = final_upper[i - 1]

        if not (final_lower[i] > final_lower[i - 1] or c_arr[i - 1] < final_lower[i - 1]):
            final_lower[i] = final_lower[i - 1]

        prev_st = st[i - 1]
        if np.isnan(prev_st):
            prev_st = final_lower[i]

        if prev_st == final_upper[i - 1]:
            if c_arr[i] <= final_upper[i]:
                st[i] = final_upper[i]
                direction[i] = -1
            else:
                st[i] = final_lower[i]
                direction[i] = 1
        else:
            if c_arr[i] >= final_lower[i]:
                st[i] = final_lower[i]
                direction[i] = 1
            else:
                st[i] = final_upper[i]
                direction[i] = -1

    return pd.Series(st, index=close.index), pd.Series(direction, index=close.index)


def compute_indicators(
    bars: list[OHLCVBar],
    *,
    c4_ema_len: int = 200,
    c4_st_period: int = 10,
    c4_st_mult: float = 3.0,
    c4_rsi_buy: float = 55.0,
    c4_rsi_sell: float = 45.0,
    regime_gate: bool = False,
) -> dict:
    """Compute full suite of 20+ real-market overlays, oscillators, Fibonacci levels, signals & scoreboard."""
    df = bars_to_dataframe(bars)
    if df.empty or len(df) < 15:
        return {
            "available": False,
            "reason": "Insufficient OHLCV bars (need at least 15 bars)",
            "snapshot": {},
            "interpretations": {},
            "scoreboard": [],
            "overlays": {},
            "oscillators": {},
            "signals": [],
        }

    close = df["close"].astype(float)
    high = df["high"].astype(float)
    low = df["low"].astype(float)
    volume = df["volume"].astype(float)
    hl2 = (high + low) / 2.0

    # Moving Averages
    ema9 = close.ewm(span=9, adjust=False).mean()
    ema20 = close.ewm(span=20, adjust=False).mean()
    ema50 = close.ewm(span=50, adjust=False).mean()
    ema100 = close.ewm(span=100, adjust=False).mean()
    ema200 = close.ewm(span=200, adjust=False).mean()
    hma20 = _compute_hull_ma(close, 20)
    wma20 = _wma(close, 20)
    dema20 = 2.0 * ema20 - ema20.ewm(span=20, adjust=False).mean()
    _t1_20 = ema20
    _t2_20 = _t1_20.ewm(span=20, adjust=False).mean()
    _t3_20 = _t2_20.ewm(span=20, adjust=False).mean()
    tema20 = 3.0 * _t1_20 - 3.0 * _t2_20 + _t3_20
    sma20 = close.rolling(window=20).mean()
    sma50 = close.rolling(window=50).mean() if len(df) >= 50 else pd.Series(np.nan, index=close.index)
    sma200 = close.rolling(window=200).mean() if len(df) >= 200 else pd.Series(np.nan, index=close.index)

    # Williams Alligator (Jaw 13, Teeth 8, Lips 5 on HL/2) & Price Envelope (20 SMA ±2.5%)
    alligator_jaw = hl2.ewm(alpha=1 / 13, min_periods=13, adjust=False).mean()
    alligator_teeth = hl2.ewm(alpha=1 / 8, min_periods=8, adjust=False).mean()
    alligator_lips = hl2.ewm(alpha=1 / 5, min_periods=5, adjust=False).mean()
    env_upper = sma20 * 1.025
    env_lower = sma20 * 0.975

    # Bollinger Bands (20, 2) & Price Z-Score (20)
    std20 = close.rolling(window=20).std(ddof=0)
    bb_upper = sma20 + 2.0 * std20
    bb_lower = sma20 - 2.0 * std20
    zscore20 = ((close - sma20) / std20.replace(0.0, np.nan)).fillna(0.0)

    # Linear Regression Channel (50, 2 sigma)
    linreg_mid, linreg_upper, linreg_lower = _compute_linreg_channel(close, period=50, dev=2.0)

    # Donchian Channel (20)
    donchian_high = high.rolling(window=20).max()
    donchian_low = low.rolling(window=20).min()

    # Ichimoku Cloud (Tenkan 9, Kijun 26, Senkou Span A & Senkou Span B)
    ichimoku_tenkan = (high.rolling(window=9).max() + low.rolling(window=9).min()) / 2.0
    ichimoku_kijun = (high.rolling(window=26).max() + low.rolling(window=26).min()) / 2.0
    ichimoku_senkou_a = (ichimoku_tenkan + ichimoku_kijun) / 2.0
    ichimoku_senkou_b = (high.rolling(window=52, min_periods=26).max() + low.rolling(window=52, min_periods=26).min()) / 2.0

    # ATR (14), ATR (10), ATR (22), Keltner Channels (20, 2) & Chandelier Exit (22, 3x ATR)
    prev_close = close.shift(1)
    tr = pd.concat([(high - low).abs(), (high - prev_close).abs(), (low - prev_close).abs()], axis=1).max(axis=1)
    atr14 = tr.ewm(alpha=1 / 14, min_periods=14, adjust=False).mean()
    atr10 = tr.ewm(alpha=1 / 10, min_periods=10, adjust=False).mean()
    atr22 = tr.ewm(alpha=1 / 22, min_periods=14, adjust=False).mean()
    keltner_upper = ema20 + 2.0 * atr10
    keltner_lower = ema20 - 2.0 * atr10
    chandelier_long = high.rolling(window=22, min_periods=14).max() - 3.0 * atr22
    chandelier_short = low.rolling(window=22, min_periods=14).min() + 3.0 * atr22

    # Supertrend (10, 3) & Custom 4-in-1 Confluence Parameters + Parabolic SAR
    supertrend_line, supertrend_dir = _compute_supertrend(high, low, close, atr10, multiplier=3.0)
    c4_ema = ema200 if c4_ema_len == 200 else close.ewm(span=max(10, c4_ema_len), adjust=False).mean()
    if c4_st_period == 10 and abs(c4_st_mult - 3.0) < 1e-6:
        c4_st_line, c4_st_dir = supertrend_line, supertrend_dir
    else:
        c4_atr = atr10 if c4_st_period == 10 else tr.ewm(alpha=1 / max(3, c4_st_period), min_periods=max(3, c4_st_period), adjust=False).mean()
        c4_st_line, c4_st_dir = _compute_supertrend(high, low, close, c4_atr, multiplier=float(c4_st_mult))
    psar_line, psar_dir = _compute_parabolic_sar(high, low)

    # RSI (14)
    delta = close.diff()
    gain = delta.clip(lower=0.0)
    loss = -delta.clip(upper=0.0)
    avg_gain = gain.ewm(alpha=1 / 14, min_periods=14, adjust=False).mean()
    avg_loss = loss.ewm(alpha=1 / 14, min_periods=14, adjust=False).mean()
    rs = avg_gain / avg_loss.replace(0.0, np.nan)
    rsi14 = 100.0 - (100.0 / (1.0 + rs))
    rsi14 = np.where((avg_loss == 0.0) & (avg_gain > 0.0), 100.0, rsi14)
    rsi14 = np.where((avg_gain == 0.0) & (avg_loss == 0.0), 50.0, rsi14)
    rsi14 = pd.Series(rsi14, index=close.index).fillna(50.0)

    # MACD (12, 26, 9)
    ema12 = close.ewm(span=12, adjust=False).mean()
    ema26 = close.ewm(span=26, adjust=False).mean()
    macd_line = ema12 - ema26
    macd_signal = macd_line.ewm(span=9, adjust=False).mean()
    macd_hist = macd_line - macd_signal

    # Stochastic (14, 3) & Williams %R (14)
    low14 = low.rolling(window=14).min()
    high14 = high.rolling(window=14).max()
    stoch_denom = (high14 - low14).replace(0.0, np.nan)
    stoch_k = (((close - low14) / stoch_denom) * 100.0).fillna(50.0)
    stoch_d = stoch_k.rolling(window=3).mean().fillna(50.0)
    willr14 = (((high14 - close) / stoch_denom) * -100.0).fillna(-50.0)

    # CCI (20)
    typical_price = (high + low + close) / 3.0
    tp_sma = typical_price.rolling(window=20).mean()
    tp_mad = typical_price.rolling(window=20).apply(lambda x: np.mean(np.abs(x - np.mean(x))), raw=True)
    cci20 = ((typical_price - tp_sma) / (0.015 * tp_mad.replace(0.0, np.nan))).fillna(0.0)

    # ADX (14)
    up_move = high.diff()
    down_move = -low.diff()
    plus_dm = pd.Series(np.where((up_move > down_move) & (up_move > 0), up_move, 0.0), index=close.index)
    minus_dm = pd.Series(np.where((down_move > up_move) & (down_move > 0), down_move, 0.0), index=close.index)
    plus_di = (100.0 * (plus_dm.ewm(alpha=1 / 14, min_periods=14, adjust=False).mean() / atr14.replace(0.0, np.nan))).fillna(0.0)
    minus_di = (100.0 * (minus_dm.ewm(alpha=1 / 14, min_periods=14, adjust=False).mean() / atr14.replace(0.0, np.nan))).fillna(0.0)
    dx = (100.0 * (plus_di - minus_di).abs() / (plus_di + minus_di).replace(0.0, np.nan)).fillna(0.0)
    adx14 = dx.ewm(alpha=1 / 14, min_periods=14, adjust=False).mean()

    # ROC (12), Awesome Oscillator (5/34), TRIX (15)
    roc12 = (((close / close.shift(12).replace(0.0, np.nan)) - 1.0) * 100.0).fillna(0.0)
    ao = (hl2.rolling(window=5).mean() - hl2.rolling(window=34).mean()).fillna(0.0)
    t1 = close.ewm(span=15, adjust=False).mean()
    t2 = t1.ewm(span=15, adjust=False).mean()
    t3 = t2.ewm(span=15, adjust=False).mean()
    trix15 = (((t3 - t3.shift(1)) / t3.shift(1).replace(0.0, np.nan)) * 100.0).fillna(0.0)

    # Ultimate Oscillator (7, 14, 28)
    true_low = pd.concat([low, prev_close], axis=1).min(axis=1)
    bp = close - true_low
    avg7 = bp.rolling(7).sum() / tr.rolling(7).sum().replace(0.0, np.nan)
    avg14_uo = bp.rolling(14).sum() / tr.rolling(14).sum().replace(0.0, np.nan)
    avg28 = bp.rolling(28).sum() / tr.rolling(28).sum().replace(0.0, np.nan)
    uo = (100.0 * (4.0 * avg7 + 2.0 * avg14_uo + avg28) / 7.0).fillna(50.0)

    # Stoch RSI (14, 14, 3, 3)
    rsi_min14 = rsi14.rolling(window=14).min()
    rsi_max14 = rsi14.rolling(window=14).max()
    rsi_span = (rsi_max14 - rsi_min14).replace(0.0, np.nan)
    stoch_rsi_raw = (((rsi14 - rsi_min14) / rsi_span) * 100.0).fillna(50.0)
    stoch_rsi_k = stoch_rsi_raw.rolling(window=3).mean().fillna(50.0)
    stoch_rsi_d = stoch_rsi_k.rolling(window=3).mean().fillna(50.0)

    # Aroon (25), Vortex Indicator (14), & Choppiness Index (14)
    aroon_up, aroon_down = _compute_aroon(high, low, period=25)
    vm_plus = (high - low.shift(1)).abs()
    vm_minus = (low - high.shift(1)).abs()
    tr_sum14 = tr.rolling(window=14).sum().replace(0.0, np.nan)
    vi_plus = (vm_plus.rolling(window=14).sum() / tr_sum14).fillna(1.0)
    vi_minus = (vm_minus.rolling(window=14).sum() / tr_sum14).fillna(1.0)
    hl_range14 = (high.rolling(window=14).max() - low.rolling(window=14).min()).replace(0.0, np.nan)
    chop14 = (100.0 * np.log10((tr_sum14 / hl_range14).clip(lower=1.0)) / math.log10(14.0)).clip(0.0, 100.0).fillna(50.0)

    # VWAP, MFI (14), OBV, Accumulation/Distribution Line, CMF (20), Force Index (13)
    cum_vol = volume.cumsum()
    vwap = (typical_price * volume).cumsum() / cum_vol.replace(0.0, np.nan)

    raw_mf = typical_price * volume
    tp_diff = typical_price.diff()
    pos_mf = pd.Series(np.where(tp_diff > 0, raw_mf, 0.0), index=close.index)
    neg_mf = pd.Series(np.where(tp_diff < 0, raw_mf, 0.0), index=close.index)
    mfr = pos_mf.rolling(14).sum() / neg_mf.rolling(14).sum().replace(0.0, np.nan)
    mfi14 = (100.0 - (100.0 / (1.0 + mfr))).fillna(50.0)

    obv_step = np.where(close > prev_close, volume, np.where(close < prev_close, -volume, 0.0))
    obv = pd.Series(obv_step, index=close.index).cumsum()

    hl_span = (high - low).replace(0.0, np.nan)
    mfm = ((close - low) - (high - close)) / hl_span
    mfv = mfm.fillna(0.0) * volume
    ad_line = mfv.cumsum()
    cmf20 = (mfv.rolling(20).sum() / volume.rolling(20).sum().replace(0.0, np.nan)).fillna(0.0)
    force13 = ((close - prev_close).fillna(0.0) * volume).ewm(span=13, adjust=False).mean()

    # Additional Groww Oscillators: Chaikin Osc, Momentum(10), RVI(10), DPO(20), EOM(14), Mass Index(25), Vol Osc, KST, Coppock, Elder-Ray, Hist Vol(20), StdDev(20)
    chaikin_osc = (ad_line.ewm(span=3, adjust=False).mean() - ad_line.ewm(span=10, adjust=False).mean()).fillna(0.0)
    mom10 = (close - close.shift(10)).fillna(0.0)

    co = close - df["open"].astype(float)
    hl_rvi = (high - low).replace(0.0, np.nan)
    num_rvi = (co + 2.0 * co.shift(1) + 2.0 * co.shift(2) + co.shift(3)) / 6.0
    den_rvi = (hl_rvi + 2.0 * hl_rvi.shift(1) + 2.0 * hl_rvi.shift(2) + hl_rvi.shift(3)) / 6.0
    rvi_line = (num_rvi.rolling(10).mean() / den_rvi.rolling(10).mean().replace(0.0, np.nan)).fillna(0.0)
    rvi_signal = ((rvi_line + 2.0 * rvi_line.shift(1) + 2.0 * rvi_line.shift(2) + rvi_line.shift(3)) / 6.0).fillna(0.0)

    dpo20 = (close - sma20.shift(11)).fillna(0.0)

    mid_move = ((high + low) / 2.0) - ((high.shift(1) + low.shift(1)) / 2.0)
    box_ratio = (volume / 1_000_000.0).replace(0.0, np.nan) / hl_span
    eom_raw = (mid_move / box_ratio.replace(0.0, np.nan)).fillna(0.0)
    eom14 = eom_raw.rolling(window=14, min_periods=5).mean().fillna(0.0)

    hl_diff = (high - low).abs()
    ema9_hl = hl_diff.ewm(span=9, adjust=False).mean()
    ema9_hl2 = ema9_hl.ewm(span=9, adjust=False).mean().replace(0.0, np.nan)
    mass_ratio = (ema9_hl / ema9_hl2).fillna(1.0)
    mass25 = mass_ratio.rolling(window=25, min_periods=10).sum().fillna(25.0)

    v_fast = volume.ewm(span=5, adjust=False).mean()
    v_slow = volume.ewm(span=10, adjust=False).mean().replace(0.0, np.nan)
    vol_osc = (((v_fast - v_slow) / v_slow) * 100.0).fillna(0.0)

    def _roc(n: int) -> pd.Series:
        return (((close / close.shift(n).replace(0.0, np.nan)) - 1.0) * 100.0).fillna(0.0)

    kst_line = (
        _roc(10).rolling(10, min_periods=1).mean() * 1.0
        + _roc(15).rolling(10, min_periods=1).mean() * 2.0
        + _roc(20).rolling(10, min_periods=1).mean() * 3.0
        + _roc(30).rolling(15, min_periods=1).mean() * 4.0
    ).fillna(0.0)
    kst_signal = kst_line.rolling(9, min_periods=1).mean().fillna(0.0)

    coppock = _wma((_roc(14) + _roc(11)), 10).fillna(0.0) if len(df) >= 24 else pd.Series(0.0, index=close.index)

    ema13 = close.ewm(span=13, adjust=False).mean()
    bull_power = (high - ema13).fillna(0.0)
    bear_power = (low - ema13).fillna(0.0)

    log_ret = np.log((close / prev_close.replace(0.0, np.nan)).clip(lower=1e-6))
    hv20 = (log_ret.rolling(window=20, min_periods=10).std(ddof=0) * math.sqrt(252.0) * 100.0).fillna(0.0)
    stddev20 = std20.fillna(0.0)

    # Volume Ratio vs 20-bar average
    vol_sma20 = volume.rolling(window=20).mean()
    last_vol_avg = float(vol_sma20.iloc[-1]) if pd.notna(vol_sma20.iloc[-1]) else 0.0
    vol_ratio = (float(volume.iloc[-1]) / last_vol_avg) if last_vol_avg > 0 else None

    # Classic Pivot & Camarilla Pivot Points (P, S1/R1, S2/R2 + Camarilla H3/H4/L3/L4)
    ref_idx = -2 if len(df) >= 2 else -1
    p_h, p_l, p_c = float(high.iloc[ref_idx]), float(low.iloc[ref_idx]), float(close.iloc[ref_idx])
    pivot = (p_h + p_l + p_c) / 3.0
    r1, s1 = 2.0 * pivot - p_l, 2.0 * pivot - p_h
    r2, s2 = pivot + (p_h - p_l), pivot - (p_h - p_l)
    cam_range = max(0.0, p_h - p_l)
    cam_h3 = p_c + cam_range * 1.1 / 4.0
    cam_h4 = p_c + cam_range * 1.1 / 2.0
    cam_l3 = p_c - cam_range * 1.1 / 4.0
    cam_l4 = p_c - cam_range * 1.1 / 2.0

    swing_high_20 = float(high.tail(20).max())
    swing_low_20 = float(low.tail(20).min())
    fib_hi = float(high.tail(60).max())
    fib_lo = float(low.tail(60).min())
    fib_diff = fib_hi - fib_lo
    fib_382 = round(fib_hi - 0.382 * fib_diff, 6)
    fib_500 = round(fib_hi - 0.500 * fib_diff, 6)
    fib_618 = round(fib_hi - 0.618 * fib_diff, 6)

    # Real-bar BUY/SELL signal markers + 4-in-1 Confluence Strong Signals + 5-bar edge stats
    signals: list[dict] = []
    strong_signals: list[dict] = []
    hist_returns: list[float] = []
    prev_strong_buy = False
    prev_strong_sell = False
    blocked_signals_count = 0
    for i in range(1, len(df)):
        t = int(df["time"].iloc[i])
        px = float(close.iloc[i])
        e20_prev, e50_prev = float(ema20.iloc[i - 1]), float(ema50.iloc[i - 1])
        e20_curr, e50_curr = float(ema20.iloc[i]), float(ema50.iloc[i])
        c4_e_curr = float(c4_ema.iloc[i]) if pd.notna(c4_ema.iloc[i]) else px
        st_prev, st_curr = int(supertrend_dir.iloc[i - 1]), int(supertrend_dir.iloc[i])
        c4_st_curr = int(c4_st_dir.iloc[i])
        rsi_curr, rsi_prev = float(rsi14.iloc[i]), float(rsi14.iloc[i - 1])
        macd_c = float(macd_line.iloc[i]) if pd.notna(macd_line.iloc[i]) else 0.0
        msig_c = float(macd_signal.iloc[i]) if pd.notna(macd_signal.iloc[i]) else 0.0
        mh_prev, mh_curr = float(macd_hist.iloc[i - 1]), float(macd_hist.iloc[i])
        chop_c = float(chop14.iloc[i]) if pd.notna(chop14.iloc[i]) else 50.0
        adx_c = float(adx14.iloc[i]) if pd.notna(adx14.iloc[i]) else 20.0
        bar_choppy = (chop_c >= 61.8) or (adx_c < 18.0 and chop_c >= 55.0)

        raw_buy_now = (px > c4_e_curr) and (c4_st_curr == 1) and (macd_c > msig_c) and (rsi_curr > c4_rsi_buy)
        raw_sell_now = (px < c4_e_curr) and (c4_st_curr == -1) and (macd_c < msig_c) and (rsi_curr < c4_rsi_sell)
        if regime_gate and bar_choppy and (raw_buy_now or raw_sell_now):
            blocked_signals_count += 1
        strong_buy_now = raw_buy_now and not (regime_gate and bar_choppy)
        strong_sell_now = raw_sell_now and not (regime_gate and bar_choppy)

        sig_side: str | None = None
        sig_label: str | None = None
        sig_strength = "normal"
        if strong_buy_now and not prev_strong_buy:
            sig_side, sig_label, sig_strength = "BUY", "4-in-1 STRONG BUY (ST+MACD+RSI+EMA200)", "strong"
        elif strong_sell_now and not prev_strong_sell:
            sig_side, sig_label, sig_strength = "SELL", "4-in-1 STRONG SELL (ST+MACD+RSI+EMA200)", "strong"
        elif st_prev == -1 and st_curr == 1:
            sig_side, sig_label = "BUY", "Supertrend Buy Flip"
        elif st_prev == 1 and st_curr == -1:
            sig_side, sig_label = "SELL", "Supertrend Sell Flip"
        elif e20_prev <= e50_prev and e20_curr > e50_curr:
            sig_side, sig_label = "BUY", "EMA20/50 Bull Cross"
        elif e20_prev >= e50_prev and e20_curr < e50_curr:
            sig_side, sig_label = "SELL", "EMA20/50 Bear Cross"
        elif mh_prev <= 0 and mh_curr > 0:
            sig_side, sig_label = "BUY", "MACD Bullish Cross"
        elif mh_prev >= 0 and mh_curr < 0:
            sig_side, sig_label = "SELL", "MACD Bearish Cross"
        elif rsi_prev < 30.0 and rsi_curr >= 30.0:
            sig_side, sig_label = "BUY", "RSI Oversold Reversal"
        elif rsi_prev > 70.0 and rsi_curr <= 70.0:
            sig_side, sig_label = "SELL", "RSI Overbought Reversal"

        prev_strong_buy = strong_buy_now
        prev_strong_sell = strong_sell_now

        if sig_side and sig_label:
            entry = {
                "time": t,
                "side": sig_side,
                "price": round(px, 6),
                "label": sig_label,
                "strength": sig_strength,
            }
            signals.append(entry)
            if sig_strength == "strong":
                strong_signals.append(entry)
            if i + 5 < len(df) and px > 0:
                fwd = float(close.iloc[i + 5])
                ret = ((fwd - px) / px) if sig_side == "BUY" else ((px - fwd) / px)
                hist_returns.append(ret)

    hist_signal_count = len(hist_returns)
    if hist_signal_count >= 1:
        wins = sum(1 for r in hist_returns if r > 0)
        gross_gain = sum(r for r in hist_returns if r > 0)
        gross_loss = sum(-r for r in hist_returns if r < 0)
        hist_win_rate_pct = round((wins / hist_signal_count) * 100.0, 1)
        hist_profit_factor = round(gross_gain / gross_loss, 2) if gross_loss > 0 else (9.99 if gross_gain > 0 else None)
    else:
        hist_win_rate_pct = None
        hist_profit_factor = None

    def _safe_last(series: pd.Series) -> float | None:
        val = series.iloc[-1]
        if pd.isna(val) or np.isinf(val):
            return None
        return round(float(val), 6)

    def _safe_prev(series: pd.Series) -> float | None:
        if len(series) < 2:
            return None
        val = series.iloc[-2]
        if pd.isna(val) or np.isinf(val):
            return None
        return round(float(val), 6)

    def _series_points(series: pd.Series) -> list[dict]:
        pts: list[dict] = []
        for t, v in zip(df["time"], series):
            if pd.notna(v) and not np.isinf(v):
                pts.append({"time": int(t), "value": round(float(v), 6)})
        return pts

    last_close = float(close.iloc[-1])
    last_e9 = _safe_last(ema9)
    last_e20 = _safe_last(ema20)
    last_e50 = _safe_last(ema50)
    last_e100 = _safe_last(ema100)
    last_e200 = _safe_last(ema200)
    last_hma20 = _safe_last(hma20)
    last_wma20 = _safe_last(wma20)
    last_dema20 = _safe_last(dema20)
    last_tema20 = _safe_last(tema20)
    last_s20 = _safe_last(sma20)
    last_s50 = _safe_last(sma50)
    last_s200 = _safe_last(sma200)
    last_jaw = _safe_last(alligator_jaw)
    last_teeth = _safe_last(alligator_teeth)
    last_lips = _safe_last(alligator_lips)
    last_mom10 = _safe_last(mom10)
    last_rvi = _safe_last(rvi_line)
    last_rvi_sig = _safe_last(rvi_signal)
    last_chaikin = _safe_last(chaikin_osc)
    last_dpo = _safe_last(dpo20)
    last_eom = _safe_last(eom14)
    last_mass = _safe_last(mass25)
    last_vol_osc = _safe_last(vol_osc)
    last_kst = _safe_last(kst_line)
    last_kst_sig = _safe_last(kst_signal)
    last_coppock = _safe_last(coppock)
    last_bull_p = _safe_last(bull_power)
    last_bear_p = _safe_last(bear_power)
    last_hv20 = _safe_last(hv20)
    last_stddev20 = _safe_last(stddev20)
    last_lr_mid = _safe_last(linreg_mid)
    last_lr_u = _safe_last(linreg_upper)
    last_lr_l = _safe_last(linreg_lower)
    last_ch_long = _safe_last(chandelier_long)
    last_ch_short = _safe_last(chandelier_short)
    last_rsi = _safe_last(rsi14)
    last_srsi_k = _safe_last(stoch_rsi_k)
    last_srsi_d = _safe_last(stoch_rsi_d)
    last_macd = _safe_last(macd_line)
    last_macd_sig = _safe_last(macd_signal)
    last_macd_hist = _safe_last(macd_hist)
    last_adx = _safe_last(adx14)
    last_pdi = _safe_last(plus_di)
    last_mdi = _safe_last(minus_di)
    last_aroon_up = _safe_last(aroon_up)
    last_aroon_down = _safe_last(aroon_down)
    last_vi_plus = _safe_last(vi_plus)
    last_vi_minus = _safe_last(vi_minus)
    last_chop = _safe_last(chop14)
    last_zscore = _safe_last(zscore20)
    last_stoch_k = _safe_last(stoch_k)
    last_stoch_d = _safe_last(stoch_d)
    last_cci = _safe_last(cci20)
    last_willr = _safe_last(willr14)
    last_mfi = _safe_last(mfi14)
    last_roc = _safe_last(roc12)
    last_ao = _safe_last(ao)
    last_trix = _safe_last(trix15)
    last_uo = _safe_last(uo)
    last_cmf = _safe_last(cmf20)
    last_force = _safe_last(force13)
    last_atr = _safe_last(atr14)
    last_vwap = _safe_last(vwap)
    last_st = _safe_last(supertrend_line)
    last_st_dir = int(supertrend_dir.iloc[-1])
    last_psar = _safe_last(psar_line)
    last_psar_dir = int(psar_dir.iloc[-1])
    last_tenkan = _safe_last(ichimoku_tenkan)
    last_kijun = _safe_last(ichimoku_kijun)
    last_bb_u, last_bb_l = _safe_last(bb_upper), _safe_last(bb_lower)
    last_kc_u, last_kc_l = _safe_last(keltner_upper), _safe_last(keltner_lower)
    keltner_squeeze = bool(
        last_bb_u and last_bb_l and last_kc_u and last_kc_l and last_bb_u < last_kc_u and last_bb_l > last_kc_l
    )
    obv_slope_up = bool(len(obv) >= 10 and float(obv.iloc[-1]) > float(obv.iloc[-10]))
    ad_rising = bool(len(ad_line) >= 10 and float(ad_line.iloc[-1]) > float(ad_line.iloc[-10]))

    if last_chop is not None and last_chop >= 61.8:
        market_state = "Choppy (High Whipsaw Risk — Wait)"
    elif last_chop is not None and last_chop <= 38.2 and (last_adx is None or last_adx >= 20):
        market_state = "Clean Trending Edge"
    elif last_adx is not None and last_adx >= 25:
        market_state = "Directional Trend"
    else:
        market_state = "Transitional / Moderate"

    if last_e20 is not None and last_e50 is not None:
        if last_close > last_e20 > last_e50 and last_st_dir == 1:
            trend_regime = "Strong Bullish"
        elif last_close > last_e50:
            trend_regime = "Mild Bullish"
        elif last_close < last_e20 < last_e50 and last_st_dir == -1:
            trend_regime = "Strong Bearish"
        elif last_close < last_e50:
            trend_regime = "Mild Bearish"
        else:
            trend_regime = "Consolidation"
    else:
        trend_regime = "Neutral"

    # 4-in-1 Custom Confluence Synchronization (Supertrend + MACD + RSI + EMA)
    last_c4_ema = _safe_last(c4_ema)
    last_c4_st = _safe_last(c4_st_line)
    last_c4_st_dir = int(c4_st_dir.iloc[-1])
    cond_ema200_buy = bool(last_c4_ema is not None and last_close > last_c4_ema)
    cond_ema200_sell = bool(last_c4_ema is not None and last_close < last_c4_ema)
    cond_st_buy = last_c4_st_dir == 1
    cond_st_sell = last_c4_st_dir == -1
    cond_macd_buy = bool(last_macd is not None and last_macd_sig is not None and last_macd > last_macd_sig)
    cond_macd_sell = bool(last_macd is not None and last_macd_sig is not None and last_macd < last_macd_sig)
    cond_rsi_buy = bool(last_rsi is not None and last_rsi > c4_rsi_buy)
    cond_rsi_sell = bool(last_rsi is not None and last_rsi < c4_rsi_sell)

    c4_conditions = [
        {
            "id": "ema200",
            "name": f"{c4_ema_len} EMA Macro Trend",
            "value": f"{last_close:.2f} vs {last_c4_ema:.2f}" if last_c4_ema is not None else "—",
            "buy_passed": cond_ema200_buy,
            "sell_passed": cond_ema200_sell,
            "rule_buy": f"Price > {c4_ema_len} EMA",
            "rule_sell": f"Price < {c4_ema_len} EMA",
        },
        {
            "id": "supertrend",
            "name": f"Supertrend ({c4_st_period},{c4_st_mult:g})",
            "value": f"{'Green (Buy)' if cond_st_buy else 'Red (Sell)'}" + (f" @ {last_c4_st:.2f}" if last_c4_st else ""),
            "buy_passed": cond_st_buy,
            "sell_passed": cond_st_sell,
            "rule_buy": "Supertrend Green (Buy)",
            "rule_sell": "Supertrend Red (Sell)",
        },
        {
            "id": "macd",
            "name": "MACD (12,26,9)",
            "value": f"{last_macd:.2f} vs {last_macd_sig:.2f}" if (last_macd is not None and last_macd_sig is not None) else "—",
            "buy_passed": cond_macd_buy,
            "sell_passed": cond_macd_sell,
            "rule_buy": "MACD > Signal",
            "rule_sell": "MACD < Signal",
        },
        {
            "id": "rsi",
            "name": "RSI (14) Momentum",
            "value": f"{last_rsi:.1f}" if last_rsi is not None else "—",
            "buy_passed": cond_rsi_buy,
            "sell_passed": cond_rsi_sell,
            "rule_buy": f"RSI > {c4_rsi_buy:g}",
            "rule_sell": f"RSI < {c4_rsi_sell:g}",
        },
    ]
    # Multi-State Probabilistic Regime Model (Layer 1 Regime Filter)
    hv_median = float(hv20.tail(min(90, len(hv20))).median()) if len(hv20) >= 15 else (last_hv20 or 20.0)
    hv_now = float(last_hv20) if last_hv20 is not None else hv_median
    vol_ratio_regime = hv_now / max(hv_median, 1.0)
    adx_val = float(last_adx) if last_adx is not None else 18.0
    chop_val = float(last_chop) if last_chop is not None else 50.0
    bull_bias = 1.0 if (last_e20 and last_e50 and last_close > last_e20 > last_e50) else 0.4 if (last_e20 and last_close > last_e20) else 0.0
    bear_bias = 1.0 if (last_e20 and last_e50 and last_close < last_e20 < last_e50) else 0.4 if (last_e20 and last_close < last_e20) else 0.0

    score_bull = max(0.05, ((adx_val - 12.0) / 20.0 + (60.0 - chop_val) / 30.0) * (0.4 + bull_bias))
    score_bear = max(0.05, ((adx_val - 12.0) / 20.0 + (60.0 - chop_val) / 30.0) * (0.4 + bear_bias))
    score_chop = max(0.1, (chop_val - 40.0) / 15.0 + max(0.0, (22.0 - adx_val) / 10.0))
    score_crash = max(0.05, (vol_ratio_regime - 1.25) * 2.0 + (1.2 if (last_roc is not None and last_roc < -4.0) else 0.0))

    raw_logits = np.array([score_bull, score_bear, score_chop, score_crash], dtype=float)
    exp_logits = np.exp(np.clip(raw_logits - np.max(raw_logits), -10.0, 10.0))
    probs = exp_logits / float(np.sum(exp_logits))

    is_crash_now = bool(vol_ratio_regime >= 1.75 and (last_roc is not None and last_roc < -4.0))
    is_choppy_now = bool((last_chop is not None and last_chop >= 61.8) or (adx_val < 18.0 and chop_val >= 55.0))
    if is_crash_now:
        dominant_regime = "HIGH_VOL_CRASH"
        regime_label = "High-Volatility Shock / Crash Risk"
    elif is_choppy_now:
        dominant_regime = "SIDEWAYS_CHOP"
        regime_label = "Sideways / Range Chop"
    elif last_e20 and last_e50 and last_close > last_e50 and adx_val >= 18.0:
        dominant_regime = "TRENDING_BULL"
        regime_label = "Trending Bullish Regime"
    elif last_e20 and last_e50 and last_close < last_e50 and adx_val >= 18.0:
        dominant_regime = "TRENDING_BEAR"
        regime_label = "Trending Bearish Regime"
    else:
        dominant_regime = "SIDEWAYS_CHOP"
        regime_label = "Transitional / Low-Edge Range"

    regime_info = {
        "state": dominant_regime,
        "label": regime_label,
        "is_choppy_or_crash": bool(is_choppy_now or is_crash_now),
        "regime_gate_active": regime_gate,
        "blocked_signals_count": blocked_signals_count,
        "vol_expansion_ratio": round(vol_ratio_regime, 2),
        "adx14": round(adx_val, 1),
        "chop14": round(chop_val, 1),
        "state_probs": {
            "trending_bull": round(float(probs[0]) * 100.0, 1),
            "trending_bear": round(float(probs[1]) * 100.0, 1),
            "sideways_chop": round(float(probs[2]) * 100.0, 1),
            "high_vol_crash": round(float(probs[3]) * 100.0, 1),
        },
        "recommendation": (
            "Trend strategies muted (Choppy/High-Vol Regime): Mean Reversion or Wait in Cash."
            if (is_choppy_now or is_crash_now)
            else "Directional Trend Regime active — Trend & 4-in-1 Confluence setups permitted."
        ),
    }

    # 5. TradingView Real-Time Predictive Indicators:
    # (a) LazyBear Squeeze Momentum (BB/Keltner Squeeze + LinReg Momentum)
    highest_20 = high.rolling(window=20, min_periods=5).max()
    lowest_20 = low.rolling(window=20, min_periods=5).min()
    donchian_mid_20 = (highest_20 + lowest_20) / 2.0
    sqz_basis = (donchian_mid_20 + sma20) / 2.0
    sqz_mom, _, _ = _compute_linreg_channel(close - sqz_basis, period=20, dev=1.0)
    last_sqz_mom = _safe_last(sqz_mom)
    prev_sqz_mom = _safe_prev(sqz_mom)
    prev_bb_u = _safe_prev(bb_upper)
    prev_bb_l = _safe_prev(bb_lower)
    prev_kc_u = _safe_prev(keltner_upper)
    prev_kc_l = _safe_prev(keltner_lower)
    was_squeezed = bool(
        prev_bb_u is not None and prev_bb_l is not None and prev_kc_u is not None and prev_kc_l is not None
        and prev_bb_l > prev_kc_l and prev_bb_u < prev_kc_u
    )
    if keltner_squeeze:
        squeeze_state = "SQUEEZE_ON"
    elif was_squeezed and last_sqz_mom is not None and last_sqz_mom > 0:
        squeeze_state = "FIRED_LONG"
    elif was_squeezed and last_sqz_mom is not None and last_sqz_mom < 0:
        squeeze_state = "FIRED_SHORT"
    elif last_sqz_mom is not None and prev_sqz_mom is not None and last_sqz_mom > 0 and last_sqz_mom > prev_sqz_mom:
        squeeze_state = "BULLISH_EXPANSION"
    elif last_sqz_mom is not None and prev_sqz_mom is not None and last_sqz_mom < 0 and last_sqz_mom < prev_sqz_mom:
        squeeze_state = "BEARISH_EXPANSION"
    else:
        squeeze_state = "NORMAL"

    # (b) UT Bot Alerts (ATR(10) * 1.5x Dynamic Trailing Stop Flip)
    ut_n = len(close)
    ut_stop = np.full(ut_n, np.nan, dtype=float)
    ut_dir = np.ones(ut_n, dtype=int)
    c_np = np.array(close, dtype=float, copy=False)
    ut_nloss = np.array(atr10 * 1.5, dtype=float, copy=False)
    for idx in range(1, ut_n):
        if np.isnan(ut_nloss[idx]):
            continue
        prev_s = ut_stop[idx - 1]
        if np.isnan(prev_s):
            ut_stop[idx] = c_np[idx] - ut_nloss[idx]
            ut_dir[idx] = 1
            continue
        nl = ut_nloss[idx]
        if c_np[idx] > prev_s and c_np[idx - 1] > prev_s:
            ut_stop[idx] = max(prev_s, c_np[idx] - nl)
        elif c_np[idx] < prev_s and c_np[idx - 1] < prev_s:
            ut_stop[idx] = min(prev_s, c_np[idx] + nl)
        elif c_np[idx] > prev_s:
            ut_stop[idx] = c_np[idx] - nl
        else:
            ut_stop[idx] = c_np[idx] + nl
        ut_dir[idx] = 1 if c_np[idx] >= ut_stop[idx] else -1
    ut_bot_line = pd.Series(ut_stop, index=close.index)
    last_ut_stop = _safe_last(ut_bot_line)
    last_ut_dir = int(ut_dir[-1]) if ut_n > 0 else 1
    prev_ut_dir = int(ut_dir[-2]) if ut_n > 1 else last_ut_dir
    ut_bot_flip = (
        "BUY_FLIP" if last_ut_dir == 1 and prev_ut_dir == -1
        else "SELL_FLIP" if last_ut_dir == -1 and prev_ut_dir == 1
        else "UPTREND" if last_ut_dir == 1
        else "DOWNTREND"
    )

    # (c) Smart Money Concepts: Market Structure (BOS / CHoCH) on 5-bar Swings
    smc_high = float(high.iloc[-35:-3].max()) if len(high) >= 12 else swing_high_20
    smc_low = float(low.iloc[-35:-3].min()) if len(low) >= 12 else swing_low_20
    if last_close > smc_high:
        smc_bias = "BULLISH_BOS" if (last_e50 and last_close > last_e50) else "BULLISH_CHOCH"
    elif last_close < smc_low:
        smc_bias = "BEARISH_BOS" if (last_e50 and last_close < last_e50) else "BEARISH_CHOCH"
    else:
        smc_bias = "RANGE"

    # (d) Volume Profile POC (Point of Control) & Value Area (70% volume)
    vp_poc = round(last_close, 6)
    vp_vah = round(swing_high_20, 6)
    vp_val = round(swing_low_20, 6)
    try:
        vp_win = df.tail(min(120, len(df)))
        p_min = float(vp_win["low"].min())
        p_max = float(vp_win["high"].max())
        if p_max > p_min:
            bins = 24
            edges = np.linspace(p_min, p_max, bins + 1)
            typ_p = ((vp_win["high"] + vp_win["low"] + vp_win["close"]) / 3.0).to_numpy(dtype=float)
            vols = vp_win["volume"].fillna(1.0).clip(lower=1.0).to_numpy(dtype=float)
            hist_v, _ = np.histogram(typ_p, bins=edges, weights=vols)
            poc_idx = int(np.argmax(hist_v))
            vp_poc = round(float((edges[poc_idx] + edges[poc_idx + 1]) / 2.0), 6)
            total_v = float(hist_v.sum())
            if total_v > 0:
                lo_i = hi_i = poc_idx
                acc_v = float(hist_v[poc_idx])
                while acc_v < total_v * 0.70 and (lo_i > 0 or hi_i < bins - 1):
                    left_v = float(hist_v[lo_i - 1]) if lo_i > 0 else -1.0
                    right_v = float(hist_v[hi_i + 1]) if hi_i < bins - 1 else -1.0
                    if right_v >= left_v and hi_i < bins - 1:
                        hi_i += 1
                        acc_v += right_v
                    elif lo_i > 0:
                        lo_i -= 1
                        acc_v += left_v
                    else:
                        break
                vp_val = round(float(edges[lo_i]), 6)
                vp_vah = round(float(edges[hi_i + 1]), 6)
    except Exception:
        pass

    c4_buy_score = sum(1 for c in c4_conditions if c["buy_passed"])
    c4_sell_score = sum(1 for c in c4_conditions if c["sell_passed"])
    raw_c4_signal = (
        "STRONG BUY"
        if c4_buy_score == 4
        else "STRONG SELL"
        if c4_sell_score == 4
        else "NEUTRAL (WAIT)"
    )
    regime_blocked_now = bool(regime_gate and (is_choppy_now or is_crash_now) and raw_c4_signal != "NEUTRAL (WAIT)")
    c4_signal = f"BLOCKED ({dominant_regime})" if regime_blocked_now else raw_c4_signal
    confluence_4in1 = {
        "signal": c4_signal,
        "raw_signal": raw_c4_signal,
        "regime_blocked": regime_blocked_now,
        "buy_score": c4_buy_score,
        "sell_score": c4_sell_score,
        "total_checks": 4,
        "params": {
            "ema_len": c4_ema_len,
            "st_period": c4_st_period,
            "st_mult": c4_st_mult,
            "rsi_buy": c4_rsi_buy,
            "rsi_sell": c4_rsi_sell,
            "regime_gate": regime_gate,
        },
        "conditions": c4_conditions,
    }

    scoreboard: list[dict] = [
        {
            "name": "4-in-1 Confluence (ST+MACD+RSI+EMA200)",
            "category": "All-in-One",
            "value": f"{c4_signal} ({max(c4_buy_score, c4_sell_score)}/4)",
            "signal": "Bullish" if c4_signal == "STRONG BUY" else "Bearish" if c4_signal == "STRONG SELL" else "Neutral",
            "explanation": "Strong Buy/Sell only when Price>EMA200, Supertrend, MACD & RSI all agree",
        },
        {"name": "EMA 20 / 50 Trend", "category": "Trend", "value": f"{last_e20:.2f} / {last_e50:.2f}" if (last_e20 and last_e50) else "—", "signal": "Bullish" if (last_e20 and last_e50 and last_close > last_e20 > last_e50) else "Bearish" if (last_e20 and last_e50 and last_close < last_e20 < last_e50) else "Neutral", "explanation": "Short-term vs medium-term trend"},
        {"name": "EMA 100 / 200 Macro", "category": "Trend", "value": f"{last_e100:.2f} / {last_e200:.2f}" if (last_e100 and last_e200) else "—", "signal": "Bullish" if (last_e100 and last_e200 and last_close > last_e100 > last_e200) else "Bearish" if (last_e100 and last_e200 and last_close < last_e100 < last_e200) else "Neutral", "explanation": "Institutional macro trend regime"},
        {"name": "Hull MA (20)", "category": "Trend", "value": f"{last_hma20:.2f}" if last_hma20 else "—", "signal": "Bullish" if (last_hma20 and last_close > last_hma20) else "Bearish" if (last_hma20 and last_close < last_hma20) else "Neutral", "explanation": "Fast, low-lag trend average"},
        {"name": "Supertrend (10,3)", "category": "Trend", "value": f"{last_st:.2f} ({'UP' if last_st_dir == 1 else 'DOWN'})" if last_st else "—", "signal": "Bullish" if last_st_dir == 1 else "Bearish", "explanation": "ATR trailing trend stop"},
        {"name": "Parabolic SAR", "category": "Trend", "value": f"{last_psar:.2f} ({'UP' if last_psar_dir == 1 else 'DOWN'})" if last_psar else "—", "signal": "Bullish" if last_psar_dir == 1 else "Bearish", "explanation": "Stop-and-reverse trend dots"},
        {"name": "Chandelier Trailing Stop", "category": "Risk/Exit", "value": f"SL {last_ch_long:.2f}" if last_ch_long else "—", "signal": "Bullish" if (last_ch_long and last_close > last_ch_long) else "Bearish" if (last_ch_long and last_close < last_ch_long) else "Neutral", "explanation": "22-bar 3xATR trailing profit lock"},
        {"name": "Linear Regression (50)", "category": "Trend", "value": f"{last_lr_mid:.2f}" if last_lr_mid else "—", "signal": "Bullish" if (last_lr_mid and last_close > last_lr_mid) else "Bearish" if (last_lr_mid and last_close < last_lr_mid) else "Neutral", "explanation": "50-bar statistical fair-value slope"},
        {"name": "Ichimoku (9/26)", "category": "Trend", "value": f"{last_tenkan:.2f} / {last_kijun:.2f}" if (last_tenkan and last_kijun) else "—", "signal": "Bullish" if (last_tenkan and last_kijun and last_tenkan > last_kijun and last_close > last_kijun) else "Bearish" if (last_tenkan and last_kijun and last_tenkan < last_kijun and last_close < last_kijun) else "Neutral", "explanation": "Tenkan vs Kijun equilibrium"},
        {"name": "Aroon (25) Trend", "category": "Trend", "value": f"Up {last_aroon_up:.0f} / Dn {last_aroon_down:.0f}" if (last_aroon_up is not None and last_aroon_down is not None) else "—", "signal": "Bullish" if (last_aroon_up is not None and last_aroon_down is not None and last_aroon_up >= 70 and last_aroon_down < 40) else "Bearish" if (last_aroon_up is not None and last_aroon_down is not None and last_aroon_down >= 70 and last_aroon_up < 40) else "Neutral", "explanation": "Detects fresh trend vs aging range"},
        {"name": "Vortex Indicator (14)", "category": "Trend", "value": f"+{last_vi_plus:.2f} / -{last_vi_minus:.2f}" if (last_vi_plus and last_vi_minus) else "—", "signal": "Bullish" if (last_vi_plus and last_vi_minus and last_vi_plus > last_vi_minus * 1.03) else "Bearish" if (last_vi_plus and last_vi_minus and last_vi_minus > last_vi_plus * 1.03) else "Neutral", "explanation": "VI+ above VI- confirms upward thrust"},
        {"name": "RSI (14)", "category": "Momentum", "value": f"{last_rsi:.1f}" if last_rsi is not None else "—", "signal": "Bullish" if (last_rsi is not None and (last_rsi < 35 or 52 <= last_rsi <= 68)) else "Bearish" if (last_rsi is not None and (last_rsi > 72 or last_rsi < 45)) else "Neutral", "explanation": "Oversold (<30) / Overbought (>70)"},
        {"name": "Stoch RSI (14,14,3)", "category": "Momentum", "value": f"%K {last_srsi_k:.1f} / %D {last_srsi_d:.1f}" if (last_srsi_k is not None and last_srsi_d is not None) else "—", "signal": "Bullish" if (last_srsi_k is not None and last_srsi_d is not None and (last_srsi_k < 25 or (last_srsi_k > last_srsi_d and last_srsi_k < 80))) else "Bearish" if (last_srsi_k is not None and last_srsi_d is not None and (last_srsi_k > 85 or (last_srsi_k < last_srsi_d and last_srsi_k > 20))) else "Neutral", "explanation": "Precision dip-entry oscillator"},
        {"name": "MACD (12,26,9)", "category": "Momentum", "value": f"{last_macd_hist:+.3f}" if last_macd_hist is not None else "—", "signal": "Bullish" if (last_macd_hist is not None and last_macd_hist > 0) else "Bearish" if (last_macd_hist is not None and last_macd_hist < 0) else "Neutral", "explanation": "Histogram > 0 = upward momentum"},
        {"name": "Stochastic (14,3)", "category": "Momentum", "value": f"%K {last_stoch_k:.1f} / %D {last_stoch_d:.1f}" if (last_stoch_k is not None and last_stoch_d is not None) else "—", "signal": "Bullish" if (last_stoch_k is not None and last_stoch_d is not None and last_stoch_k > last_stoch_d and last_stoch_k < 80) else "Bearish" if (last_stoch_k is not None and last_stoch_d is not None and last_stoch_k < last_stoch_d and last_stoch_k > 20) else "Neutral", "explanation": "Swing timing (%K vs %D)"},
        {"name": "Awesome Oscillator", "category": "Momentum", "value": f"{last_ao:+.2f}" if last_ao is not None else "—", "signal": "Bullish" if (last_ao is not None and last_ao > 0) else "Bearish" if (last_ao is not None and last_ao < 0) else "Neutral", "explanation": "Midpoint 5/34 momentum wave"},
        {"name": "ROC (12)", "category": "Momentum", "value": f"{last_roc:+.2f}%" if last_roc is not None else "—", "signal": "Bullish" if (last_roc is not None and last_roc > 1.0) else "Bearish" if (last_roc is not None and last_roc < -1.0) else "Neutral", "explanation": "12-bar % price velocity"},
        {"name": "TRIX (15)", "category": "Momentum", "value": f"{last_trix:+.3f}" if last_trix is not None else "—", "signal": "Bullish" if (last_trix is not None and last_trix > 0) else "Bearish" if (last_trix is not None and last_trix < 0) else "Neutral", "explanation": "Triple-smoothed trend slope"},
        {"name": "Ultimate Oscillator", "category": "Momentum", "value": f"{last_uo:.1f}" if last_uo is not None else "—", "signal": "Bullish" if (last_uo is not None and (last_uo < 32 or last_uo > 55)) else "Bearish" if (last_uo is not None and (last_uo > 70 or last_uo < 45)) else "Neutral", "explanation": "Multi-timeframe buying pressure"},
        {"name": "CCI (20)", "category": "Momentum", "value": f"{last_cci:.1f}" if last_cci is not None else "—", "signal": "Bullish" if (last_cci is not None and last_cci > 100) else "Bearish" if (last_cci is not None and last_cci < -100) else "Neutral", "explanation": "Cyclical breakout (>+100 / <-100)"},
        {"name": "Williams %R (14)", "category": "Momentum", "value": f"{last_willr:.1f}" if last_willr is not None else "—", "signal": "Bullish" if (last_willr is not None and last_willr < -80) else "Bearish" if (last_willr is not None and last_willr > -20) else "Neutral", "explanation": "-80 oversold / -20 overbought"},
        {"name": "Price Z-Score (20)", "category": "Statistics", "value": f"{last_zscore:+.2f}σ" if last_zscore is not None else "—", "signal": "Bullish" if (last_zscore is not None and (-2.5 <= last_zscore <= -1.2 or 0.2 <= last_zscore <= 1.5)) else "Bearish" if (last_zscore is not None and (last_zscore > 2.2 or last_zscore < -2.8)) else "Neutral", "explanation": "Statistical stretch (>+2σ chase risk)"},
        {"name": "ADX (14) +DI/-DI", "category": "Strength", "value": f"{last_adx:.1f} (+{last_pdi:.0f}/-{last_mdi:.0f})" if (last_adx is not None and last_pdi is not None and last_mdi is not None) else "—", "signal": "Bullish" if (last_adx is not None and last_adx >= 20 and (last_pdi or 0) > (last_mdi or 0)) else "Bearish" if (last_adx is not None and last_adx >= 20 and (last_mdi or 0) > (last_pdi or 0)) else "Neutral", "explanation": "Trend strength (>25 strong)"},
        {"name": "Choppiness Index (14)", "category": "Regime", "value": f"{last_chop:.1f}" if last_chop is not None else "—", "signal": "Bullish" if (last_chop is not None and last_chop <= 38.2 and last_e20 and last_close > last_e20) else "Bearish" if (last_chop is not None and last_chop <= 38.2 and last_e20 and last_close < last_e20) else "Neutral", "explanation": "<38.2 Trending / >61.8 Choppy Wait"},
        {"name": "BB/Keltner Squeeze", "category": "Volatility", "value": "Squeeze Active" if keltner_squeeze else "Normal", "signal": "Neutral", "explanation": "Bollinger inside Keltner = breakout brewing"},
        {"name": "ATR (14) Volatility", "category": "Volatility", "value": f"{((last_atr / last_close) * 100):.2f}%" if (last_atr and last_close) else "—", "signal": "Neutral", "explanation": "Average candle range for SL sizing"},
        {"name": "MFI (14) Money Flow", "category": "Volume", "value": f"{last_mfi:.1f}" if last_mfi is not None else "—", "signal": "Bullish" if (last_mfi is not None and (last_mfi < 25 or 55 <= last_mfi <= 75)) else "Bearish" if (last_mfi is not None and last_mfi > 80) else "Neutral", "explanation": "Volume-weighted buying pressure"},
        {"name": "Chaikin Money Flow (20)", "category": "Volume", "value": f"{last_cmf:+.2f}" if last_cmf is not None else "—", "signal": "Bullish" if (last_cmf is not None and last_cmf > 0.05) else "Bearish" if (last_cmf is not None and last_cmf < -0.05) else "Neutral", "explanation": ">0 accumulation / <0 distribution"},
        {"name": "Accum/Dist Line (10d)", "category": "Volume", "value": "Inflow" if ad_rising else "Outflow", "signal": "Bullish" if ad_rising else "Bearish", "explanation": "Institutional smart-money flow"},
        {"name": "VWAP", "category": "Volume", "value": f"{last_vwap:.2f}" if last_vwap else "—", "signal": "Bullish" if (last_vwap and last_close > last_vwap) else "Bearish" if (last_vwap and last_close < last_vwap) else "Neutral", "explanation": "Price vs volume-weighted average"},
        {"name": "OBV (10-Bar Flow)", "category": "Volume", "value": "Rising" if obv_slope_up else "Falling", "signal": "Bullish" if obv_slope_up else "Bearish", "explanation": "Cumulative volume accumulation"},
        {"name": "SMA 20 / SMA 50", "category": "Trend", "value": f"{last_s20:.2f} / {last_s50:.2f}" if (last_s20 and last_s50) else "—", "signal": "Bullish" if (last_s20 and last_s50 and last_close > last_s20 > last_s50) else "Bearish" if (last_s20 and last_s50 and last_close < last_s20 < last_s50) else "Neutral", "explanation": "Classic simple moving averages"},
        {"name": "WMA / DEMA / TEMA (20)", "category": "Trend", "value": f"{last_dema20:.2f} / {last_tema20:.2f}" if (last_dema20 and last_tema20) else "—", "signal": "Bullish" if (last_tema20 and last_close > last_tema20) else "Bearish" if (last_tema20 and last_close < last_tema20) else "Neutral", "explanation": "Zero-lag & weighted trend averages"},
        {"name": "Williams Alligator (13/8/5)", "category": "Trend", "value": f"{last_lips:.2f} > {last_jaw:.2f}" if (last_lips and last_jaw) else "—", "signal": "Bullish" if (last_lips and last_teeth and last_jaw and last_lips > last_teeth > last_jaw) else "Bearish" if (last_lips and last_teeth and last_jaw and last_lips < last_teeth < last_jaw) else "Neutral", "explanation": "Lips > Teeth > Jaw = awake uptrend"},
        {"name": "Momentum (10)", "category": "Momentum", "value": f"{last_mom10:+.2f}" if last_mom10 is not None else "—", "signal": "Bullish" if (last_mom10 is not None and last_mom10 > 0) else "Bearish" if (last_mom10 is not None and last_mom10 < 0) else "Neutral", "explanation": "10-bar net price velocity"},
        {"name": "RVI (10) Relative Vigor", "category": "Momentum", "value": f"{last_rvi:+.3f}" if last_rvi is not None else "—", "signal": "Bullish" if (last_rvi is not None and last_rvi_sig is not None and last_rvi > last_rvi_sig) else "Bearish" if (last_rvi is not None and last_rvi_sig is not None and last_rvi < last_rvi_sig) else "Neutral", "explanation": "Close strength relative to candle range"},
        {"name": "Know Sure Thing (KST)", "category": "Momentum", "value": f"{last_kst:+.1f}" if last_kst is not None else "—", "signal": "Bullish" if (last_kst is not None and last_kst_sig is not None and last_kst > last_kst_sig) else "Bearish" if (last_kst is not None and last_kst_sig is not None and last_kst < last_kst_sig) else "Neutral", "explanation": "Multi-cycle summed ROC momentum"},
        {"name": "Coppock Curve", "category": "Momentum", "value": f"{last_coppock:+.2f}" if last_coppock is not None else "—", "signal": "Bullish" if (last_coppock is not None and last_coppock > 0) else "Bearish" if (last_coppock is not None and last_coppock < 0) else "Neutral", "explanation": "Long-term bottom & bull confirmation"},
        {"name": "Elder-Ray (Bull/Bear Power)", "category": "Strength", "value": f"+{last_bull_p:.2f} / {last_bear_p:.2f}" if (last_bull_p is not None and last_bear_p is not None) else "—", "signal": "Bullish" if (last_bull_p is not None and last_bear_p is not None and last_bull_p > 0 and last_bear_p > -abs(last_bull_p) * 0.5) else "Bearish" if (last_bear_p is not None and last_bear_p < 0 and (last_bull_p or 0) <= 0) else "Neutral", "explanation": "Buyers vs sellers power around EMA(13)"},
        {"name": "Detrended Price Osc (20)", "category": "Momentum", "value": f"{last_dpo:+.2f}" if last_dpo is not None else "—", "signal": "Bullish" if (last_dpo is not None and last_dpo > 0) else "Bearish" if (last_dpo is not None and last_dpo < 0) else "Neutral", "explanation": "Short-term cycle wave around 0"},
        {"name": "Chaikin Oscillator", "category": "Volume", "value": f"{last_chaikin:+.0f}" if last_chaikin is not None else "—", "signal": "Bullish" if (last_chaikin is not None and last_chaikin > 0) else "Bearish" if (last_chaikin is not None and last_chaikin < 0) else "Neutral", "explanation": "A/D momentum surge (>0 buying flow)"},
        {"name": "Volume Oscillator (5/10)", "category": "Volume", "value": f"{last_vol_osc:+.1f}%" if last_vol_osc is not None else "—", "signal": "Bullish" if (last_vol_osc is not None and last_vol_osc > 10 and last_e20 and last_close > last_e20) else "Neutral", "explanation": "Short vs slow volume expansion %"},
        {"name": "Ease of Movement (14)", "category": "Volume", "value": f"{last_eom:+.2f}" if last_eom is not None else "—", "signal": "Bullish" if (last_eom is not None and last_eom > 0) else "Bearish" if (last_eom is not None and last_eom < 0) else "Neutral", "explanation": "Price travel efficiency per volume"},
        {"name": "Mass Index (25)", "category": "Volatility", "value": f"{last_mass:.1f}" if last_mass is not None else "—", "signal": "Neutral", "explanation": ">27 signals potential reversal bulge"},
        {"name": "Historical Volatility (20)", "category": "Volatility", "value": f"{last_hv20:.1f}%" if last_hv20 is not None else "—", "signal": "Neutral", "explanation": "Annualized 20-bar realized volatility %"},
        {"name": "Camarilla Pivots (L3/H3)", "category": "Levels", "value": f"{cam_l3:.2f} / {cam_h3:.2f}", "signal": "Bullish" if last_close > cam_h3 else "Bearish" if last_close < cam_l3 else "Neutral", "explanation": "Intraday reversal & breakout levels"},
        {"name": "Squeeze Momentum (LazyBear)", "category": "Predictive", "value": f"{squeeze_state} ({last_sqz_mom:+.2f})" if last_sqz_mom is not None else squeeze_state, "signal": "Bullish" if squeeze_state in ("FIRED_LONG", "BULLISH_EXPANSION") else "Bearish" if squeeze_state in ("FIRED_SHORT", "BEARISH_EXPANSION") else "Neutral", "explanation": "Predicts volatility breakout direction before/as BB leaves Keltner"},
        {"name": "UT Bot ATR Trailing Flip", "category": "Predictive", "value": f"{ut_bot_flip} ({last_ut_stop:.2f})" if last_ut_stop else ut_bot_flip, "signal": "Bullish" if last_ut_dir == 1 else "Bearish", "explanation": "Real-time ATR(10) 1.5x trend-flip & trailing stop"},
        {"name": "Market Structure (BOS / CHoCH)", "category": "Smart Money", "value": smc_bias, "signal": "Bullish" if "BULLISH" in smc_bias else "Bearish" if "BEARISH" in smc_bias else "Neutral", "explanation": "Detects institutional Break of Structure & trend reversals"},
        {"name": "Volume Profile (POC / VA)", "category": "Volume", "value": f"POC {vp_poc:.2f} ({vp_val:.2f}-{vp_vah:.2f})", "signal": "Bullish" if last_close > vp_poc and (vol_ratio or 1.0) >= 1.0 else "Bearish" if last_close < vp_poc and (vol_ratio or 1.0) >= 1.0 else "Neutral", "explanation": "High-volume institutional Point of Control & 70% Value Area"},
    ]

    interpretations = {
        "rsi": "Oversold" if (last_rsi is not None and last_rsi < 30) else "Overbought" if (last_rsi is not None and last_rsi > 70) else "Healthy Bullish" if (last_rsi is not None and last_rsi >= 55) else "Soft / Weak" if (last_rsi is not None and last_rsi <= 45) else "Neutral",
        "macd": "Positive momentum" if (last_macd_hist is not None and last_macd_hist > 0) else "Negative momentum" if (last_macd_hist is not None and last_macd_hist < 0) else "Flat",
        "adx": "Strong trend (>25)" if (last_adx is not None and last_adx >= 25) else "Range-bound (<25)",
        "stoch": "Oversold (<20)" if (last_stoch_k is not None and last_stoch_k < 20) else "Overbought (>80)" if (last_stoch_k is not None and last_stoch_k > 80) else "Mid-range",
        "volume": "Activity spike" if (vol_ratio is not None and vol_ratio >= 1.5) else "Low volume" if (vol_ratio is not None and vol_ratio < 0.7) else "Normal volume",
        "regime": market_state,
    }

    snapshot = {
        "last_close": round(last_close, 6),
        "ema9": last_e9,
        "ema20": last_e20,
        "ema50": last_e50,
        "ema100": last_e100,
        "ema200": last_e200,
        "hma20": last_hma20,
        "wma20": last_wma20,
        "dema20": last_dema20,
        "tema20": last_tema20,
        "sma20": _safe_last(sma20),
        "sma50": _safe_last(sma50),
        "sma200": last_s200,
        "alligator_jaw": last_jaw,
        "alligator_teeth": last_teeth,
        "alligator_lips": last_lips,
        "camarilla_h3": round(cam_h3, 6),
        "camarilla_h4": round(cam_h4, 6),
        "camarilla_l3": round(cam_l3, 6),
        "camarilla_l4": round(cam_l4, 6),
        "mom10": last_mom10,
        "rvi10": last_rvi,
        "chaikin_osc": last_chaikin,
        "dpo20": last_dpo,
        "eom14": last_eom,
        "mass25": last_mass,
        "vol_osc": last_vol_osc,
        "kst": last_kst,
        "coppock": last_coppock,
        "bull_power": last_bull_p,
        "bear_power": last_bear_p,
        "hv20": last_hv20,
        "stddev20": last_stddev20,
        "linreg_mid": last_lr_mid,
        "linreg_upper": last_lr_u,
        "linreg_lower": last_lr_l,
        "chandelier_long": last_ch_long,
        "chandelier_short": last_ch_short,
        "vwap": last_vwap,
        "supertrend": last_st,
        "supertrend_dir": last_st_dir,
        "psar": last_psar,
        "psar_dir": last_psar_dir,
        "ichimoku_tenkan": last_tenkan,
        "ichimoku_kijun": last_kijun,
        "donchian_high": _safe_last(donchian_high),
        "donchian_low": _safe_last(donchian_low),
        "keltner_upper": last_kc_u,
        "keltner_lower": last_kc_l,
        "keltner_squeeze": keltner_squeeze,
        "rsi14": last_rsi,
        "stoch_rsi_k": last_srsi_k,
        "stoch_rsi_d": last_srsi_d,
        "macd": last_macd,
        "macd_signal": last_macd_sig,
        "macd_hist": last_macd_hist,
        "stoch_k": last_stoch_k,
        "stoch_d": last_stoch_d,
        "cci20": last_cci,
        "willr14": last_willr,
        "adx14": last_adx,
        "plus_di": last_pdi,
        "minus_di": last_mdi,
        "aroon_up": last_aroon_up,
        "aroon_down": last_aroon_down,
        "vi_plus": last_vi_plus,
        "vi_minus": last_vi_minus,
        "chop14": last_chop,
        "zscore20": last_zscore,
        "roc12": last_roc,
        "ao": last_ao,
        "trix15": last_trix,
        "uo": last_uo,
        "mfi14": last_mfi,
        "cmf20": last_cmf,
        "force13": last_force,
        "obv_rising": obv_slope_up,
        "ad_rising": ad_rising,
        "bb_upper": last_bb_u,
        "bb_lower": last_bb_l,
        "atr14": last_atr,
        "atr_pct": round((last_atr / last_close) * 100.0, 2) if (last_atr and last_close) else None,
        "volume_ratio_20": round(vol_ratio, 2) if vol_ratio is not None else None,
        "pivot": round(pivot, 6),
        "resistance_1": round(r1, 6),
        "resistance_2": round(r2, 6),
        "support_1": round(s1, 6),
        "support_2": round(s2, 6),
        "fib_382": fib_382,
        "fib_500": fib_500,
        "fib_618": fib_618,
        "swing_high_20": round(swing_high_20, 6),
        "swing_low_20": round(swing_low_20, 6),
        "trend_regime": trend_regime,
        "market_state": market_state,
        "hist_signal_count": hist_signal_count,
        "hist_win_rate_pct": hist_win_rate_pct,
        "hist_profit_factor": hist_profit_factor,
        "squeeze_momentum": last_sqz_mom,
        "squeeze_state": squeeze_state,
        "ut_bot_stop": last_ut_stop,
        "ut_bot_dir": last_ut_dir,
        "ut_bot_flip": ut_bot_flip,
        "smc_bias": smc_bias,
        "smc_swing_high": round(smc_high, 6),
        "smc_swing_low": round(smc_low, 6),
        "vp_poc": vp_poc,
        "vp_vah": vp_vah,
        "vp_val": vp_val,
    }

    return {
        "available": True,
        "bar_count": len(df),
        "snapshot": snapshot,
        "interpretations": interpretations,
        "scoreboard": scoreboard,
        "regime": regime_info,
        "confluence_4in1": confluence_4in1,
        "overlays": {
            "ema9": _series_points(ema9),
            "ema20": _series_points(ema20),
            "ema50": _series_points(ema50),
            "ema100": _series_points(ema100),
            "ema200": _series_points(ema200),
            "hma20": _series_points(hma20),
            "wma20": _series_points(wma20),
            "dema20": _series_points(dema20),
            "tema20": _series_points(tema20),
            "sma20": _series_points(sma20),
            "sma50": _series_points(sma50),
            "sma200": _series_points(sma200),
            "alligator_jaw": _series_points(alligator_jaw),
            "alligator_teeth": _series_points(alligator_teeth),
            "alligator_lips": _series_points(alligator_lips),
            "env_upper": _series_points(env_upper),
            "env_lower": _series_points(env_lower),
            "linreg_mid": _series_points(linreg_mid),
            "linreg_upper": _series_points(linreg_upper),
            "linreg_lower": _series_points(linreg_lower),
            "chandelier_long": _series_points(chandelier_long),
            "chandelier_short": _series_points(chandelier_short),
            "vwap": _series_points(vwap),
            "supertrend": _series_points(supertrend_line),
            "c4_ema": _series_points(c4_ema),
            "c4_supertrend": _series_points(c4_st_line),
            "psar": _series_points(psar_line),
            "bb_upper": _series_points(bb_upper),
            "bb_lower": _series_points(bb_lower),
            "keltner_upper": _series_points(keltner_upper),
            "keltner_lower": _series_points(keltner_lower),
            "ichimoku_tenkan": _series_points(ichimoku_tenkan),
            "ichimoku_kijun": _series_points(ichimoku_kijun),
            "ichimoku_senkou_a": _series_points(ichimoku_senkou_a),
            "ichimoku_senkou_b": _series_points(ichimoku_senkou_b),
            "donchian_high": _series_points(donchian_high),
            "donchian_low": _series_points(donchian_low),
            "ut_bot": _series_points(ut_bot_line),
        },
        "oscillators": {
            "rsi14": _series_points(rsi14),
            "stoch_rsi_k": _series_points(stoch_rsi_k),
            "stoch_rsi_d": _series_points(stoch_rsi_d),
            "macd_line": _series_points(macd_line),
            "macd_signal": _series_points(macd_signal),
            "macd_hist": _series_points(macd_hist),
            "stoch_k": _series_points(stoch_k),
            "stoch_d": _series_points(stoch_d),
            "adx14": _series_points(adx14),
            "plus_di": _series_points(plus_di),
            "minus_di": _series_points(minus_di),
            "aroon_up": _series_points(aroon_up),
            "aroon_down": _series_points(aroon_down),
            "vi_plus": _series_points(vi_plus),
            "vi_minus": _series_points(vi_minus),
            "chop14": _series_points(chop14),
            "zscore20": _series_points(zscore20),
            "cci20": _series_points(cci20),
            "mfi14": _series_points(mfi14),
            "willr14": _series_points(willr14),
            "obv": _series_points(obv),
            "ad_line": _series_points(ad_line),
            "roc12": _series_points(roc12),
            "ao": _series_points(ao),
            "cmf20": _series_points(cmf20),
            "atr14": _series_points(atr14),
            "trix15": _series_points(trix15),
            "uo": _series_points(uo),
            "force13": _series_points(force13),
            "mom10": _series_points(mom10),
            "rvi_line": _series_points(rvi_line),
            "rvi_signal": _series_points(rvi_signal),
            "chaikin_osc": _series_points(chaikin_osc),
            "dpo20": _series_points(dpo20),
            "eom14": _series_points(eom14),
            "mass25": _series_points(mass25),
            "vol_osc": _series_points(vol_osc),
            "kst_line": _series_points(kst_line),
            "kst_signal": _series_points(kst_signal),
            "coppock": _series_points(coppock),
            "bull_power": _series_points(bull_power),
            "bear_power": _series_points(bear_power),
            "hv20": _series_points(hv20),
            "stddev20": _series_points(stddev20),
            "squeeze_mom": _series_points(sqz_mom),
        },
        "signals": signals[-40:],
        "strong_signals": strong_signals[-30:],
    }
