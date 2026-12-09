"""Statistical Arbitrage (Pairs Trading) Engine: Cointegration Heuristic, Z-Score & Spread Backtest."""

from __future__ import annotations

import asyncio
import math
from typing import Any

import numpy as np
import pandas as pd

from app.adapters.market_data.router import market_data_router
from app.domain.catalog import get_instrument_by_symbol
from app.domain.models import DataStatus, OHLCVBar
from app.engines.indicators import bars_to_dataframe

CURATED_PAIRS: list[dict[str, str]] = [
    {"country": "IN", "sector": "Private Banking", "symbol_a": "NSE:HDFCBANK", "symbol_b": "NSE:ICICIBANK"},
    {"country": "IN", "sector": "IT Services", "symbol_a": "NSE:TCS", "symbol_b": "NSE:INFY"},
    {"country": "IN", "sector": "PSU & Private Banking", "symbol_a": "NSE:SBIN", "symbol_b": "NSE:AXISBANK"},
    {"country": "IN", "sector": "Energy & Oil", "symbol_a": "NSE:RELIANCE", "symbol_b": "NSE:ONGC"},
    {"country": "IN", "sector": "Ferrous Metals", "symbol_a": "NSE:JSWSTEEL", "symbol_b": "NSE:TATASTEEL"},
    {"country": "IN", "sector": "NBFC & FinServ", "symbol_a": "NSE:BAJFINANCE", "symbol_b": "NSE:BAJAJFINSV"},
    {"country": "US", "sector": "Mega-Cap Tech", "symbol_a": "NASDAQ:MSFT", "symbol_b": "NASDAQ:AAPL"},
    {"country": "US", "sector": "AI & Semiconductors", "symbol_a": "NASDAQ:NVDA", "symbol_b": "NASDAQ:GOOGL"},
    {"country": "CRYPTO", "sector": "Crypto Majors", "symbol_a": "CRYPTO:BTCUSDT", "symbol_b": "CRYPTO:ETHUSDT"},
]


def _estimate_half_life(spread: np.ndarray) -> float | None:
    """Estimate Ornstein-Uhlenbeck half-life in bars: dS_t = lambda * S_{t-1} + c + eps."""
    if len(spread) < 15:
        return None
    s_lag = spread[:-1]
    ds = np.diff(spread)
    var_lag = float(np.var(s_lag))
    if var_lag <= 1e-12:
        return None
    # OLS slope lambda of ds on s_lag
    s_mean = float(np.mean(s_lag))
    ds_mean = float(np.mean(ds))
    cov = float(np.sum((s_lag - s_mean) * (ds - ds_mean)))
    ss_x = float(np.sum((s_lag - s_mean) ** 2))
    if ss_x <= 1e-12:
        return None
    lam = cov / ss_x
    if lam >= -1e-4:
        return None  # non-mean-reverting on this sample
    phi = max(1e-6, 1.0 + lam)
    hl = -math.log(2.0) / math.log(phi)
    return round(min(250.0, max(0.5, hl)), 1)


