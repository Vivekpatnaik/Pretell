"""Autonomous Multi-Strategy Quantitative Market Scanner (Probabilistic - No Guaranteed Profit)."""

from __future__ import annotations

import asyncio
import math
import time
from typing import Literal

from app.adapters.ai.advisory import compute_weighted_verdict
from app.adapters.market_data.router import market_data_router
from app.domain.catalog import DEFAULT_INSTRUMENTS, get_instruments_by_country
from app.domain.models import AnalysisHorizon, DataStatus, Instrument, TradingControls
from app.engines.fx import (
    convert_currency,
    get_currency_meta,
    get_exchange_rate,
    get_live_fx_rates,
)
from app.engines.indicators import compute_indicators
from app.engines.ml_predictor import train_and_predict_10y
from app.engines.profit_edge import build_trailing_exit_plan, evaluate_a_plus_setup

ScanStrategy = Literal[
    "all",
    "intraday_breakout",
    "swing_momentum",
    "mean_reversion",
    "long_term_trend",
    "short_breakdown",
]

_SCAN_CACHE: dict[tuple[str, str], tuple[float, dict]] = {}
_CACHE_TTL_SEC = 60.0

STRATEGY_META: dict[str, dict[str, str]] = {
    "intraday_breakout": {
        "label": "Intraday Breakout (15m)",
        "hold_window": "Same Day · Exit before close",
        "description": "15m VWAP + Supertrend + EMA9/20 + Volume Surge momentum",
    },
    "swing_momentum": {
        "label": "Swing Momentum (5–15D)",
        "hold_window": "5–15 Trading Days",
        "description": "Daily EMA20>EMA50 + MACD + Supertrend + 10Y ML alignment",
    },
    "mean_reversion": {
        "label": "Oversold Bounce",
        "hold_window": "3–10 Trading Days",
        "description": "RSI < 38 / Z-Score < -1.2 / Lower Bollinger discount zone",
    },
    "long_term_trend": {
        "label": "Long-Term Compounding",
        "hold_window": "1–6 Months",
        "description": "Price > SMA200 + Institutional Accumulation + 10Y ML uptrend",
    },
    "short_breakdown": {
        "label": "Bearish / Short Breakdown",
        "hold_window": "Intraday / F&O Hedge",
        "description": "Price < EMA20 < EMA50 + Supertrend Sell + Negative CMF",
    },
}


def _safe_rr(entry: float, sl: float, tp: float) -> float:
    risk = abs(entry - sl)
    if risk <= 1e-9:
        return 0.0
    return round(abs(tp - entry) / risk, 2)


def _calc_qty(
    entry: float,
    sl: float,
    equity: float,
    controls: TradingControls,
    lot: float,
    rate_account_to_inst: float = 1.0,
) -> float:
    if entry <= 0 or equity <= 0:
        return 0.0
    eff_equity = equity * max(rate_account_to_inst, 1e-6)
    eff_max_notional = float(controls.max_order_notional) * max(rate_account_to_inst, 1e-6)
    max_pos_val = eff_equity * (float(controls.max_position_pct) / 100.0)
    max_notional = min(eff_max_notional, max_pos_val)
    risk_budget = eff_equity * 0.015
    risk_per_unit = max(abs(entry - sl), entry * 0.015)
    qty_by_risk = risk_budget / risk_per_unit if risk_per_unit > 0 else 0.0
    qty_by_cap = max_notional / entry
    raw = min(qty_by_risk, qty_by_cap)
    step = max(float(lot or 1.0), 1.0)
    snapped = math.floor(raw / step) * step
    if snapped <= 0 and max_notional >= entry * step:
        snapped = step
    return float(int(snapped)) if abs(snapped - round(snapped)) < 1e-6 else round(snapped, 4)


