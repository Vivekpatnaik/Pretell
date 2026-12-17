"""Multi-timeframe confluence, pre-trade checklist, market mood, historical proof & held-stock exit advisor."""

from __future__ import annotations

import asyncio
from datetime import datetime, timezone
import time

from app.adapters.ai.advisory import compute_weighted_verdict
from app.adapters.market_data.router import market_data_router
from app.domain.catalog import get_instrument_by_symbol
from app.domain.market_hours import get_market_session_status
from app.domain.models import DataStatus, Instrument, OHLCVBar
from app.engines.backtester import run_backtest
from app.engines.indicators import compute_indicators
from app.engines.ml_predictor import train_and_predict_intraday

_MOOD_CACHE: dict[str, tuple[float, dict]] = {}
_MOOD_TTL_SEC = 15.0
_ST_PULSE_CACHE: dict[str, tuple[float, dict]] = {}
_MTF_CACHE: dict[str, tuple[float, dict]] = {}
_PULSE_TTL_SEC = 20.0

_COUNTRY_BENCHMARK: dict[str, str] = {
    "IN": "NSE:NIFTY50",
    "US": "NYSE:SPY",
    "CRYPTO": "CRYPTO:BTCUSDT",
    "ALL": "NYSE:SPY",
    "MACRO": "NYSE:SPY",
}


