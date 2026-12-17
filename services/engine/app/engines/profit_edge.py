"""Real-time quantitative Profit Edge engine: A+ setup grading, 2-stage trailing exits, session timing & trade journal analytics."""

from __future__ import annotations

from datetime import datetime, timezone
from typing import Any
from zoneinfo import ZoneInfo

from app.domain.market_hours import get_market_session_status, verified_now_utc
from app.domain.models import AssetClass, Instrument, TradingControls


def evaluate_a_plus_setup(
    *,
    stance: str,
    entry_price: float | None,
    stop_loss: float | None,
    take_profit: float | None,
    indicators_snapshot: dict,
    mtf_confluence: dict | None = None,
    historical_proof: dict | None = None,
) -> dict:
    """Grade setup quality (A+ / A / B / AVOID) using real multi-factor confluence & R:R."""
    direction = (stance or "HOLD").upper()
    snap = indicators_snapshot or {}
    if direction not in ("BUY", "SELL"):
        return {
            "grade": "WAIT",
            "is_a_plus": False,
            "score_pct": 0,
            "passed_count": 0,
            "total_checks": 6,
            "rr_ratio": 0.0,
            "summary": "No directional edge yet (HOLD). Wait for A+ breakout or pullback.",
            "checks": [],
        }

    is_buy = direction == "BUY"
    adx14 = snap.get("adx14")
    chop14 = snap.get("chop14")
    sqz_state = str(snap.get("squeeze_state") or "NORMAL")
    ut_dir = snap.get("ut_bot_dir")
    ut_flip = str(snap.get("ut_bot_flip") or "")
    smc_bias = str(snap.get("smc_bias") or "RANGE")
    vol_ratio = snap.get("volume_ratio_20")
    vp_poc = snap.get("vp_poc")
    vwap = snap.get("vwap")
    last_close = snap.get("last_close") or entry_price or 0.0

    rr_ratio = 0.0
    if entry_price and stop_loss and take_profit:
        risk = abs(float(entry_price) - float(stop_loss))
        reward = abs(float(take_profit) - float(entry_price))
        if risk > 0:
            rr_ratio = round(reward / risk, 2)

    mtf = mtf_confluence or {}
    mtf_dir = str(mtf.get("aligned_direction") or "HOLD").upper()
    mtf_cnt = int(mtf.get("buy_count" if is_buy else "sell_count") or 0)
    mtf_tot = int(mtf.get("total_checked") or 0)
    mtf_pass = mtf_dir == direction and mtf_cnt >= max(3, min(5, mtf_tot))

    trend_pass = bool(
        (adx14 is not None and float(adx14) >= 20.0)
        and (chop14 is None or float(chop14) <= 55.0)
    )

    pred_pass = (
        (is_buy and (sqz_state in ("FIRED_LONG", "BULLISH_EXPANSION") or ut_dir == 1 or "BULLISH" in smc_bias))
        or (not is_buy and (sqz_state in ("FIRED_SHORT", "BEARISH_EXPANSION") or ut_dir == -1 or "BEARISH" in smc_bias))
    )

    poc_aligned = bool(
        last_close
        and (
            (is_buy and ((vp_poc and last_close >= float(vp_poc)) or (vwap and last_close >= float(vwap))))
            or (not is_buy and ((vp_poc and last_close <= float(vp_poc)) or (vwap and last_close <= float(vwap))))
        )
    )
    vol_pass = bool((vol_ratio is not None and float(vol_ratio) >= 1.1) or poc_aligned)

    rr_pass = rr_ratio >= 1.8

    proof = historical_proof or {}
    win_rate = proof.get("win_rate_pct") or snap.get("hist_win_rate_pct")
    pf = snap.get("hist_profit_factor")
    hist_pass = bool(
        (win_rate is not None and float(win_rate) >= 50.0)
        or (pf is not None and float(pf) >= 1.2)
    )

    checks = [
        {
            "label": "Multi-Timeframe Alignment",
            "passed": mtf_pass,
            "detail": f"{mtf_cnt}/{mtf_tot} TFs aligned ({mtf_dir})" if mtf_tot else "Checking TFs",
        },
        {
            "label": "Trend & Anti-Chop Filter",
            "passed": trend_pass,
            "detail": f"ADX {float(adx14):.1f} · Chop {float(chop14):.1f}" if (adx14 is not None and chop14 is not None) else "Trend check",
        },
        {
            "label": "Predictive Trigger (Squeeze/UT/SMC)",
            "passed": pred_pass,
            "detail": f"{sqz_state} · {ut_flip or 'UT'} · {smc_bias}",
        },
        {
            "label": "Volume & VWAP/POC Flow",
            "passed": vol_pass,
            "detail": f"Vol {float(vol_ratio):.2f}x" if vol_ratio is not None else ("POC aligned" if poc_aligned else "Low flow"),
        },
        {
            "label": "Risk:Reward >= 1:1.8",
            "passed": rr_pass,
            "detail": f"1:{rr_ratio:.2f} R:R",
        },
        {
            "label": "Historical Positive Expectancy",
            "passed": hist_pass,
            "detail": f"Win {float(win_rate):.1f}%" if win_rate is not None else "Insufficient cycles",
        },
    ]

    passed_count = sum(1 for c in checks if c["passed"])
    score_pct = round((passed_count / len(checks)) * 100)
    if passed_count >= 5 and rr_pass and trend_pass:
        grade = "A+"
        summary = f"High-Probability A+ {direction} Setup ({passed_count}/6 checks, 1:{rr_ratio:.2f} R:R)."
    elif passed_count >= 4:
        grade = "A"
        summary = f"Solid A-Grade {direction} Setup ({passed_count}/6 checks). Use strict SL."
    elif passed_count >= 3:
        grade = "B"
        summary = f"Moderate B-Grade {direction} Setup ({passed_count}/6 checks). Reduce position size."
    else:
        grade = "AVOID"
        summary = f"Low-Edge Setup ({passed_count}/6 checks). Better to wait for cleaner confirmation."

    return {
        "grade": grade,
        "is_a_plus": grade == "A+",
        "score_pct": score_pct,
        "passed_count": passed_count,
        "total_checks": len(checks),
        "rr_ratio": rr_ratio,
        "summary": summary,
        "checks": checks,
    }


