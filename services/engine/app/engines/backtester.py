"""Deterministic strategy backtesting engine with benchmark alpha, risk brackets, and multi-strategy comparison."""

from __future__ import annotations

from datetime import datetime, timezone
import math
import numpy as np
import pandas as pd

from app.domain.models import OHLCVBar
from app.engines.indicators import bars_to_dataframe


STRATEGY_CATALOG: dict[str, dict[str, str]] = {
    "ema_crossover": {
        "label": "EMA Crossover (12/26)",
        "style": "Trend Following",
        "summary": "Buys when 12-bar EMA crosses above 26-bar EMA; exits when short trend weakens below long EMA.",
    },
    "rsi_mean_reversion": {
        "label": "RSI Mean Reversion (32/68)",
        "style": "Dip Buying / Oversold",
        "summary": "Buys oversold dips when RSI(14) drops below 32 and takes profit once RSI recovers above 68.",
    },
    "bollinger_breakout": {
        "label": "Bollinger Breakout (20, 2σ)",
        "style": "Volatility Breakout",
        "summary": "Enters when price breaks above upper 20-bar Bollinger Band (2σ) and exits below the 20-bar mean.",
    },
    "macd_momentum": {
        "label": "MACD Momentum (12/26/9)",
        "style": "Momentum Shift",
        "summary": "Enters on bullish MACD line crossovers above Signal line and exits on bearish momentum flips.",
    },
    "supertrend_trend": {
        "label": "ATR Supertrend (10, 3x)",
        "style": "Volatility Trailing Trend",
        "summary": "Follows major sustained trends using 3x ATR dynamic trailing support and exits on trend breakdown.",
    },
    "ai_confluence": {
        "label": "AI Multi-Factor Confluence",
        "style": "Multi-Indicator Score",
        "summary": "Combines EMA20>EMA50 trend, MACD momentum, RSI healthy zone, and VWAP flow for high-conviction entries.",
    },
    "supertrend_macd_rsi_ema200": {
        "label": "4-in-1 Confluence (Supertrend + MACD + RSI + EMA200)",
        "style": "Strict 4-Way Confirmation",
        "summary": "Enters Strong Buy only when Close > 200 EMA, Supertrend is Buy (Green), MACD > Signal, and RSI > 55; exits on Strong Sell or trend/momentum breakdown.",
    },
}


def _bars_per_year(timeframe: str) -> float:
    return {
        "1m": 252.0 * 375.0,
        "5m": 252.0 * 75.0,
        "15m": 252.0 * 25.0,
        "1h": 252.0 * 6.5,
        "4h": 252.0 * 2.0,
        "1d": 252.0,
        "1wk": 52.0,
    }.get(timeframe, 252.0)


def _compute_rsi(close: pd.Series, period: int = 14) -> pd.Series:
    delta = close.diff()
    gain = delta.clip(lower=0.0)
    loss = -delta.clip(upper=0.0)
    avg_g = gain.ewm(alpha=1.0 / period, min_periods=period, adjust=False).mean()
    avg_l = loss.ewm(alpha=1.0 / period, min_periods=period, adjust=False).mean()
    rs = avg_g / avg_l.replace(0.0, np.nan)
    rsi = 100.0 - (100.0 / (1.0 + rs))
    return pd.Series(np.where((avg_l == 0.0) & (avg_g > 0.0), 100.0, rsi), index=close.index).fillna(50.0)


def _compute_supertrend_direction(df: pd.DataFrame, period: int = 10, mult: float = 3.0) -> np.ndarray:
    high = df["high"].astype(float).to_numpy()
    low = df["low"].astype(float).to_numpy()
    close = df["close"].astype(float).to_numpy()
    n = len(close)
    prev_close = np.roll(close, 1)
    prev_close[0] = close[0]
    tr = np.maximum(high - low, np.maximum(np.abs(high - prev_close), np.abs(low - prev_close)))
    atr = pd.Series(tr).ewm(alpha=1.0 / period, min_periods=period, adjust=False).mean().to_numpy()

    hl2 = (high + low) / 2.0
    upper_basic = hl2 + mult * atr
    lower_basic = hl2 - mult * atr

    upper_final = upper_basic.copy()
    lower_final = lower_basic.copy()
    direction = np.ones(n, dtype=int)

    for i in range(1, n):
        if upper_basic[i] < upper_final[i - 1] or close[i - 1] > upper_final[i - 1]:
            upper_final[i] = upper_basic[i]
        else:
            upper_final[i] = upper_final[i - 1]

        if lower_basic[i] > lower_final[i - 1] or close[i - 1] < lower_final[i - 1]:
            lower_final[i] = lower_basic[i]
        else:
            lower_final[i] = lower_final[i - 1]

        if direction[i - 1] == 1:
            direction[i] = -1 if close[i] < lower_final[i] else 1
        else:
            direction[i] = 1 if close[i] > upper_final[i] else -1

    return np.where(direction == 1, 1, 0)