def evaluate_instrument_strategies(
    *,
    inst: Instrument,
    daily_ind: dict,
    intraday_ind: dict | None,
    ml_pred: dict | None,
    account_equity: float,
    controls: TradingControls,
    requested_strategy: ScanStrategy = "all",
    account_currency: str = "INR",
    fx_snapshot: dict | None = None,
) -> list[dict]:
    """Score a single instrument across intraday and multi-horizon quantitative setups."""
    d_snap = daily_ind.get("snapshot") or {}
    d_price = d_snap.get("last_close")
    if not d_price or d_price <= 0:
        return []

    i_snap = (intraday_ind or {}).get("snapshot") or {}
    i_price = i_snap.get("last_close") or d_price
    i_atr = max(float(i_snap.get("atr14") or (i_price * 0.008)), i_price * 0.003)
    d_atr = max(float(d_snap.get("atr14") or (d_price * 0.018)), d_price * 0.006)

    daily_verdict = compute_weighted_verdict(
        indicators_snapshot=d_snap,
        scoreboard=daily_ind.get("scoreboard"),
        news_summary={"sentiment_score": 0.0},
        fundamentals_snapshot=None,
        ml_prediction=ml_pred,
    )
    ml_prob = ml_pred.get("prob_up_pct") if (ml_pred and ml_pred.get("available")) else None
    ml_ret = ml_pred.get("expected_return_pct") if (ml_pred and ml_pred.get("available")) else None
    ml_acc = ml_pred.get("oos_accuracy_pct") if (ml_pred and ml_pred.get("available")) else None

    curr_meta = get_currency_meta(inst.currency)
    rate_acct_to_inst = get_exchange_rate(account_currency, inst.currency, fx_snapshot) or 1.0
    rate_inst_to_acct = get_exchange_rate(inst.currency, account_currency, fx_snapshot)

    def _enrich_fx(opp: dict) -> dict:
        entry_val = float(opp["entry_price"])
        opp["currency_symbol"] = curr_meta["symbol"]
        opp["account_currency"] = account_currency
        opp["fx_rate_to_account"] = rate_inst_to_acct
        opp["entry_price_account"] = convert_currency(
            entry_val, inst.currency, account_currency, fx_snapshot
        )
        return opp

    opportunities: list[dict] = []

    def want(name: str) -> bool:
        return requested_strategy in ("all", name)

    # 1. INTRADAY MOMENTUM & VWAP BREAKOUT (uses 15m bars when available, else daily fallback)
    if want("intraday_breakout") and i_snap:
        score = 50.0
        reasons: list[str] = []
        ema9 = i_snap.get("ema9")
        ema20 = i_snap.get("ema20")
        vwap = i_snap.get("vwap")
        st_dir = i_snap.get("supertrend_dir")
        rsi = i_snap.get("rsi14")
        vol_ratio = i_snap.get("volume_ratio_20")
        adx = i_snap.get("adx14")
        chop = i_snap.get("chop14")

        if vwap and i_price > vwap:
            score += 12
            reasons.append(f"15m Price ({i_price:.2f}) > VWAP ({vwap:.2f}) — buyers in control.")
        elif vwap:
            score -= 10
        if st_dir == 1:
            score += 11
            reasons.append("15m Supertrend active BUY signal.")
        elif st_dir == -1:
            score -= 12
        if ema9 and ema20 and ema9 > ema20:
            score += 8
            reasons.append("Fast EMA9 crossed above EMA20.")
        if rsi is not None and 50 <= rsi <= 72:
            score += 8
            reasons.append(f"Healthy intraday RSI ({rsi:.1f}) without extreme overbought.")
        elif rsi is not None and rsi > 76:
            score -= 8
        if vol_ratio is not None and vol_ratio >= 1.2:
            score += 7
            reasons.append(f"Volume surge {vol_ratio:.1f}x above 20-bar avg.")
        if adx is not None and adx >= 20:
            score += 5
        if chop is not None and chop > 62:
            score -= 10

        entry = round(float(i_price), 4)
        sl = round(max(entry - 1.5 * i_atr, entry * 0.96), 4)
        tp = round(entry + 2.6 * i_atr, 4)
        if score >= 58:
            opportunities.append(
                {
                    "canonical_symbol": inst.canonical_symbol,
                    "name": inst.name,
                    "exchange": inst.exchange,
                    "currency": inst.currency,
                    "strategy": "intraday_breakout",
                    "strategy_label": STRATEGY_META["intraday_breakout"]["label"],
                    "action": "BUY",
                    "score": int(round(min(95, max(0, score)))),
                    "entry_price": entry,
                    "stop_loss": sl,
                    "target_price": tp,
                    "risk_reward": _safe_rr(entry, sl, tp),
                    "suggested_qty": _calc_qty(entry, sl, account_equity, controls, inst.lot_size, rate_acct_to_inst),
                    "hold_window": STRATEGY_META["intraday_breakout"]["hold_window"],
                    "ml_prob_up_pct": ml_prob,
                    "ml_expected_return_pct": ml_ret,
                    "ml_oos_accuracy_pct": ml_acc,
                    "confluence_score": daily_verdict["confluence_score"],
                    "reasons": reasons[:3] or ["Positive 15m intraday momentum structure."],
                }
            )

    # 2. SWING MOMENTUM (2-15 Trading Days)
    if want("swing_momentum"):
        score = 50.0 + max(-20, min(25, daily_verdict["confluence_score"] * 0.35))
        reasons = []
        ema20 = d_snap.get("ema20")
        ema50 = d_snap.get("ema50")
        st_dir = d_snap.get("supertrend_dir")
        macd_hist = d_snap.get("macd_hist")
        rsi = d_snap.get("rsi14")

        if ema20 and ema50 and d_price > ema20 > ema50:
            score += 10
            reasons.append("Daily uptrend: Price > EMA20 > EMA50.")
        if st_dir == 1:
            score += 8
            reasons.append("Daily Supertrend bullish.")
        if macd_hist is not None and macd_hist > 0:
            score += 6
            reasons.append("Positive MACD momentum expansion.")
        if rsi is not None and 48 <= rsi <= 68:
            score += 5
        if ml_prob is not None and ml_prob >= 55:
            score += 8
            reasons.append(f"10Y historical ML probability {ml_prob:.1f}% upward.")

        entry = round(float(d_price), 4)
        sl = round(max(entry - 1.8 * d_atr, entry * 0.90), 4)
        tp = round(entry + 3.2 * d_atr, 4)
        if score >= 58 and (ema20 and ema50 and ema20 >= ema50 or st_dir == 1):
            opportunities.append(
                {
                    "canonical_symbol": inst.canonical_symbol,
                    "name": inst.name,
                    "exchange": inst.exchange,
                    "currency": inst.currency,
                    "strategy": "swing_momentum",
                    "strategy_label": STRATEGY_META["swing_momentum"]["label"],
                    "action": "BUY",
                    "score": int(round(min(95, max(0, score)))),
                    "entry_price": entry,
                    "stop_loss": sl,
                    "target_price": tp,
                    "risk_reward": _safe_rr(entry, sl, tp),
                    "suggested_qty": _calc_qty(entry, sl, account_equity, controls, inst.lot_size, rate_acct_to_inst),
                    "hold_window": STRATEGY_META["swing_momentum"]["hold_window"],
                    "ml_prob_up_pct": ml_prob,
                    "ml_expected_return_pct": ml_ret,
                    "ml_oos_accuracy_pct": ml_acc,
                    "confluence_score": daily_verdict["confluence_score"],
                    "reasons": reasons[:3] or ["Multi-factor daily swing trend alignment."],
                }
            )

    # 3. OVERSOLD MEAN REVERSION BOUNCE
    if want("mean_reversion"):
        rsi = d_snap.get("rsi14")
        zscore = d_snap.get("zscore20")
        bb_lower = d_snap.get("bb_lower")
        bb_mid = d_snap.get("bb_mid")
        score = 45.0
        reasons = []
        if rsi is not None and rsi <= 38:
            score += min(22, (42 - rsi) * 1.4)
            reasons.append(f"RSI ({rsi:.1f}) in oversold discount zone.")
        if zscore is not None and zscore <= -1.1:
            score += min(16, abs(zscore) * 7.0)
            reasons.append(f"Z-Score ({zscore:.2f}σ) stretched below mean.")
        if bb_lower and d_price <= bb_lower * 1.02:
            score += 10
            reasons.append("Trading near Lower Bollinger Band support.")
        if ml_prob is not None and ml_prob >= 52:
            score += 8
            reasons.append(f"10Y ML bounce probability {ml_prob:.1f}%.")

        entry = round(float(d_price), 4)
        sl = round(max(entry - 1.5 * d_atr, entry * 0.91), 4)
        mean_target = float(bb_mid) if (bb_mid and bb_mid > entry * 1.015) else entry + 2.4 * d_atr
        tp = round(mean_target, 4)
        if score >= 58 and reasons:
            opportunities.append(
                {
                    "canonical_symbol": inst.canonical_symbol,
                    "name": inst.name,
                    "exchange": inst.exchange,
                    "currency": inst.currency,
                    "strategy": "mean_reversion",
                    "strategy_label": STRATEGY_META["mean_reversion"]["label"],
                    "action": "BUY",
                    "score": int(round(min(95, max(0, score)))),
                    "entry_price": entry,
                    "stop_loss": sl,
                    "target_price": tp,
                    "risk_reward": _safe_rr(entry, sl, tp),
                    "suggested_qty": _calc_qty(entry, sl, account_equity, controls, inst.lot_size, rate_acct_to_inst),
                    "hold_window": STRATEGY_META["mean_reversion"]["hold_window"],
                    "ml_prob_up_pct": ml_prob,
                    "ml_expected_return_pct": ml_ret,
                    "ml_oos_accuracy_pct": ml_acc,
                    "confluence_score": daily_verdict["confluence_score"],
                    "reasons": reasons[:3],
                }
            )

    # 4. LONG-TERM COMPOUNDING TREND
    if want("long_term_trend"):
        sma200 = d_snap.get("sma200") or d_snap.get("ema200")
        ema50 = d_snap.get("ema50")
        obv_rising = d_snap.get("obv_rising")
        ad_rising = d_snap.get("ad_rising")
        score = 48.0
        reasons = []
        if sma200 and d_price > sma200:
            score += 14
            reasons.append(f"Above 200-DMA ({sma200:.2f}) secular uptrend.")
        if ema50 and sma200 and ema50 > sma200:
            score += 10
            reasons.append("Golden Cross regime (EMA50 > 200-DMA).")
        if obv_rising or ad_rising:
            score += 8
            reasons.append("Institutional volume accumulation rising.")
        if ml_prob is not None and ml_prob >= 55:
            score += 12
            reasons.append(f"10Y ML historical edge {ml_prob:.1f}% up ({ml_ret or 0:+.1f}% est).")

        entry = round(float(d_price), 4)
        sl = round(max(entry - 2.5 * d_atr, entry * 0.85), 4)
        tp = round(entry + 5.0 * d_atr, 4)
        if score >= 62 and (sma200 is None or d_price > sma200):
            opportunities.append(
                {
                    "canonical_symbol": inst.canonical_symbol,
                    "name": inst.name,
                    "exchange": inst.exchange,
                    "currency": inst.currency,
                    "strategy": "long_term_trend",
                    "strategy_label": STRATEGY_META["long_term_trend"]["label"],
                    "action": "BUY",
                    "score": int(round(min(95, max(0, score)))),
                    "entry_price": entry,
                    "stop_loss": sl,
                    "target_price": tp,
                    "risk_reward": _safe_rr(entry, sl, tp),
                    "suggested_qty": _calc_qty(entry, sl, account_equity, controls, inst.lot_size, rate_acct_to_inst),
                    "hold_window": STRATEGY_META["long_term_trend"]["hold_window"],
                    "ml_prob_up_pct": ml_prob,
                    "ml_expected_return_pct": ml_ret,
                    "ml_oos_accuracy_pct": ml_acc,
                    "confluence_score": daily_verdict["confluence_score"],
                    "reasons": reasons[:3] or ["Healthy long-term trend & accumulation structure."],
                }
            )

    # 5. SHORT / BEARISH BREAKDOWN SETUP
    if want("short_breakdown"):
        ema20 = d_snap.get("ema20")
        ema50 = d_snap.get("ema50")
        st_dir = d_snap.get("supertrend_dir")
        cmf = d_snap.get("cmf20")
        rsi = d_snap.get("rsi14")
        score = 45.0
        reasons = []
        if ema20 and ema50 and d_price < ema20 < ema50:
            score += 14
            reasons.append("Bearish stack: Price < EMA20 < EMA50.")
        if st_dir == -1:
            score += 12
            reasons.append("Daily Supertrend in SELL breakdown mode.")
        if cmf is not None and cmf < -0.05:
            score += 8
            reasons.append(f"Money Flow negative (CMF {cmf:.2f}) — distribution.")
        if rsi is not None and 28 <= rsi <= 45:
            score += 6
        if ml_prob is not None and ml_prob <= 45:
            score += 8
            reasons.append(f"10Y ML bearish tilt ({ml_prob:.1f}% up prob).")

        entry = round(float(d_price), 4)
        sl = round(entry + 1.6 * d_atr, 4)
        tp = round(max(entry - 2.6 * d_atr, entry * 0.80), 4)
        if score >= 62 and daily_verdict["confluence_score"] <= -15:
            opportunities.append(
                {
                    "canonical_symbol": inst.canonical_symbol,
                    "name": inst.name,
                    "exchange": inst.exchange,
                    "currency": inst.currency,
                    "strategy": "short_breakdown",
                    "strategy_label": STRATEGY_META["short_breakdown"]["label"],
                    "action": "SELL",
                    "score": int(round(min(95, max(0, score)))),
                    "entry_price": entry,
                    "stop_loss": sl,
                    "target_price": tp,
                    "risk_reward": _safe_rr(entry, sl, tp),
                    "suggested_qty": _calc_qty(entry, sl, account_equity, controls, inst.lot_size, rate_acct_to_inst),
                    "hold_window": STRATEGY_META["short_breakdown"]["hold_window"],
                    "ml_prob_up_pct": ml_prob,
                    "ml_expected_return_pct": ml_ret,
                    "ml_oos_accuracy_pct": ml_acc,
                    "confluence_score": daily_verdict["confluence_score"],
                    "reasons": reasons[:3] or ["Multi-factor bearish breakdown."],
                }
            )

    def _enrich_edge(o: dict) -> dict:
        enriched = _enrich_fx(o)
        snap = i_snap if o.get("strategy") == "intraday_breakout" and i_snap else d_snap
        grade_info = evaluate_a_plus_setup(
            stance=str(o.get("action") or "HOLD"),
            entry_price=o.get("entry_price"),
            stop_loss=o.get("stop_loss"),
            take_profit=o.get("target_price"),
            indicators_snapshot=snap,
        )
        trail_info = build_trailing_exit_plan(
            stance=str(o.get("action") or "HOLD"),
            entry_price=o.get("entry_price"),
            stop_loss=o.get("stop_loss"),
            take_profit=o.get("target_price"),
            indicators_snapshot=snap,
        )
        enriched["setup_grade"] = grade_info["grade"]
        enriched["is_a_plus"] = grade_info["is_a_plus"]
        enriched["hist_win_rate_pct"] = snap.get("hist_win_rate_pct")
        enriched["hist_profit_factor"] = snap.get("hist_profit_factor")
        enriched["squeeze_state"] = snap.get("squeeze_state")
        enriched["ut_bot_flip"] = snap.get("ut_bot_flip")
        if trail_info.get("available"):
            enriched["tp1_price"] = trail_info["tp1_price"]
            enriched["trailing_stop_price"] = trail_info["trailing_stop_price"]
        return enriched

    return [_enrich_edge(o) for o in opportunities]