async def compute_short_term_pulse(
    instrument: Instrument, force_refresh: bool = False
) -> dict:
    """Real-time Short-Term (5m + 15m + 1h) Bullish vs Bearish analysis using live exchange bars."""
    cache_key = instrument.canonical_symbol.upper()
    now_mono = time.monotonic()
    if not force_refresh:
        cached = _ST_PULSE_CACHE.get(cache_key)
        if cached and (now_mono - cached[0]) < _PULSE_TTL_SEC:
            return cached[1]

    tf_specs = [
        ("5m", "5m Scalp", 0.25),
        ("15m", "15m Intraday", 0.45),
        ("1h", "1h Short-Term", 0.30),
    ]

    async def _eval_st_tf(
        tf: str, label: str, weight: float
    ) -> tuple[dict | None, str | None, bool, int, list[OHLCVBar] | None]:
        try:
            lim = 180
            series = (
                await market_data_router.get_ohlcv(instrument, timeframe=tf, limit=lim, force_refresh=True)
                if force_refresh
                else await market_data_router.get_ohlcv(instrument, timeframe=tf, limit=lim)
            )
            if series.status not in (DataStatus.OK, DataStatus.DELAYED) or len(series.bars) < 20:
                return None, series.error_detail, False, 0, None
            ind = await asyncio.to_thread(compute_indicators, series.bars)
            if not ind.get("available"):
                return None, "Insufficient bars for indicators", False, 0, None
            snap = ind.get("snapshot") or {}
            v = compute_weighted_verdict(
                indicators_snapshot=snap,
                scoreboard=ind.get("scoreboard", []),
                news_summary={"sentiment_score": 0.0},
            )
            last_bar = series.bars[-1]
            prev_bar = series.bars[-2] if len(series.bars) >= 2 else last_bar
            bar_chg_pct = (
                ((last_bar.close - prev_bar.close) / prev_bar.close * 100.0)
                if prev_bar.close > 0
                else 0.0
            )
            return (
                {
                    "timeframe": tf,
                    "label": label,
                    "weight": weight,
                    "stance": v["stance"].value,
                    "verdict_label": v["verdict_label"],
                    "score": int(v["confluence_score"]),
                    "last_close": snap.get("last_close"),
                    "ema9": snap.get("ema9"),
                    "ema20": snap.get("ema20"),
                    "vwap": snap.get("vwap"),
                    "rsi14": snap.get("rsi14"),
                    "macd_hist": snap.get("macd_hist"),
                    "supertrend_dir": snap.get("supertrend_dir"),
                    "trend_regime": snap.get("trend_regime", "Sideways"),
                    "bar_change_pct": round(bar_chg_pct, 3),
                    "bar_time": int(last_bar.time),
                    "source": series.source,
                    "is_delayed": series.is_delayed,
                },
                None,
                series.is_delayed,
                int(last_bar.time),
                list(series.bars) if tf == "15m" else None,
            )
        except Exception as exc:
            return None, str(exc), False, 0, None

    quote_coro = (
        market_data_router.get_quote(instrument, force_refresh=True)
        if force_refresh
        else market_data_router.get_quote(instrument)
    )
    quote, sess_res, *tf_results = await asyncio.gather(
        quote_coro,
        asyncio.to_thread(get_market_session_status, instrument),
        *(_eval_st_tf(tf, lbl, w) for tf, lbl, w in tf_specs),
    )

    bars_15m = next((r[4] for r in tf_results if r[4] is not None), [])

    rows = [r[0] for r in tf_results if r[0] is not None]
    errors = [r[1] for r in tf_results if r[1]]
    if not rows:
        return {
            "available": False,
            "canonical_symbol": instrument.canonical_symbol,
            "bias": "UNAVAILABLE",
            "verdict_badge": "SHORT-TERM UNAVAILABLE",
            "composite_score": 0,
            "price": quote.price if quote.status in (DataStatus.OK, DataStatus.DELAYED) else None,
            "change_pct": quote.change_pct if quote.status in (DataStatus.OK, DataStatus.DELAYED) else None,
            "currency": quote.currency or instrument.currency,
            "data_source": quote.source,
            "is_delayed": quote.is_delayed,
            "market_session": sess_res,
            "timeframes": [],
            "reasons": [],
            "error_detail": "; ".join(errors[:2]) if errors else "Real intraday 5m/15m/1h bars temporarily unavailable",
            "evaluated_at": datetime.now(timezone.utc).isoformat(),
        }

    total_w = sum(float(r["weight"]) for r in rows)
    weighted_score = sum(float(r["score"]) * float(r["weight"]) for r in rows) / max(total_w, 1e-6)
    comp_score = int(round(max(-100.0, min(100.0, weighted_score))))

    row_15m = next((r for r in rows if r["timeframe"] == "15m"), rows[0])
    row_5m = next((r for r in rows if r["timeframe"] == "5m"), None)
    live_px = (
        float(quote.price)
        if quote.status in (DataStatus.OK, DataStatus.DELAYED) and quote.price is not None
        else float(row_15m["last_close"] or 0.0)
    )
    vwap_15m = row_15m.get("vwap")
    ema9_15m = row_15m.get("ema9")
    ema20_15m = row_15m.get("ema20")
    rsi14_15m = row_15m.get("rsi14")
    st_dir_15m = row_15m.get("supertrend_dir")

    # VWAP + EMA9/EMA20 real price-action adjustment
    vwap_status = "UNAVAILABLE"
    if vwap_15m and live_px > 0:
        if live_px > float(vwap_15m) * 1.0005:
            vwap_status = "ABOVE VWAP"
            comp_score = min(100, comp_score + 6)
        elif live_px < float(vwap_15m) * 0.9995:
            vwap_status = "BELOW VWAP"
            comp_score = max(-100, comp_score - 6)
        else:
            vwap_status = "NEAR VWAP"

    if comp_score >= 35:
        bias = "BULLISH"
        verdict_badge = "STRONG SHORT-TERM BULLISH"
    elif comp_score >= 12:
        bias = "BULLISH"
        verdict_badge = "SHORT-TERM BULLISH"
    elif comp_score <= -35:
        bias = "BEARISH"
        verdict_badge = "STRONG SHORT-TERM BEARISH"
    elif comp_score <= -12:
        bias = "BEARISH"
        verdict_badge = "SHORT-TERM BEARISH"
    else:
        bias = "SIDEWAYS"
        verdict_badge = "SHORT-TERM SIDEWAYS"

    reasons: list[str] = []
    if vwap_15m and live_px > 0:
        rel = "upar (Buyers control)" if live_px >= float(vwap_15m) else "niche (Sellers pressure)"
        reasons.append(f"Live Price ({live_px:.2f}) 15m VWAP ({float(vwap_15m):.2f}) ke {rel}")
    if ema9_15m and ema20_15m:
        cross = "Bullish EMA9 > EMA20" if float(ema9_15m) >= float(ema20_15m) else "Bearish EMA9 < EMA20"
        reasons.append(f"15m Momentum: {cross} ({float(ema9_15m):.2f} vs {float(ema20_15m):.2f})")
    if rsi14_15m is not None:
        r_val = float(rsi14_15m)
        r_tag = "Bullish Zone" if r_val >= 55 else ("Bearish Zone" if r_val <= 45 else "Neutral Zone")
        reasons.append(f"15m RSI(14): {r_val:.1f} ({r_tag})")
    if row_5m is not None:
        reasons.append(f"5m Fast Pulse: {row_5m['verdict_label']} (Score {row_5m['score']:+d})")
    if st_dir_15m is not None:
        reasons.append(f"15m Supertrend: {'UPTREND (Green)' if int(st_dir_15m) > 0 else 'DOWNTREND (Red)'}")

    latest_ts = max(int(r["bar_time"]) for r in rows)
    latest_bar_iso = datetime.fromtimestamp(latest_ts, tz=timezone.utc).isoformat()
    any_delayed = any(bool(r["is_delayed"]) for r in rows)
    data_src = quote.source if (quote.status in (DataStatus.OK, DataStatus.DELAYED) and quote.source != "router") else rows[0]["source"]
    live_prediction = await asyncio.to_thread(
        train_and_predict_intraday, bars_15m, live_price=live_px if live_px > 0 else None
    )

    out_pulse = {
        "available": True,
        "canonical_symbol": instrument.canonical_symbol,
        "bias": bias,
        "verdict_badge": verdict_badge,
        "composite_score": comp_score,
        "price": round(live_px, 4) if live_px > 0 else None,
        "change_pct": quote.change_pct if quote.status in (DataStatus.OK, DataStatus.DELAYED) else row_15m.get("bar_change_pct"),
        "currency": quote.currency or instrument.currency,
        "vwap_15m": vwap_15m,
        "vwap_status": vwap_status,
        "ema9_15m": ema9_15m,
        "ema20_15m": ema20_15m,
        "rsi14_15m": rsi14_15m,
        "supertrend_dir_15m": st_dir_15m,
        "data_source": data_src,
        "is_delayed": any_delayed,
        "latest_bar_iso": latest_bar_iso,
        "market_session": sess_res,
        "live_prediction": live_prediction,
        "timeframes": [
            {k: v for k, v in r.items() if k not in ("weight", "bar_time", "source", "is_delayed")}
            for r in rows
        ],
        "reasons": reasons,
        "evaluated_at": datetime.now(timezone.utc).isoformat(),
    }
    _ST_PULSE_CACHE[cache_key] = (time.monotonic(), out_pulse)
    return out_pulse