def _generate_strategy_signals(df: pd.DataFrame, strategy_name: str, cfg: dict) -> np.ndarray | None:
    close = df["close"].astype(float)
    volume = df["volume"].astype(float) if "volume" in df.columns else pd.Series(1.0, index=df.index)

    if strategy_name == "ema_crossover":
        fast = int(cfg.get("fast_period", 12))
        slow = int(cfg.get("slow_period", 26))
        ema_fast = close.ewm(span=fast, adjust=False).mean()
        ema_slow = close.ewm(span=slow, adjust=False).mean()
        return np.where(ema_fast > ema_slow, 1, 0)

    if strategy_name == "rsi_mean_reversion":
        low_thr = float(cfg.get("rsi_low", 32.0))
        high_thr = float(cfg.get("rsi_high", 68.0))
        rsi = _compute_rsi(close, period=14)
        pos = 0
        sig_list = []
        for val in rsi:
            if pos == 0 and val < low_thr:
                pos = 1
            elif pos == 1 and val > high_thr:
                pos = 0
            sig_list.append(pos)
        return np.array(sig_list, dtype=int)

    if strategy_name == "bollinger_breakout":
        period = int(cfg.get("period", 20))
        std_mult = float(cfg.get("std_dev", 2.0))
        sma = close.rolling(window=period).mean()
        std = close.rolling(window=period).std(ddof=0)
        upper = sma + std_mult * std
        pos = 0
        sig_list = []
        for c, u, m in zip(close, upper, sma):
            if pd.notna(u) and pd.notna(m):
                if pos == 0 and c > u:
                    pos = 1
                elif pos == 1 and c < m:
                    pos = 0
            sig_list.append(pos)
        return np.array(sig_list, dtype=int)

    if strategy_name == "macd_momentum":
        fast = int(cfg.get("fast_period", 12))
        slow = int(cfg.get("slow_period", 26))
        sig_p = int(cfg.get("signal_period", 9))
        macd_line = close.ewm(span=fast, adjust=False).mean() - close.ewm(span=slow, adjust=False).mean()
        signal_line = macd_line.ewm(span=sig_p, adjust=False).mean()
        return np.where(macd_line > signal_line, 1, 0)

    if strategy_name == "supertrend_trend":
        period = int(cfg.get("atr_period", 10))
        mult = float(cfg.get("atr_mult", 3.0))
        return _compute_supertrend_direction(df, period=period, mult=mult)

    if strategy_name == "ai_confluence":
        ema20 = close.ewm(span=20, adjust=False).mean()
        ema50 = close.ewm(span=50, adjust=False).mean()
        macd_line = close.ewm(span=12, adjust=False).mean() - close.ewm(span=26, adjust=False).mean()
        signal_line = macd_line.ewm(span=9, adjust=False).mean()
        rsi = _compute_rsi(close, period=14)
        vwap_roll = (
            (close * volume.clip(lower=1.0)).rolling(window=20, min_periods=5).sum()
            / volume.clip(lower=1.0).rolling(window=20, min_periods=5).sum()
        ).fillna(close.rolling(window=20, min_periods=1).mean())

        pos = 0
        sig_list = []
        for c, e20, e50, m_val, s_val, r_val, vw in zip(close, ema20, ema50, macd_line, signal_line, rsi, vwap_roll):
            score = 0
            score += 1 if e20 > e50 else -1
            score += 1 if c > e20 else -1
            score += 1 if m_val > s_val else -1
            if 45.0 <= r_val <= 72.0:
                score += 1
            elif r_val < 30.0 or r_val > 78.0:
                score -= 1
            score += 1 if c >= vw else 0
            if pos == 0 and score >= 3:
                pos = 1
            elif pos == 1 and score <= -1:
                pos = 0
            sig_list.append(pos)
        return np.array(sig_list, dtype=int)

    if strategy_name == "supertrend_macd_rsi_ema200":
        ema_len = max(10, int(cfg.get("ema_len", 200)))
        st_period = max(3, int(cfg.get("st_period", 10)))
        st_mult = max(0.5, float(cfg.get("st_mult", 3.0)))
        ema_trend = close.ewm(span=ema_len, adjust=False).mean()
        st_dir = _compute_supertrend_direction(df, period=st_period, mult=st_mult)
        macd_line = close.ewm(span=12, adjust=False).mean() - close.ewm(span=26, adjust=False).mean()
        signal_line = macd_line.ewm(span=9, adjust=False).mean()
        rsi = _compute_rsi(close, period=14)
        rsi_buy = float(cfg.get("rsi_buy", 55.0))
        rsi_sell = float(cfg.get("rsi_sell", 45.0))

        pos = 0
        sig_list = []
        for c, e200, st, m_val, s_val, r_val in zip(close, ema_trend, st_dir, macd_line, signal_line, rsi):
            strong_buy = (c > e200) and (st == 1) and (m_val > s_val) and (r_val > rsi_buy)
            strong_sell = (c < e200) and (st == 0) and (m_val < s_val) and (r_val < rsi_sell)
            if pos == 0 and strong_buy:
                pos = 1
            elif pos == 1 and (strong_sell or (st == 0 and m_val < s_val)):
                pos = 0
            sig_list.append(pos)
        return np.array(sig_list, dtype=int)

    return None