def compute_pair_analytics(
    *,
    bars_a: list[OHLCVBar],
    bars_b: list[OHLCVBar],
    symbol_a: str,
    symbol_b: str,
    lookback: int = 120,
    z_entry: float = 2.0,
    z_exit: float = 0.5,
    pair_capital: float = 100_000.0,
) -> dict[str, Any]:
    """Compute log-OLS hedge ratio, rolling Z-score spread, correlation, half-life, and pair backtest."""
    df_a = bars_to_dataframe(bars_a)
    df_b = bars_to_dataframe(bars_b)
    if df_a.empty or df_b.empty:
        return {"available": False, "reason": "Insufficient OHLCV bars for one or both symbols."}

    # Normalize daily timestamps by date bucket when timestamps are daily so different tz closes still align cleanly,
    # while preserving exact unix timestamp buckets for intraday intervals.
    df_a = df_a.copy()
    df_b = df_b.copy()
    diffs_a = df_a["time"].diff().dropna()
    is_daily_or_slower = len(diffs_a) > 0 and float(diffs_a.median()) >= 43_200
    if is_daily_or_slower:
        df_a["key"] = pd.to_datetime(df_a["time"], unit="s", utc=True).dt.strftime("%Y-%m-%d")
        df_b["key"] = pd.to_datetime(df_b["time"], unit="s", utc=True).dt.strftime("%Y-%m-%d")
    else:
        df_a["key"] = df_a["time"].astype(int)
        df_b["key"] = df_b["time"].astype(int)

    merged = (
        pd.merge(
            df_a[["key", "time", "close"]].rename(columns={"close": "close_a"}),
            df_b[["key", "close"]].rename(columns={"close": "close_b"}),
            on="key",
            how="inner",
        )
        .sort_values("time")
        .tail(max(30, min(int(lookback), 400)))
        .reset_index(drop=True)
    )

    if len(merged) < 25:
        return {
            "available": False,
            "reason": f"Only {len(merged)} overlapping bars between {symbol_a} and {symbol_b} (need at least 25).",
        }

    px_a = merged["close_a"].to_numpy(dtype=float)
    px_b = merged["close_b"].to_numpy(dtype=float)
    times = merged["time"].to_numpy(dtype=int)
    if np.any(px_a <= 0) or np.any(px_b <= 0):
        return {"available": False, "reason": "Invalid non-positive prices in pair history."}

    log_a = np.log(px_a)
    log_b = np.log(px_b)

    # OLS log(A) = alpha + beta * log(B) + spread
    b_mean = float(np.mean(log_b))
    a_mean = float(np.mean(log_a))
    var_b = float(np.sum((log_b - b_mean) ** 2))
    if var_b <= 1e-12:
        beta = 1.0
        alpha = a_mean - b_mean
    else:
        beta = float(np.sum((log_b - b_mean) * (log_a - a_mean)) / var_b)
        beta = float(np.clip(beta, 0.2, 3.0))
        alpha = float(a_mean - beta * b_mean)

    spread = log_a - (alpha + beta * log_b)

    # Rolling window Z-score (or full window if short)
    roll_w = min(30, max(12, len(spread) // 3))
    s_series = pd.Series(spread)
    roll_mean = s_series.rolling(roll_w, min_periods=roll_w).mean()
    roll_std = s_series.rolling(roll_w, min_periods=roll_w).std(ddof=0)
    z_series = ((s_series - roll_mean) / roll_std.replace(0.0, np.nan)).fillna(0.0)
    z_arr = z_series.to_numpy(dtype=float)

    current_z = float(z_arr[-1])
    ret_a = np.diff(log_a)
    ret_b = np.diff(log_b)
    corr_full = float(np.corrcoef(ret_a, ret_b)[0, 1]) if len(ret_a) >= 10 else 0.0
    corr_30 = (
        float(np.corrcoef(ret_a[-30:], ret_b[-30:])[0, 1])
        if len(ret_a) >= 30
        else corr_full
    )
    if math.isnan(corr_full):
        corr_full = 0.0
    if math.isnan(corr_30):
        corr_30 = corr_full

    half_life = _estimate_half_life(spread)

    # Simple Walk-Forward Pair Spread Backtest (Market-Neutral 50/50 capital leg split scaled by beta)
    pos = 0  # +1 = Long Spread (Long A, Short B), -1 = Short Spread (Short A, Long B)
    entry_a = 0.0
    entry_b = 0.0
    trades = 0
    wins = 0
    equity = 1.0
    peak = 1.0
    max_dd = 0.0
    fee_rt = 0.0010  # 10 bps round-trip across legs

    for i in range(roll_w, len(spread)):
        z = float(z_arr[i])
        if pos == 0:
            if z <= -abs(z_entry):
                pos = 1
                entry_a, entry_b = float(px_a[i]), float(px_b[i])
            elif z >= abs(z_entry):
                pos = -1
                entry_a, entry_b = float(px_a[i]), float(px_b[i])
        else:
            close_long = pos == 1 and z >= -abs(z_exit)
            close_short = pos == -1 and z <= abs(z_exit)
            stop_out = (pos == 1 and z <= -3.8) or (pos == -1 and z >= 3.8)
            if close_long or close_short or stop_out or i == len(spread) - 1:
                ra = (float(px_a[i]) - entry_a) / entry_a
                rb = (float(px_b[i]) - entry_b) / entry_b
                leg_weight_b = min(1.5, max(0.3, abs(beta)))
                denom = 1.0 + leg_weight_b
                raw_ret = pos * (ra - leg_weight_b * rb) / denom - fee_rt
                equity *= max(0.2, 1.0 + raw_ret)
                trades += 1
                if raw_ret > 0:
                    wins += 1
                pos = 0
        if equity > peak:
            peak = equity
        dd = (peak - equity) / peak * 100.0 if peak > 0 else 0.0
        if dd > max_dd:
            max_dd = dd

    win_rate_pct = round((wins / trades) * 100.0, 1) if trades > 0 else 0.0
    total_ret_pct = round((equity - 1.0) * 100.0, 2)

    # Actionable Signal + Neutrality Verdict
    coint_quality = (
        "HIGH"
        if (corr_full >= 0.55 and half_life is not None and half_life <= 25.0)
        else "MODERATE"
        if (corr_full >= 0.35 or (half_life is not None and half_life <= 40.0))
        else "WEAK (REGIME DIVERGENCE)"
    )

    if current_z >= abs(z_entry):
        signal = f"SHORT {symbol_a.split(':')[-1]} / LONG {symbol_b.split(':')[-1]}"
        direction = "SHORT_SPREAD"
        rationale = (
            f"Spread Z-Score (+{current_z:.2f}σ >= +{z_entry:.1f}σ): {symbol_a} outperform kar chuka hai relative to {symbol_b}. "
            f"Mean reversion edge: Short A, Long {beta:.2f}x B jab tak Z-Score ±{z_exit:.1f}σ par wapas aaye."
        )
    elif current_z <= -abs(z_entry):
        signal = f"LONG {symbol_a.split(':')[-1]} / SHORT {symbol_b.split(':')[-1]}"
        direction = "LONG_SPREAD"
        rationale = (
            f"Spread Z-Score ({current_z:.2f}σ <= -{z_entry:.1f}σ): {symbol_a} oversold hai relative to {symbol_b}. "
            f"Mean reversion edge: Long A, Short {beta:.2f}x B jab tak Z-Score ±{z_exit:.1f}σ par converge ho."
        )
    elif abs(current_z) <= abs(z_exit):
        signal = "CONVERGED / TAKE PROFIT"
        direction = "NEUTRAL"
        rationale = f"Z-Score ({current_z:+.2f}σ) equilibrium band (±{z_exit:.1f}σ) ke andar hai — open spread positions book karne ka zone."
    else:
        signal = "WATCHLIST (NO ENTRY YET)"
        direction = "WATCH"
        rationale = f"Z-Score ({current_z:+.2f}σ) entry threshold (±{z_entry:.1f}σ) se kam hai — extreme divergence ka wait karein."

    # Hedge-ratio balanced capital split
    half_cap = max(1000.0, float(pair_capital)) / (1.0 + beta)
    cap_a = round(half_cap, 2)
    cap_b = round(half_cap * beta, 2)
    last_a = float(px_a[-1])
    last_b = float(px_b[-1])
    qty_a = max(1, int(round(cap_a / last_a))) if last_a > 0 else 0
    qty_b = max(1, int(round(cap_b / last_b))) if last_b > 0 else 0

    series_out = [
        {
            "time": int(times[i]),
            "zscore": round(float(z_arr[i]), 3),
            "spread_pct": round(float(spread[i]) * 100.0, 3),
            "price_a": round(float(px_a[i]), 4),
            "price_b": round(float(px_b[i]), 4),
        }
        for i in range(max(0, len(spread) - 90), len(spread))
    ]

    return {
        "available": True,
        "symbol_a": symbol_a,
        "symbol_b": symbol_b,
        "aligned_bars": len(merged),
        "price_a": round(last_a, 4),
        "price_b": round(last_b, 4),
        "hedge_ratio_beta": round(beta, 4),
        "correlation_full": round(corr_full, 3),
        "correlation_30": round(corr_30, 3),
        "current_zscore": round(current_z, 3),
        "z_entry_threshold": z_entry,
        "z_exit_threshold": z_exit,
        "half_life_bars": half_life,
        "cointegration_quality": coint_quality,
        "signal": signal,
        "direction": direction,
        "rationale": rationale,
        "leg_sizing": {
            "capital_total": round(cap_a + cap_b, 2),
            "leg_a_qty": qty_a,
            "leg_a_notional": round(qty_a * last_a, 2),
            "leg_b_qty": qty_b,
            "leg_b_notional": round(qty_b * last_b, 2),
        },
        "spread_backtest": {
            "trades": trades,
            "win_rate_pct": win_rate_pct,
            "total_return_pct": total_ret_pct,
            "max_drawdown_pct": round(max_dd, 2),
        },
        "series": series_out,
    }


async def analyze_pair_live(
    *,
    symbol_a: str,
    symbol_b: str,
    timeframe: str = "1d",
    lookback: int = 120,
    z_entry: float = 2.0,
    z_exit: float = 0.5,
    pair_capital: float = 100_000.0,
) -> dict[str, Any]:
    inst_a = get_instrument_by_symbol(symbol_a)
    inst_b = get_instrument_by_symbol(symbol_b)
    if inst_a is None or inst_b is None:
        return {
            "available": False,
            "symbol_a": symbol_a,
            "symbol_b": symbol_b,
            "reason": "Unknown canonical symbol(s) in pair.",
        }

    s_a, s_b = await asyncio.gather(
        market_data_router.get_ohlcv(inst_a, timeframe=timeframe, limit=max(120, min(lookback + 40, 400))),
        market_data_router.get_ohlcv(inst_b, timeframe=timeframe, limit=max(120, min(lookback + 40, 400))),
    )
    if s_a.status not in (DataStatus.OK, DataStatus.DELAYED) or s_b.status not in (DataStatus.OK, DataStatus.DELAYED):
        return {
            "available": False,
            "symbol_a": inst_a.canonical_symbol,
            "symbol_b": inst_b.canonical_symbol,
            "reason": f"Market data unavailable ({s_a.status.value} / {s_b.status.value})",
        }

    res = compute_pair_analytics(
        bars_a=s_a.bars,
        bars_b=s_b.bars,
        symbol_a=inst_a.canonical_symbol,
        symbol_b=inst_b.canonical_symbol,
        lookback=lookback,
        z_entry=z_entry,
        z_exit=z_exit,
        pair_capital=pair_capital,
    )
    res["name_a"] = inst_a.name
    res["name_b"] = inst_b.name
    res["currency_a"] = inst_a.currency
    res["currency_b"] = inst_b.currency
    return res


async def scan_curated_pairs(
    *,
    country: str = "IN",
    timeframe: str = "1d",
    lookback: int = 120,
    z_entry: float = 2.0,
) -> dict[str, Any]:
    cc = (country or "IN").upper().strip()
    targets = [p for p in CURATED_PAIRS if cc == "ALL" or p["country"] == cc]
    if not targets:
        targets = CURATED_PAIRS

    results = await asyncio.gather(
        *(
            analyze_pair_live(
                symbol_a=p["symbol_a"],
                symbol_b=p["symbol_b"],
                timeframe=timeframe,
                lookback=lookback,
                z_entry=z_entry,
            )
            for p in targets
        ),
        return_exceptions=True,
    )

    pairs_out: list[dict[str, Any]] = []
    for meta, item in zip(targets, results):
        if isinstance(item, Exception) or not isinstance(item, dict):
            continue
        item["sector"] = meta["sector"]
        item["country"] = meta["country"]
        pairs_out.append(item)

    pairs_out.sort(
        key=lambda x: (1 if x.get("available") else 0, abs(float(x.get("current_zscore") or 0.0))),
        reverse=True,
    )
    active_signals = sum(1 for p in pairs_out if p.get("direction") in ("LONG_SPREAD", "SHORT_SPREAD"))
    return {
        "country": cc,
        "timeframe": timeframe,
        "pairs_scanned": len(pairs_out),
        "active_signals": active_signals,
        "pairs": pairs_out,
    }