async def get_market_mood(country: str = "IN", force_refresh: bool = False) -> dict:
    """Assess overall benchmark index mood (Daily + Live Short-Term 5m/15m/1h Bull vs Bear)."""
    cc = (country or "IN").upper().strip()
    now = time.monotonic()
    cached = _MOOD_CACHE.get(cc)
    if not force_refresh and cached and (now - cached[0]) < _MOOD_TTL_SEC:
        return cached[1]

    bench_sym = _COUNTRY_BENCHMARK.get(cc, "NYSE:SPY")
    inst = get_instrument_by_symbol(bench_sym) or get_instrument_by_symbol("NYSE:SPY")
    if inst is None:
        return {"available": False, "mood": "NEUTRAL", "label": "Index Neutral", "symbol": bench_sym}

    try:
        quote_m = (
            market_data_router.get_quote(inst, force_refresh=True)
            if force_refresh
            else market_data_router.get_quote(inst)
        )
        ohlcv_m = (
            market_data_router.get_ohlcv(inst, timeframe="1d", limit=80, force_refresh=True)
            if force_refresh
            else market_data_router.get_ohlcv(inst, timeframe="1d", limit=80)
        )
        quote, series, short_term = await asyncio.gather(
            quote_m,
            ohlcv_m,
            compute_short_term_pulse(inst, force_refresh=force_refresh),
        )
        ind = compute_indicators(series.bars) if series.bars and len(series.bars) >= 25 else {}
        snap = ind.get("snapshot") or {}
        last_close = quote.price or snap.get("last_close")
        ema20 = snap.get("ema20")
        ema50 = snap.get("ema50")
        chg = quote.change_pct

        score = 0
        if last_close and ema20 and last_close > ema20:
            score += 1
        elif last_close and ema20 and last_close < ema20:
            score -= 1
        if ema20 and ema50 and ema20 > ema50:
            score += 1
        elif ema20 and ema50 and ema20 < ema50:
            score -= 1
        if chg is not None and chg > 0.25:
            score += 1
        elif chg is not None and chg < -0.25:
            score -= 1

        st_bias = short_term.get("bias") if short_term.get("available") else "UNAVAILABLE"
        st_score = int(short_term.get("composite_score") or 0)

        if score >= 2:
            mood = "RISK_ON"
            label = "Market Tailwind (Risk-ON)"
            guidance = "Benchmark index uptrend mein hai — BUY setups ko strong market support mil raha hai."
        elif score <= -1:
            mood = "RISK_OFF"
            label = "Market Caution (Risk-OFF)"
            guidance = "Benchmark index weak/bearish hai — badi position avoid karein aur strict Stop Loss rakhein."
        else:
            mood = "NEUTRAL"
            label = "Market Sideways (Selective)"
            guidance = "Index mixed hai — sirf high-conviction aligned setups mein chhoti quantity lein."

        if st_bias in ("BULLISH", "BEARISH"):
            guidance = f"Short-Term (5m/15m/1h): {short_term['verdict_badge']} ({st_score:+d}). {guidance}"

        payload = {
            "available": True,
            "country": cc,
            "symbol": inst.canonical_symbol,
            "name": inst.name,
            "price": last_close,
            "currency": quote.currency or inst.currency,
            "change_pct": chg,
            "mood": mood,
            "label": label,
            "guidance": guidance,
            "short_term": short_term,
        }
        _MOOD_CACHE[cc] = (now, payload)
        return payload
    except Exception:
        return {"available": False, "mood": "NEUTRAL", "label": "Index Unavailable", "symbol": bench_sym}