def _compute_period_returns(df: pd.DataFrame, eq_series: pd.Series, bh_series: pd.Series) -> list[dict]:
    times = pd.to_datetime(df["time"].astype(int), unit="s", utc=True)
    span_days = max(1, int((times.iloc[-1] - times.iloc[0]).days))
    freq = "%Y" if span_days >= 420 else "%Y-%m"

    periods: list[dict] = []
    buckets: dict[str, list[int]] = {}
    for i, ts in enumerate(times):
        key = ts.strftime(freq)
        buckets.setdefault(key, []).append(i)

    prev_eq = float(eq_series.iloc[0])
    prev_bh = float(bh_series.iloc[0])
    for idx, (label, indices) in enumerate(buckets.items()):
        end_i = indices[-1]
        start_eq = float(eq_series.iloc[indices[0]]) if idx == 0 else prev_eq
        start_bh = float(bh_series.iloc[indices[0]]) if idx == 0 else prev_bh
        end_eq = float(eq_series.iloc[end_i])
        end_bh = float(bh_series.iloc[end_i])
        strat_ret = ((end_eq - start_eq) / start_eq * 100.0) if start_eq > 0 else 0.0
        bh_ret = ((end_bh - start_bh) / start_bh * 100.0) if start_bh > 0 else 0.0
        periods.append(
            {
                "period": label,
                "strategy_return_pct": round(strat_ret, 2),
                "buy_hold_return_pct": round(bh_ret, 2),
                "alpha_pct": round(strat_ret - bh_ret, 2),
            }
        )
        prev_eq = end_eq
        prev_bh = end_bh
    return periods[-12:]