def build_trailing_exit_plan(
    *,
    stance: str,
    entry_price: float | None,
    stop_loss: float | None,
    take_profit: float | None,
    indicators_snapshot: dict,
) -> dict:
    """Build real 2-stage exit plan: 50% at TP1 (1.5R) + Breakeven SL + Trailing Stop."""
    direction = (stance or "HOLD").upper()
    snap = indicators_snapshot or {}
    if direction not in ("BUY", "SELL") or not entry_price or not stop_loss:
        return {"available": False}

    entry = float(entry_price)
    sl = float(stop_loss)
    risk = abs(entry - sl)
    if risk <= 0:
        return {"available": False}

    is_buy = direction == "BUY"
    tp1 = round(entry + 1.5 * risk if is_buy else entry - 1.5 * risk, 4)
    tp2_default = entry + 2.5 * risk if is_buy else entry - 2.5 * risk
    tp2 = round(float(take_profit) if take_profit else tp2_default, 4)
    if is_buy and tp2 <= tp1:
        tp2 = round(entry + 2.5 * risk, 4)
    elif not is_buy and tp2 >= tp1:
        tp2 = round(entry - 2.5 * risk, 4)

    ut_stop = snap.get("ut_bot_stop")
    st_stop = snap.get("supertrend")
    ch_stop = snap.get("chandelier_long" if is_buy else "chandelier_short")
    trail_ref = ut_stop or st_stop or ch_stop or sl

    return {
        "available": True,
        "stance": direction,
        "entry": round(entry, 4),
        "initial_sl": round(sl, 4),
        "tp1_price": tp1,
        "tp1_qty_pct": 50,
        "breakeven_sl_after_tp1": round(entry, 4),
        "tp2_price": tp2,
        "tp2_qty_pct": 50,
        "trailing_stop_price": round(float(trail_ref), 4),
        "trailing_indicator": "UT Bot (1.5x ATR)" if ut_stop else ("Supertrend" if st_stop else "Chandelier Exit"),
        "risk_per_unit": round(risk, 4),
        "rr_tp2": round(abs(tp2 - entry) / risk, 2),
    }