async def compute_mtf_confluence(instrument: Instrument) -> dict:
    """Evaluate 5m, 15m, 1h, 1d, and 1wk simultaneously for Multi-Timeframe Alignment."""
    cache_key = instrument.canonical_symbol.upper()
    now_mono = time.monotonic()
    cached = _MTF_CACHE.get(cache_key)
    if cached and (now_mono - cached[0]) < _PULSE_TTL_SEC:
        return cached[1]

    tfs = [
        ("5m", "5m Short-Term"),
        ("15m", "15m Intraday"),
        ("1h", "1h Hourly"),
        ("1d", "1D Daily"),
        ("1wk", "1W Weekly"),
    ]

    async def eval_tf(tf: str, label: str) -> dict | None:
        try:
            series = await market_data_router.get_ohlcv(instrument, timeframe=tf, limit=180)
            if series.status not in (DataStatus.OK, DataStatus.DELAYED) or len(series.bars) < 25:
                return None
            ind = await asyncio.to_thread(compute_indicators, series.bars)
            if not ind.get("available"):
                return None
            v = compute_weighted_verdict(
                indicators_snapshot=ind.get("snapshot", {}),
                scoreboard=ind.get("scoreboard", []),
                news_summary={"sentiment_score": 0.0},
            )
            return {
                "timeframe": tf,
                "label": label,
                "verdict_label": v["verdict_label"],
                "stance": v["stance"].value,
                "score": v["confluence_score"],
                "trend_regime": (ind.get("snapshot") or {}).get("trend_regime", "Sideways"),
            }
        except Exception:
            return None

    results = await asyncio.gather(*(eval_tf(tf, lbl) for tf, lbl in tfs))
    rows = [r for r in results if r is not None]
    buy_cnt = sum(1 for r in rows if r["stance"] == "BUY")
    sell_cnt = sum(1 for r in rows if r["stance"] == "SELL")
    total = len(rows)

    if total == 0:
        summary = "Multi-timeframe bars unavailable"
        aligned_dir = "HOLD"
    elif buy_cnt >= max(3, total):
        summary = f"{buy_cnt}/{total} Timeframes BULLISH Aligned"
        aligned_dir = "BUY"
    elif sell_cnt >= max(3, total):
        summary = f"{sell_cnt}/{total} Timeframes BEARISH Aligned"
        aligned_dir = "SELL"
    elif buy_cnt > sell_cnt and buy_cnt >= 2:
        summary = f"{buy_cnt}/{total} Timeframes Bullish (Partial Alignment)"
        aligned_dir = "BUY"
    elif sell_cnt > buy_cnt and sell_cnt >= 2:
        summary = f"{sell_cnt}/{total} Timeframes Bearish (Partial Alignment)"
        aligned_dir = "SELL"
    else:
        summary = f"Mixed Timeframes ({buy_cnt} Buy / {sell_cnt} Sell of {total})"
        aligned_dir = "HOLD"

    mtf_out = {
        "timeframes": rows,
        "buy_count": buy_cnt,
        "sell_count": sell_cnt,
        "total_checked": total,
        "aligned_direction": aligned_dir,
        "alignment_summary": summary,
    }
    if total > 0:
        _MTF_CACHE[cache_key] = (time.monotonic(), mtf_out)
    return mtf_out