def _build_insights(
    *,
    strategy_name: str,
    total_return_pct: float,
    buy_hold_return_pct: float,
    alpha_pct: float,
    max_drawdown_pct: float,
    win_rate_pct: float,
    profit_factor: float,
    sharpe: float,
    closed_trades: int,
    sl_exits: int,
    tp_exits: int,
    total_fees_paid: float,
    initial_capital: float,
) -> dict:
    meta = STRATEGY_CATALOG.get(strategy_name, {"label": strategy_name, "style": "Systematic"})
    if closed_trades < 2:
        verdict_badge = "INSUFFICIENT SAMPLE"
        tone = "warning"
        headline = f"Only {closed_trades} closed trade(s) fired on this lookback — increase lookback to 3Y/5Y or test another strategy."
    elif alpha_pct >= 2.0 and total_return_pct > 0 and profit_factor >= 1.25:
        verdict_badge = "OUTPERFORMS BUY & HOLD"
        tone = "positive"
        headline = f"{meta['label']} beat Buy & Hold by +{alpha_pct:.1f}% with Profit Factor {profit_factor:.2f} and {win_rate_pct:.0f}% win rate."
    elif total_return_pct > 0 and alpha_pct < 0:
        verdict_badge = "PROFITABLE · TRAILS BUY & HOLD"
        tone = "warning"
        headline = f"Strategy made +{total_return_pct:.1f}%, but passive Buy & Hold returned +{buy_hold_return_pct:.1f}% (lower risk/exposure may still appeal)."
    elif total_return_pct > 0:
        verdict_badge = "PROFITABLE"
        tone = "positive"
        headline = f"Generated +{total_return_pct:.1f}% across {closed_trades} closed trades with -{max_drawdown_pct:.1f}% max drawdown."
    else:
        verdict_badge = "UNDERPERFORMS / NEGATIVE"
        tone = "negative"
        headline = f"Strategy lost {total_return_pct:.1f}% on this instrument — avoid trading this rule blindly; compare alternatives."

    highlights: list[str] = []
    if profit_factor >= 1.6 and closed_trades >= 3:
        highlights.append(f"Strong Profit Factor ({profit_factor:.2f}): winning rupees significantly outweighed losing trades.")
    elif 0 < profit_factor < 1.0 and closed_trades >= 2:
        highlights.append(f"Weak Profit Factor ({profit_factor:.2f} < 1.0): average losses exceeded cumulative gains.")

    if max_drawdown_pct <= 12.0:
        highlights.append(f"Controlled Drawdown (-{max_drawdown_pct:.1f}%): capital stayed well protected during market dips.")
    elif max_drawdown_pct >= 25.0:
        highlights.append(f"Deep Drawdown (-{max_drawdown_pct:.1f}%): consider tightening Stop Loss % or lowering position sizing.")

    if sharpe >= 1.2:
        highlights.append(f"Healthy Risk-Adjusted Sharpe ({sharpe:.2f}) — smooth upward equity progression.")

    if sl_exits > 0 or tp_exits > 0:
        highlights.append(f"Risk brackets triggered {sl_exits} Stop-Loss exit(s) and {tp_exits} Take-Profit target(s).")

    fee_pct = (total_fees_paid / initial_capital * 100.0) if initial_capital > 0 else 0.0
    if fee_pct >= 2.0:
        highlights.append(f"High Friction Drag: brokerage & slippage consumed {fee_pct:.1f}% of initial capital over frequent flips.")

    if not highlights:
        highlights.append(f"Executed {closed_trades} completed round-trip trades vs Buy & Hold benchmark ({buy_hold_return_pct:+.1f}%).")

    return {
        "verdict_badge": verdict_badge,
        "tone": tone,
        "headline": headline,
        "strategy_label": meta["label"],
        "strategy_style": meta["style"],
        "highlights": highlights[:4],
    }