def evaluate_session_edge(instrument: Instrument) -> dict:
    """Real-time intraday session quality window based on verified exchange time."""
    now_utc, clock_src = verified_now_utc()
    sess = get_market_session_status(instrument, now_utc)
    if instrument.asset_class == AssetClass.CRYPTO:
        utc_hr = now_utc.hour
        in_peak = 13 <= utc_hr <= 17
        return {
            "window": "HIGH_LIQUIDITY" if in_peak else "CRYPTO_24_7",
            "label": "London/NY Overlap (Peak Volume)" if in_peak else "24/7 Active Crypto Session",
            "quality": "HIGH" if in_peak else "NORMAL",
            "guidance": "Tight spreads and strong breakout follow-through." if in_peak else "Watch 15m volume before chasing breakouts.",
            "is_open": True,
            "clock_source": clock_src,
        }

    if not sess.get("is_open"):
        return {
            "window": "MARKET_CLOSED",
            "label": f"{sess.get('exchange_label', instrument.exchange)} Closed",
            "quality": "SWING_PREP",
            "guidance": "Market closed — ideal for Daily/Weekly swing prep and limit order planning.",
            "is_open": False,
            "clock_source": clock_src,
        }

    country = str((instrument.metadata or {}).get("country") or "IN").upper()
    if country == "IN":
        local_dt = now_utc.astimezone(ZoneInfo("Asia/Kolkata"))
        mins = local_dt.hour * 60 + local_dt.minute
        if mins < 9 * 60 + 30:
            win, lbl, qual, guide = (
                "OPENING_NOISE",
                "09:15–09:29 IST · Opening Volatility",
                "CAUTION",
                "Opening gap noise — wait until 09:30 IST for cleaner 5m/15m structure.",
            )
        elif mins <= 11 * 60 + 30:
            win, lbl, qual, guide = (
                "PRIME_MORNING",
                "09:30–11:30 IST · Prime Momentum Window",
                "HIGH",
                "Highest intraday trend follow-through window on NSE/BSE.",
            )
        elif mins <= 13 * 60 + 44:
            win, lbl, qual, guide = (
                "MIDDAY_CHOP",
                "11:31–13:44 IST · Midday Consolidation",
                "LOW",
                "Midday range-bound zone — trade A+ setups only or reduce size.",
            )
        elif mins <= 15 * 60 + 15:
            win, lbl, qual, guide = (
                "POWER_HOUR",
                "13:45–15:15 IST · Institutional Power Hour",
                "HIGH",
                "European open & institutional closing flow drives clean directional moves.",
            )
        else:
            win, lbl, qual, guide = (
                "CLOSING_SQUARE_OFF",
                "15:16–15:30 IST · Closing Square-Off",
                "CAUTION",
                "Avoid fresh intraday entries; focus on exiting open MIS positions.",
            )
    else:
        local_dt = now_utc.astimezone(ZoneInfo("America/New_York"))
        mins = local_dt.hour * 60 + local_dt.minute
        if mins < 9 * 60 + 45:
            win, lbl, qual, guide = ("OPENING_NOISE", "09:30–09:44 ET · Opening Noise", "CAUTION", "Wait for opening 15m range confirmation.")
        elif mins <= 11 * 60 + 45:
            win, lbl, qual, guide = ("PRIME_MORNING", "09:45–11:45 ET · Prime Morning Trend", "HIGH", "Strong institutional momentum & liquidity.")
        elif mins <= 14 * 60 + 15:
            win, lbl, qual, guide = ("MIDDAY_CHOP", "11:46–14:15 ET · Midday Lull", "LOW", "Lower volume — stick to A+ setups only.")
        else:
            win, lbl, qual, guide = ("POWER_HOUR", "14:16–16:00 ET · Power Hour", "HIGH", "High-volume afternoon directional window.")

    return {
        "window": win,
        "label": lbl,
        "quality": qual,
        "guidance": guide,
        "is_open": True,
        "clock_source": clock_src,
    }