def build_pre_trade_checklist(
    *,
    indicators_snapshot: dict,
    stance: str,
    entry_price: float | None,
    stop_loss: float | None,
    take_profit: float | None,
    mtf_confluence: dict | None,
    market_mood: dict | None,
) -> dict:
    """Build an easy-to-read pass/warn/fail pre-trade decision checklist."""
    snap = indicators_snapshot or {}
    last_close = snap.get("last_close") or entry_price
    ema20 = snap.get("ema20")
    ema50 = snap.get("ema50")
    rsi = snap.get("rsi14")
    vol_ratio = snap.get("volume_ratio_20")
    obv_rising = snap.get("obv_rising")
    chop = snap.get("chop14")

    items: list[dict] = []

    # 1. Trend Alignment
    if last_close and ema20 and ema50:
        bull_trend = last_close > ema20 > ema50
        bear_trend = last_close < ema20 < ema50
        if (stance == "BUY" and bull_trend) or (stance == "SELL" and bear_trend):
            items.append({
                "id": "trend",
                "status": "pass",
                "title": "Trend Confirmed",
                "detail": f"Price ({last_close:.2f}) cleanly aligned with EMA20 & EMA50.",
            })
        elif stance == "HOLD":
            items.append({
                "id": "trend",
                "status": "warn",
                "title": "Trend Consolidating",
                "detail": "Moving averages mixed hain — clear breakout ka wait karein.",
            })
        else:
            items.append({
                "id": "trend",
                "status": "fail",
                "title": "Counter-Trend Risk",
                "detail": "Price aur EMA20/EMA50 opposite direction mein hain.",
            })

    # 2. RSI & Momentum Balance
    if rsi is not None:
        if stance == "BUY" and 45 <= rsi <= 70:
            items.append({
                "id": "rsi",
                "status": "pass",
                "title": "Healthy Buying Momentum",
                "detail": f"RSI ({rsi:.1f}) sweet spot (45–70) mein hai — overbought trap nahi.",
            })
        elif stance == "BUY" and rsi > 72:
            items.append({
                "id": "rsi",
                "status": "warn",
                "title": "Overbought Caution",
                "detail": f"RSI ({rsi:.1f}) > 72 — turant jump na karein, chhote dip par entry sochein.",
            })
        elif stance == "SELL" and 30 <= rsi <= 52:
            items.append({
                "id": "rsi",
                "status": "pass",
                "title": "Bearish Momentum Active",
                "detail": f"RSI ({rsi:.1f}) selling pressure confirm kar raha hai.",
            })
        elif rsi < 30:
            items.append({
                "id": "rsi",
                "status": "warn",
                "title": "Oversold Zone",
                "detail": f"RSI ({rsi:.1f}) < 30 — bounce/short-covering risk high hai.",
            })
        else:
            items.append({
                "id": "rsi",
                "status": "warn",
                "title": "Neutral Momentum",
                "detail": f"RSI ({rsi:.1f}) sideways range mein hai.",
            })

    # 3. Volume Support
    if vol_ratio is not None:
        if vol_ratio >= 1.15 or obv_rising:
            items.append({
                "id": "volume",
                "status": "pass",
                "title": "Volume Support Present",
                "detail": f"Volume avg se {vol_ratio:.2f}x hai — real participation dikh raha hai.",
            })
        else:
            items.append({
                "id": "volume",
                "status": "warn",
                "title": "Low Volume Conviction",
                "detail": f"Volume sirf {vol_ratio:.2f}x hai — fake breakout avoid karne ke liye volume badhne dein.",
            })

    # 4. Choppiness Noise Filter
    if chop is not None:
        if chop < 50:
            items.append({
                "id": "chop",
                "status": "pass",
                "title": "Clean Directional Market",
                "detail": f"Choppiness ({chop:.1f}) < 50 — smooth trending phase.",
            })
        elif chop <= 61.8:
            items.append({
                "id": "chop",
                "status": "warn",
                "title": "Moderate Range Noise",
                "detail": f"Choppiness ({chop:.1f}) — stop-loss hit hone se bachne ke liye qty chhoti rakhein.",
            })
        else:
            items.append({
                "id": "chop",
                "status": "fail",
                "title": "Choppy Sideways Trap",
                "detail": f"Choppiness ({chop:.1f}) > 61.8 — market range-bound hai, entry skip karein.",
            })

    # 5. Risk:Reward Ratio
    if entry_price and stop_loss and take_profit and abs(entry_price - stop_loss) > 0:
        rr = abs(take_profit - entry_price) / abs(entry_price - stop_loss)
        items.append({
            "id": "rr",
            "status": "pass" if rr >= 1.6 else "warn",
            "title": f"Risk:Reward Ratio {rr:.2f}x",
            "detail": (
                "Target profit Stop-Loss risk se kaafi bada hai — mathematically favourable trade."
                if rr >= 1.6
                else "Risk:Reward tight hai — limit price thoda better set karein."
            ),
        })

    # 6. Multi-Timeframe Alignment
    if mtf_confluence and mtf_confluence.get("total_checked", 0) >= 2:
        aligned = (
            (stance == "BUY" and mtf_confluence.get("buy_count", 0) >= 3)
            or (stance == "SELL" and mtf_confluence.get("sell_count", 0) >= 3)
        )
        items.append({
            "id": "mtf",
            "status": "pass" if aligned else "warn",
            "title": "Multi-Timeframe Alignment",
            "detail": mtf_confluence.get("alignment_summary", "Checking multiple timeframes"),
        })

    # 7. Market Mood
    if market_mood and market_mood.get("available"):
        m_code = market_mood.get("mood")
        if stance == "BUY" and m_code == "RISK_OFF":
            items.append({
                "id": "mood",
                "status": "fail",
                "title": "Index Headwind (Risk-OFF)",
                "detail": market_mood.get("guidance", "Overall index weak hai."),
            })
        elif stance == "BUY" and m_code == "RISK_ON":
            items.append({
                "id": "mood",
                "status": "pass",
                "title": "Index Tailwind (Risk-ON)",
                "detail": market_mood.get("guidance", "Overall market supportive hai."),
            })
        else:
            items.append({
                "id": "mood",
                "status": "warn",
                "title": market_mood.get("label", "Market Mood"),
                "detail": market_mood.get("guidance", ""),
            })

    passes = sum(1 for i in items if i["status"] == "pass")
    fails = sum(1 for i in items if i["status"] == "fail")
    total = max(len(items), 1)
    clarity = int(round(max(10, min(98, (passes / total) * 100 - fails * 10))))

    if clarity >= 70 and fails == 0 and stance in ("BUY", "SELL"):
        summary = f"High-Confidence {stance} Setup ({passes}/{len(items)} checks passed)."
    elif stance == "HOLD" or fails >= 2:
        summary = f"Patience Recommended — sirf {passes}/{len(items)} checks green hain; clear signal ka wait karein."
    else:
        summary = f"Moderate {stance} Setup ({passes}/{len(items)} checks green) — chhoti qty + strict SL use karein."

    return {
        "clarity_score": clarity,
        "passes": passes,
        "total_checks": len(items),
        "summary": summary,
        "items": items,
    }