def run_backtest(
    *,
    bars: list[OHLCVBar],
    strategy_name: str = "ema_crossover",
    initial_capital: float = 100_000.0,
    fee_bps: float = 5.0,
    slippage_bps: float = 5.0,
    stop_loss_pct: float = 0.0,
    take_profit_pct: float = 0.0,
    timeframe: str = "1d",
    params: dict | None = None,
) -> dict:
    """Run a long-only event-loop backtest with intra-bar SL/TP, Buy & Hold benchmark, and institutional analytics."""
    df = bars_to_dataframe(bars)
    if df.empty or len(df) < 30:
        return {
            "available": False,
            "error_detail": "Need at least 30 historical bars to run backtest",
        }

    cfg = params or {}
    signals = _generate_strategy_signals(df, strategy_name, cfg)
    if signals is None:
        return {
            "available": False,
            "error_detail": f"Unsupported strategy: {strategy_name}",
        }

    close_arr = df["close"].astype(float).to_numpy()
    high_arr = df["high"].astype(float).to_numpy() if "high" in df.columns else close_arr
    low_arr = df["low"].astype(float).to_numpy() if "low" in df.columns else close_arr
    open_arr = df["open"].astype(float).to_numpy() if "open" in df.columns else close_arr
    time_arr = df["time"].astype(int).to_numpy()

    cost_rate = (fee_bps + slippage_bps) / 10_000.0
    sl_frac = max(0.0, float(stop_loss_pct) / 100.0)
    tp_frac = max(0.0, float(take_profit_pct) / 100.0)

    cash = float(initial_capital)
    shares = 0.0
    entry_price = 0.0
    entry_bar_idx = 0
    entry_time = 0
    raw_entry_price = 0.0
    cooldown_bar = -1

    trades: list[dict] = []
    trade_pairs: list[dict] = []
    equity_curve: list[dict] = []

    wins = 0
    closed_trades = 0
    gross_profit = 0.0
    gross_loss = 0.0
    trade_returns: list[float] = []
    hold_bars_list: list[int] = []
    cur_win_streak = 0
    cur_loss_streak = 0
    max_win_streak = 0
    max_loss_streak = 0
    bars_in_market = 0
    total_fees_paid = 0.0
    sl_exits = 0
    tp_exits = 0
    signal_exits = 0

    first_px = float(close_arr[0]) if float(close_arr[0]) > 0 else 1.0
    bh_entry_px = first_px * (1.0 + cost_rate)
    bh_shares = float(initial_capital) / bh_entry_px if bh_entry_px > 0 else 0.0

    for i in range(len(df)):
        t = int(time_arr[i])
        px = float(close_arr[i])
        hi = float(high_arr[i])
        lo = float(low_arr[i])
        op = float(open_arr[i])
        target = int(signals[i])

        # Check intra-bar Stop Loss / Take Profit BEFORE close signal evaluation
        if shares > 0.0:
            bars_in_market += 1
            exit_px_raw: float | None = None
            exit_reason: str | None = None

            if sl_frac > 0.0:
                stop_level = raw_entry_price * (1.0 - sl_frac)
                if op <= stop_level:
                    exit_px_raw = op
                    exit_reason = "STOP_LOSS"
                elif lo <= stop_level:
                    exit_px_raw = stop_level
                    exit_reason = "STOP_LOSS"

            if exit_reason is None and tp_frac > 0.0:
                target_level = raw_entry_price * (1.0 + tp_frac)
                if op >= target_level:
                    exit_px_raw = op
                    exit_reason = "TAKE_PROFIT"
                elif hi >= target_level:
                    exit_px_raw = target_level
                    exit_reason = "TAKE_PROFIT"

            if exit_reason is not None and exit_px_raw is not None:
                fill_px = exit_px_raw * (1.0 - cost_rate)
                gross_proceeds = shares * exit_px_raw
                fee_exit = gross_proceeds - (shares * fill_px)
                total_fees_paid += fee_exit
                proceeds = shares * fill_px
                pnl = proceeds - (shares * entry_price)
                ret_pct = ((proceeds / (shares * entry_price)) - 1.0) * 100.0 if entry_price > 0 else 0.0
                hold_bars = max(1, i - entry_bar_idx)

                closed_trades += 1
                trade_returns.append(ret_pct)
                hold_bars_list.append(hold_bars)
                if pnl > 0:
                    wins += 1
                    gross_profit += pnl
                    cur_win_streak += 1
                    cur_loss_streak = 0
                    max_win_streak = max(max_win_streak, cur_win_streak)
                else:
                    gross_loss += abs(pnl)
                    cur_loss_streak += 1
                    cur_win_streak = 0
                    max_loss_streak = max(max_loss_streak, cur_loss_streak)

                if exit_reason == "STOP_LOSS":
                    sl_exits += 1
                else:
                    tp_exits += 1

                trades.append({"time": t, "side": "SELL", "price": round(fill_px, 4), "quantity": round(shares, 6), "pnl": round(pnl, 2), "reason": exit_reason})
                trade_pairs.append(
                    {
                        "entry_time": entry_time,
                        "exit_time": t,
                        "entry_price": round(entry_price, 4),
                        "exit_price": round(fill_px, 4),
                        "quantity": round(shares, 6),
                        "pnl": round(pnl, 2),
                        "return_pct": round(ret_pct, 2),
                        "hold_bars": hold_bars,
                        "exit_reason": exit_reason,
                        "status": "CLOSED",
                    }
                )
                cash = proceeds
                shares = 0.0
                cooldown_bar = i

        if target == 1 and shares == 0.0 and px > 0 and i != cooldown_bar:
            fill_px = px * (1.0 + cost_rate)
            fee_entry = (cash / px - cash / fill_px) * px if px > 0 else 0.0
            total_fees_paid += max(0.0, fee_entry)
            shares = cash / fill_px
            entry_price = fill_px
            raw_entry_price = px
            entry_bar_idx = i
            entry_time = t
            cash = 0.0
            trades.append({"time": t, "side": "BUY", "price": round(fill_px, 4), "quantity": round(shares, 6)})
        elif target == 0 and shares > 0.0:
            fill_px = px * (1.0 - cost_rate)
            total_fees_paid += shares * px * cost_rate
            proceeds = shares * fill_px
            pnl = proceeds - (shares * entry_price)
            ret_pct = ((proceeds / (shares * entry_price)) - 1.0) * 100.0 if entry_price > 0 else 0.0
            hold_bars = max(1, i - entry_bar_idx)

            closed_trades += 1
            signal_exits += 1
            trade_returns.append(ret_pct)
            hold_bars_list.append(hold_bars)
            if pnl > 0:
                wins += 1
                gross_profit += pnl
                cur_win_streak += 1
                cur_loss_streak = 0
                max_win_streak = max(max_win_streak, cur_win_streak)
            else:
                gross_loss += abs(pnl)
                cur_loss_streak += 1
                cur_win_streak = 0
                max_loss_streak = max(max_loss_streak, cur_loss_streak)

            trades.append({"time": t, "side": "SELL", "price": round(fill_px, 4), "quantity": round(shares, 6), "pnl": round(pnl, 2), "reason": "SIGNAL_EXIT"})
            trade_pairs.append(
                {
                    "entry_time": entry_time,
                    "exit_time": t,
                    "entry_price": round(entry_price, 4),
                    "exit_price": round(fill_px, 4),
                    "quantity": round(shares, 6),
                    "pnl": round(pnl, 2),
                    "return_pct": round(ret_pct, 2),
                    "hold_bars": hold_bars,
                    "exit_reason": "SIGNAL_EXIT",
                    "status": "CLOSED",
                }
            )
            cash = proceeds
            shares = 0.0

        equity = cash + shares * px
        bh_eq = bh_shares * px
        equity_curve.append({"time": t, "equity": round(equity, 2), "benchmark_equity": round(bh_eq, 2)})

    # If a position remains open at the final bar, record it visibly in trade_pairs as OPEN (without distorting closed_trades)
    if shares > 0.0:
        last_px = float(close_arr[-1])
        last_t = int(time_arr[-1])
        open_val = shares * last_px
        open_pnl = open_val - (shares * entry_price)
        open_ret = ((last_px / entry_price) - 1.0) * 100.0 if entry_price > 0 else 0.0
        trade_pairs.append(
            {
                "entry_time": entry_time,
                "exit_time": last_t,
                "entry_price": round(entry_price, 4),
                "exit_price": round(last_px, 4),
                "quantity": round(shares, 6),
                "pnl": round(open_pnl, 2),
                "return_pct": round(open_ret, 2),
                "hold_bars": max(1, len(df) - 1 - entry_bar_idx),
                "exit_reason": "OPEN_POSITION",
                "status": "OPEN",
            }
        )

    eq_series = pd.Series([p["equity"] for p in equity_curve], dtype=float)
    bh_series = pd.Series([p["benchmark_equity"] for p in equity_curve], dtype=float)

    final_equity = float(eq_series.iloc[-1])
    bh_final_equity = float(bh_series.iloc[-1])
    total_return_pct = ((final_equity - initial_capital) / initial_capital) * 100.0
    buy_hold_return_pct = ((bh_final_equity - initial_capital) / initial_capital) * 100.0
    alpha_pct = total_return_pct - buy_hold_return_pct

    running_max = eq_series.cummax()
    drawdowns = (eq_series - running_max) / running_max * 100.0
    max_drawdown_pct = abs(float(drawdowns.min()))

    for idx_dd, dd_val in enumerate(drawdowns):
        equity_curve[idx_dd]["drawdown_pct"] = round(float(dd_val), 2)

    ann_factor = _bars_per_year(timeframe)
    returns = eq_series.pct_change().dropna()
    if len(returns) > 1 and float(returns.std(ddof=0)) > 0:
        sharpe = float((returns.mean() / returns.std(ddof=0)) * math.sqrt(ann_factor))
    else:
        sharpe = 0.0

    downside = returns[returns < 0.0]
    if len(downside) > 1 and float(downside.std(ddof=0)) > 0:
        sortino = float((returns.mean() / downside.std(ddof=0)) * math.sqrt(ann_factor))
    elif float(returns.mean()) > 0 and len(downside) == 0 and closed_trades > 0:
        sortino = min(9.99, round(sharpe * 1.4, 3)) if sharpe > 0 else 2.5
    else:
        sortino = 0.0

    elapsed_days = max(1.0, float((int(time_arr[-1]) - int(time_arr[0])) / 86400.0))
    years = max(elapsed_days / 365.25, len(df) / ann_factor)
    if final_equity > 0 and initial_capital > 0 and years > 0.05:
        cagr_pct = ((final_equity / initial_capital) ** (1.0 / years) - 1.0) * 100.0
    else:
        cagr_pct = total_return_pct

    calmar = (cagr_pct / max_drawdown_pct) if max_drawdown_pct > 0.1 else (2.0 if cagr_pct > 0 else 0.0)
    win_rate_pct = (wins / closed_trades * 100.0) if closed_trades > 0 else 0.0

    pos_rets = [r for r in trade_returns if r > 0]
    neg_rets = [r for r in trade_returns if r <= 0]
    avg_win_pct = float(np.mean(pos_rets)) if pos_rets else 0.0
    avg_loss_pct = float(np.mean(neg_rets)) if neg_rets else 0.0
    best_trade_pct = float(max(trade_returns)) if trade_returns else 0.0
    worst_trade_pct = float(min(trade_returns)) if trade_returns else 0.0
    expectancy_pct = float(np.mean(trade_returns)) if trade_returns else 0.0
    profit_factor = (gross_profit / gross_loss) if gross_loss > 0 else (9.99 if gross_profit > 0 else 0.0)
    avg_hold_bars = float(np.mean(hold_bars_list)) if hold_bars_list else 0.0
    exposure_pct = (bars_in_market / len(df) * 100.0) if len(df) > 0 else 0.0

    period_returns = _compute_period_returns(df, eq_series, bh_series)
    insights = _build_insights(
        strategy_name=strategy_name,
        total_return_pct=total_return_pct,
        buy_hold_return_pct=buy_hold_return_pct,
        alpha_pct=alpha_pct,
        max_drawdown_pct=max_drawdown_pct,
        win_rate_pct=win_rate_pct,
        profit_factor=profit_factor,
        sharpe=sharpe,
        closed_trades=closed_trades,
        sl_exits=sl_exits,
        tp_exits=tp_exits,
        total_fees_paid=total_fees_paid,
        initial_capital=initial_capital,
    )

    start_iso = datetime.fromtimestamp(int(time_arr[0]), tz=timezone.utc).strftime("%Y-%m-%d")
    end_iso = datetime.fromtimestamp(int(time_arr[-1]), tz=timezone.utc).strftime("%Y-%m-%d")

    return {
        "available": True,
        "strategy_name": strategy_name,
        "strategy_label": STRATEGY_CATALOG.get(strategy_name, {}).get("label", strategy_name),
        "strategy_summary": STRATEGY_CATALOG.get(strategy_name, {}).get("summary", ""),
        "bars_tested": len(df),
        "date_range": {"start": start_iso, "end": end_iso, "days": int(elapsed_days)},
        "initial_capital": round(initial_capital, 2),
        "final_equity": round(final_equity, 2),
        "risk_settings": {
            "stop_loss_pct": round(stop_loss_pct, 2),
            "take_profit_pct": round(take_profit_pct, 2),
            "fee_bps": round(fee_bps, 2),
            "slippage_bps": round(slippage_bps, 2),
        },
        "metrics": {
            "total_return_pct": round(total_return_pct, 2),
            "cagr_pct": round(cagr_pct, 2),
            "buy_hold_return_pct": round(buy_hold_return_pct, 2),
            "buy_hold_final_equity": round(bh_final_equity, 2),
            "alpha_pct": round(alpha_pct, 2),
            "max_drawdown_pct": round(max_drawdown_pct, 2),
            "sharpe_ratio": round(sharpe, 3),
            "sortino_ratio": round(sortino, 3),
            "calmar_ratio": round(calmar, 2),
            "profit_factor": round(profit_factor, 2),
            "win_rate_pct": round(win_rate_pct, 2),
            "expectancy_pct": round(expectancy_pct, 2),
            "avg_win_pct": round(avg_win_pct, 2),
            "avg_loss_pct": round(avg_loss_pct, 2),
            "best_trade_pct": round(best_trade_pct, 2),
            "worst_trade_pct": round(worst_trade_pct, 2),
            "avg_hold_bars": round(avg_hold_bars, 1),
            "max_consecutive_wins": max_win_streak,
            "max_consecutive_losses": max_loss_streak,
            "exposure_pct": round(exposure_pct, 1),
            "total_fees_paid": round(total_fees_paid, 2),
            "trade_count": len(trades),
            "closed_trades": closed_trades,
            "sl_exits": sl_exits,
            "tp_exits": tp_exits,
            "signal_exits": signal_exits,
        },
        "insights": insights,
        "period_returns": period_returns,
        "equity_curve": equity_curve,
        "trades": trades[-60:],
        "trade_pairs": list(reversed(trade_pairs[-60:])),
    }