async def scan_market_opportunities(
    *,
    country: str = "IN",
    strategy: ScanStrategy = "all",
    account_equity: float = 100_000.0,
    controls: TradingControls | None = None,
    max_symbols: int = 16,
    account_currency: str = "INR",
) -> dict:
    """Concurrently scan real market feeds across instruments and rank multi-strategy setups."""
    cc = (country or "IN").upper().strip()
    cache_key = (cc, strategy)
    now = time.monotonic()
    cached = _SCAN_CACHE.get(cache_key)
    if cached and (now - cached[0]) < _CACHE_TTL_SEC:
        return cached[1]

    fx_snapshot = await get_live_fx_rates()

    pool = get_instruments_by_country(cc) if cc != "ALL" else DEFAULT_INSTRUMENTS
    # Prefer tradeable equities/crypto/ETFs (skip pure index tickers for actionable buy orders unless sparse)
    candidates = [
        inst
        for inst in pool
        if not any(tag in inst.name.lower() for tag in ("index (", "benchmark index"))
    ][:max_symbols]
    if not candidates:
        candidates = pool[:max_symbols]

    ctrl = controls or TradingControls(user_id="scanner")
    sem = asyncio.Semaphore(5)

    async def analyze_one(inst: Instrument) -> list[dict]:
        async with sem:
            try:
                if strategy == "intraday_breakout":
                    intraday_s, daily_s = await asyncio.gather(
                        market_data_router.get_ohlcv(inst, timeframe="15m", limit=120),
                        market_data_router.get_ohlcv(inst, timeframe="1d", limit=120),
                    )
                    long_s = None
                elif strategy == "all":
                    intraday_s, daily_s, long_s = await asyncio.gather(
                        market_data_router.get_ohlcv(inst, timeframe="15m", limit=100),
                        market_data_router.get_ohlcv(inst, timeframe="1d", limit=220),
                        market_data_router.get_long_ohlcv(inst, period="10y", limit=1500),
                    )
                else:
                    intraday_s = None
                    daily_s, long_s = await asyncio.gather(
                        market_data_router.get_ohlcv(inst, timeframe="1d", limit=220),
                        market_data_router.get_long_ohlcv(inst, period="10y", limit=1500),
                    )

                if daily_s.status not in (DataStatus.OK, DataStatus.DELAYED) or len(daily_s.bars) < 30:
                    return []

                daily_ind = compute_indicators(daily_s.bars)
                intraday_ind = (
                    compute_indicators(intraday_s.bars)
                    if intraday_s and intraday_s.status in (DataStatus.OK, DataStatus.DELAYED) and len(intraday_s.bars) >= 25
                    else None
                )
                ml_bars = long_s.bars if (long_s and len(long_s.bars) >= 60) else daily_s.bars
                horizon = AnalysisHorizon.LONG_TERM if strategy == "long_term_trend" else AnalysisHorizon.SWING
                ml_pred = train_and_predict_10y(ml_bars, horizon) if len(ml_bars) >= 60 else None

                return evaluate_instrument_strategies(
                    inst=inst,
                    daily_ind=daily_ind,
                    intraday_ind=intraday_ind,
                    ml_pred=ml_pred,
                    account_equity=account_equity,
                    controls=ctrl,
                    requested_strategy=strategy,
                    account_currency=account_currency,
                    fx_snapshot=fx_snapshot,
                )
            except Exception:
                return []

    nested = await asyncio.gather(*(analyze_one(inst) for inst in candidates))
    all_opps: list[dict] = [opp for sub in nested for opp in sub]
    all_opps.sort(
        key=lambda x: (
            1 if x.get("is_a_plus") else 0,
            x["score"],
            x.get("hist_profit_factor") or 0.0,
            x["risk_reward"],
        ),
        reverse=True,
    )

    payload = {
        "country": cc,
        "strategy": strategy,
        "scanned_count": len(candidates),
        "opportunities_found": len(all_opps),
        "opportunities": all_opps[:18],
        "strategies": STRATEGY_META,
        "fx_rates": fx_snapshot,
        "probabilistic_disclaimer": (
            "AI scanner ranks high-probability setups using live OHLCV, 30+ indicators & 10Y ML history. "
            "No indicator or AI guarantees 100% profit; always use Stop Loss & risk sizing."
        ),
    }
    _SCAN_CACHE[cache_key] = (now, payload)
    return payload