def compute_historical_signal_proof(bars: list[OHLCVBar]) -> dict:
    """Run fast historical backtest across available bars to show real win-rate & Sharpe evidence."""
    if not bars or len(bars) < 45:
        return {"available": False, "reason": "Need at least 45 bars for historical proof"}

    proof_bars = bars[-500:] if len(bars) > 500 else bars
    best: dict | None = None
    for strat in ("ema_crossover", "rsi_mean_reversion", "bollinger_breakout"):
        res = run_backtest(bars=proof_bars, strategy_name=strat, initial_capital=100_000.0)
        if not res.get("available"):
            continue
        m = res["metrics"]
        if m.get("closed_trades", 0) < 1:
            continue
        score = float(m.get("sharpe_ratio", 0.0)) * 20.0 + float(m.get("win_rate_pct", 0.0))
        if best is None or score > best["_rank"]:
            best = {
                "_rank": score,
                "strategy": strat,
                "bars_tested": len(bars),
                "closed_trades": m["closed_trades"],
                "win_rate_pct": m["win_rate_pct"],
                "total_return_pct": m["total_return_pct"],
                "sharpe_ratio": m["sharpe_ratio"],
                "max_drawdown_pct": m["max_drawdown_pct"],
            }

    if best is None:
        return {"available": False, "reason": "No completed historical signal cycles in lookback window"}
    best.pop("_rank", None)
    best["available"] = True
    return best