def compute_trade_journal_analytics(
    orders: list[dict],
    account: Any,
    controls: TradingControls,
) -> dict:
    """Compute real win-rate, profit factor, expectancy & tilt guard from actual filled paper orders."""
    filled = [
        o for o in orders
        if str(o.get("status", "")).lower() == "filled" and (o.get("filled_price") or o.get("price"))
    ]
    # Process chronologically oldest -> newest for accurate FIFO/avg-cost realized PnL
    filled_sorted = sorted(filled, key=lambda o: str(o.get("created_at") or ""))

    avg_cost: dict[str, tuple[float, float]] = {}  # sym -> (qty, avg_px)
    closed_trades: list[dict] = []
    today_str = datetime.now(timezone.utc).strftime("%Y-%m-%d")

    for o in filled_sorted:
        sym = str(o.get("canonical_symbol") or "")
        side = str(o.get("side") or "").lower()
        qty = float(o.get("quantity") or 0.0)
        px = float(o.get("filled_price") or o.get("price") or 0.0)
        if not sym or qty <= 0 or px <= 0:
            continue

        cur_qty, cur_avg = avg_cost.get(sym, (0.0, 0.0))
        if side == "buy":
            new_qty = cur_qty + qty
            new_avg = ((cur_qty * cur_avg) + (qty * px)) / new_qty if new_qty > 0 else 0.0
            avg_cost[sym] = (new_qty, new_avg)
        elif side == "sell" and cur_qty > 0:
            matched = min(qty, cur_qty)
            pnl = (px - cur_avg) * matched
            closed_trades.append(
                {
                    "symbol": sym,
                    "qty": round(matched, 4),
                    "entry_price": round(cur_avg, 4),
                    "exit_price": round(px, 4),
                    "pnl": round(pnl, 2),
                    "closed_at": str(o.get("filled_at") or o.get("created_at") or ""),
                }
            )
            rem = cur_qty - matched
            avg_cost[sym] = (rem, cur_avg if rem > 0 else 0.0)

    total = len(closed_trades)
    if total == 0:
        return {
            "has_trades": False,
            "currency": account.currency,
            "total_orders": len(orders),
            "closed_trades": 0,
            "win_count": 0,
            "loss_count": 0,
            "win_rate_pct": None,
            "profit_factor": None,
            "expectancy": None,
            "realized_pnl": round(account.realized_pnl, 2),
            "today_realized_pnl": 0.0,
            "consecutive_losses": 0,
            "best_symbol": None,
            "worst_symbol": None,
            "tilt_guard": {
                "status": "CLEAR",
                "message": "No closed paper trades yet. Place & close paper orders to build real edge analytics.",
            },
            "recent_trades": [],
        }

    wins = [t for t in closed_trades if t["pnl"] > 0]
    losses = [t for t in closed_trades if t["pnl"] <= 0]
    gross_profit = sum(t["pnl"] for t in wins)
    gross_loss = abs(sum(t["pnl"] for t in losses))
    profit_factor = round(gross_profit / gross_loss, 2) if gross_loss > 0 else (99.0 if gross_profit > 0 else 0.0)
    win_rate_pct = round((len(wins) / total) * 100.0, 1)
    total_pnl = sum(t["pnl"] for t in closed_trades)
    expectancy = round(total_pnl / total, 2)
    today_pnl = round(sum(t["pnl"] for t in closed_trades if t["closed_at"].startswith(today_str)), 2)

    consec_losses = 0
    for t in reversed(closed_trades):
        if t["pnl"] < 0:
            consec_losses += 1
        else:
            break

    by_sym: dict[str, float] = {}
    for t in closed_trades:
        by_sym[t["symbol"]] = by_sym.get(t["symbol"], 0.0) + t["pnl"]
    best_sym = max(by_sym.items(), key=lambda kv: kv[1])
    worst_sym = min(by_sym.items(), key=lambda kv: kv[1])

    daily_limit_amt = account.initial_capital * (controls.max_daily_loss_pct / 100.0)
    if today_pnl <= -daily_limit_amt:
        tilt = {
            "status": "STOP_TRADING",
            "message": f"Daily loss ({today_pnl:.2f}) hit max daily limit (-{daily_limit_amt:.2f}). Pause trading today to protect capital.",
        }
    elif consec_losses >= 3:
        tilt = {
            "status": "CAUTION",
            "message": f"{consec_losses} consecutive losses detected. Take a 15m break and only take A+ setups.",
        }
    else:
        tilt = {
            "status": "CLEAR",
            "message": "Discipline healthy — trading within risk limits.",
        }

    return {
        "has_trades": True,
        "currency": account.currency,
        "total_orders": len(orders),
        "closed_trades": total,
        "win_count": len(wins),
        "loss_count": len(losses),
        "win_rate_pct": win_rate_pct,
        "profit_factor": profit_factor,
        "expectancy": expectancy,
        "realized_pnl": round(total_pnl, 2),
        "today_realized_pnl": today_pnl,
        "consecutive_losses": consec_losses,
        "best_symbol": {"symbol": best_sym[0], "pnl": round(best_sym[1], 2)},
        "worst_symbol": {"symbol": worst_sym[0], "pnl": round(worst_sym[1], 2)},
        "tilt_guard": tilt,
        "recent_trades": list(reversed(closed_trades[-8:])),
    }