def compare_backtest_strategies(
    *,
    bars: list[OHLCVBar],
    initial_capital: float = 100_000.0,
    fee_bps: float = 5.0,
    slippage_bps: float = 5.0,
    stop_loss_pct: float = 0.0,
    take_profit_pct: float = 0.0,
    timeframe: str = "1d",
) -> dict:
    """Run all cataloged strategies over the identical bars and rank them side-by-side."""
    leaderboard: list[dict] = []
    full_results: dict[str, dict] = {}

    for strat_id in STRATEGY_CATALOG:
        res = run_backtest(
            bars=bars,
            strategy_name=strat_id,
            initial_capital=initial_capital,
            fee_bps=fee_bps,
            slippage_bps=slippage_bps,
            stop_loss_pct=stop_loss_pct,
            take_profit_pct=take_profit_pct,
            timeframe=timeframe,
        )
        if not res.get("available"):
            continue
        m = res["metrics"]
        composite_score = (
            m["total_return_pct"]
            + m["sharpe_ratio"] * 8.0
            + min(m["profit_factor"], 4.0) * 6.0
            - m["max_drawdown_pct"] * 0.75
            - (15.0 if m["closed_trades"] == 0 else 0.0)
        )
        full_results[strat_id] = res
        leaderboard.append(
            {
                "strategy_name": strat_id,
                "strategy_label": STRATEGY_CATALOG[strat_id]["label"],
                "strategy_style": STRATEGY_CATALOG[strat_id]["style"],
                "total_return_pct": m["total_return_pct"],
                "alpha_pct": m["alpha_pct"],
                "buy_hold_return_pct": m["buy_hold_return_pct"],
                "win_rate_pct": m["win_rate_pct"],
                "profit_factor": m["profit_factor"],
                "max_drawdown_pct": m["max_drawdown_pct"],
                "sharpe_ratio": m["sharpe_ratio"],
                "closed_trades": m["closed_trades"],
                "verdict_badge": res["insights"]["verdict_badge"],
                "composite_score": round(composite_score, 2),
            }
        )

    if not leaderboard:
        return {"available": False, "error_detail": "Insufficient bars to compare strategies"}

    leaderboard.sort(key=lambda r: r["composite_score"], reverse=True)
    best_id = leaderboard[0]["strategy_name"]
    best_result = full_results[best_id]

    return {
        **best_result,
        "best_strategy": best_id,
        "leaderboard": leaderboard,
    }