async def evaluate_held_positions_advice(positions: list[dict]) -> list[dict]:
    """Advise user on whether to HOLD, TRAIL STOP-LOSS, or EXIT/SELL each held stock."""
    if not positions:
        return []

    async def advise_one(pos: dict) -> dict:
        sym = pos["canonical_symbol"]
        qty = float(pos.get("quantity") or 0.0)
        avg_entry = float(pos.get("avg_entry_price") or 0.0)
        cur_sl = pos.get("stop_loss")
        cur_px = pos.get("current_price") or avg_entry
        pnl = float(pos.get("unrealized_pnl") or 0.0)
        pnl_pct = float(pos.get("unrealized_pnl_pct") or 0.0)

        inst = get_instrument_by_symbol(sym)
        if inst is None:
            return {
                "canonical_symbol": sym,
                "recommendation": "HOLD",
                "urgency": "neutral",
                "suggested_trailing_sl": cur_sl,
                "reason": "Instrument metadata unavailable.",
            }

        series = await market_data_router.get_ohlcv(inst, timeframe="1d", limit=120)
        if series.status not in (DataStatus.OK, DataStatus.DELAYED) or len(series.bars) < 25:
            return {
                "canonical_symbol": sym,
                "recommendation": "HOLD",
                "urgency": "neutral",
                "suggested_trailing_sl": cur_sl,
                "reason": "Insufficient live bars for exit advisor.",
            }

        ind = compute_indicators(series.bars)
        snap = ind.get("snapshot") or {}
        verdict = compute_weighted_verdict(
            indicators_snapshot=snap,
            scoreboard=ind.get("scoreboard", []),
            news_summary={"sentiment_score": 0.0},
        )
        score = int(verdict["confluence_score"])
        last_px = float(cur_px or snap.get("last_close") or avg_entry)
        atr14 = float(snap.get("atr14") or (last_px * 0.02))
        chandelier = snap.get("chandelier_long")
        trail_sl = round(
            max(
                float(chandelier) if chandelier else (last_px - 1.6 * atr14),
                avg_entry * 1.002 if pnl_pct >= 2.0 else (last_px - 1.8 * atr14),
            ),
            2,
        )

        if score <= -20:
            rec = "EXIT / SELL NOW"
            urgency = "danger"
            reason = (
                f"Trend bearish ho chuka hai (Confluence {score:+d}/100). "
                f"P&L {pnl_pct:+.2f}% par position exit/book karne ka clear signal hai."
            )
        elif pnl_pct >= 3.0 and (cur_sl is None or trail_sl > float(cur_sl)):
            rec = f"TRAIL SL UP → {trail_sl}"
            urgency = "warning"
            reason = (
                f"Stock {pnl_pct:+.2f}% profit mein hai aur trend bullish ({score:+d}/100) hai — "
                f"profit lock karne ke liye Stop Loss {trail_sl} par trail karein."
            )
        elif pnl_pct <= -4.0 and score < 5:
            rec = "CUT LOSS / TIGHTEN SL"
            urgency = "danger"
            reason = f"Position {pnl_pct:.2f}% loss mein hai aur buying strength weak hai ({score:+d}/100)."
        else:
            rec = "HOLD — TREND HEALTHY"
            urgency = "default"
            reason = f"Technical trend stable/bullish ({score:+d}/100). Chandelier SL {trail_sl} ke saath hold rakhein."

        return {
            "canonical_symbol": sym,
            "quantity": qty,
            "current_price": round(last_px, 4),
            "unrealized_pnl": round(pnl, 2),
            "unrealized_pnl_pct": round(pnl_pct, 2),
            "confluence_score": score,
            "recommendation": rec,
            "urgency": urgency,
            "suggested_trailing_sl": trail_sl,
            "reason": reason,
        }

    return list(await asyncio.gather(*(advise_one(p) for p in positions if float(p.get("quantity") or 0) > 0)))
