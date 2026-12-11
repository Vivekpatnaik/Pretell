"""Black-Scholes-Merton Options Fair Value, Greeks, Indian F&O SEBI Rules & Spread Builder."""

from __future__ import annotations

import calendar
import math
import time
from datetime import datetime, timedelta, timezone
from typing import Any

import httpx

from app.domain.models import DataStatus, Instrument, QuoteResponse


def _norm_cdf(x: float) -> float:
    return 0.5 * (1.0 + math.erf(x / math.sqrt(2.0)))


def _norm_pdf(x: float) -> float:
    return math.exp(-0.5 * x * x) / math.sqrt(2.0 * math.pi)


def _bs_price_and_greeks(
    *,
    spot: float,
    strike: float,
    t_years: float,
    sigma: float,
    rate: float,
    div_yield: float,
    is_call: bool,
) -> dict[str, float]:
    sqrt_t = math.sqrt(max(t_years, 1e-6))
    sig = max(sigma, 1e-4)
    disc_r = math.exp(-rate * t_years)
    disc_q = math.exp(-div_yield * t_years)

    d1 = (math.log(spot / strike) + (rate - div_yield + 0.5 * sig * sig) * t_years) / (sig * sqrt_t)
    d2 = d1 - sig * sqrt_t

    pdf_d1 = _norm_pdf(d1)
    if is_call:
        price = spot * disc_q * _norm_cdf(d1) - strike * disc_r * _norm_cdf(d2)
        delta = disc_q * _norm_cdf(d1)
        theta_annual = (
            -(spot * disc_q * pdf_d1 * sig) / (2.0 * sqrt_t)
            - rate * strike * disc_r * _norm_cdf(d2)
            + div_yield * spot * disc_q * _norm_cdf(d1)
        )
        rho_annual = strike * t_years * disc_r * _norm_cdf(d2)
    else:
        price = strike * disc_r * _norm_cdf(-d2) - spot * disc_q * _norm_cdf(-d1)
        delta = disc_q * (_norm_cdf(d1) - 1.0)
        theta_annual = (
            -(spot * disc_q * pdf_d1 * sig) / (2.0 * sqrt_t)
            + rate * strike * disc_r * _norm_cdf(-d2)
            - div_yield * spot * disc_q * _norm_cdf(-d1)
        )
        rho_annual = -strike * t_years * disc_r * _norm_cdf(-d2)

    gamma = (disc_q * pdf_d1) / (spot * sig * sqrt_t)
    vega_annual = spot * disc_q * pdf_d1 * sqrt_t

    return {
        "price": max(0.0, price),
        "delta": delta,
        "gamma": gamma,
        "theta_daily": theta_annual / 365.0,
        "vega_per_1pct": vega_annual / 100.0,
        "rho_per_1pct": rho_annual / 100.0,
    }


def solve_implied_volatility(
    *,
    market_price: float,
    spot: float,
    strike: float,
    t_years: float,
    rate: float,
    div_yield: float,
    is_call: bool,
) -> float | None:
    """Solve Implied Volatility (decimal, e.g. 0.18 = 18%) using Newton-Raphson + bisection."""
    if market_price <= 0 or spot <= 0 or strike <= 0 or t_years <= 0:
        return None

    disc_q = math.exp(-div_yield * t_years)
    disc_r = math.exp(-rate * t_years)
    intrinsic = max(0.0, (spot * disc_q - strike * disc_r) if is_call else (strike * disc_r - spot * disc_q))
    if market_price <= intrinsic + 1e-4:
        return None

    low, high = 0.005, 4.0
    sigma = 0.20
    for _ in range(40):
        res = _bs_price_and_greeks(
            spot=spot,
            strike=strike,
            t_years=t_years,
            sigma=sigma,
            rate=rate,
            div_yield=div_yield,
            is_call=is_call,
        )
        diff = res["price"] - market_price
        if abs(diff) < 1e-4:
            return round(sigma * 100.0, 2)
        vega = res["vega_per_1pct"] * 100.0
        if diff > 0:
            high = min(high, sigma)
        else:
            low = max(low, sigma)
        if vega > 1e-5:
            cand = sigma - diff / vega
            if low < cand < high:
                sigma = cand
                continue
        sigma = 0.5 * (low + high)

    return round(sigma * 100.0, 2)


def compute_black_scholes_analysis(
    *,
    spot: float,
    strike: float,
    days_to_expiry: float,
    volatility_pct: float,
    risk_free_rate_pct: float = 6.75,
    dividend_yield_pct: float = 0.0,
    option_type: str = "CE",
    market_price: float | None = None,
    lot_size: float = 75.0,
) -> dict[str, Any]:
    """Full Black-Scholes fair value, Greeks, IV mispricing & Delta-Neutral hedge analytics."""
    opt_norm = option_type.strip().upper()
    is_call = opt_norm in ("CE", "CALL", "C")
    opt_label = "CALL (CE)" if is_call else "PUT (PE)"

    t_years = max(float(days_to_expiry), 0.25) / 365.0
    sigma = max(0.01, float(volatility_pct) / 100.0)
    rate = float(risk_free_rate_pct) / 100.0
    div_yield = max(0.0, float(dividend_yield_pct) / 100.0)

    bs = _bs_price_and_greeks(
        spot=float(spot),
        strike=float(strike),
        t_years=t_years,
        sigma=sigma,
        rate=rate,
        div_yield=div_yield,
        is_call=is_call,
    )
    bs_other = _bs_price_and_greeks(
        spot=float(spot),
        strike=float(strike),
        t_years=t_years,
        sigma=sigma,
        rate=rate,
        div_yield=div_yield,
        is_call=not is_call,
    )

    intrinsic = max(0.0, (spot - strike) if is_call else (strike - spot))
    time_value = max(0.0, bs["price"] - intrinsic)

    implied_vol_pct: float | None = None
    mispricing_diff: float | None = None
    mispricing_pct: float | None = None
    edge_verdict = "FAIR VALUE BENCHMARK"
    edge_detail = (
        f"{opt_label} theoretical Fair Value at {volatility_pct:.1f}% vol is {bs['price']:.2f}. "
        "Enter Market Option LTP to detect IV overpricing / underpricing."
    )

    if market_price is not None and market_price > 0:
        implied_vol_pct = solve_implied_volatility(
            market_price=float(market_price),
            spot=float(spot),
            strike=float(strike),
            t_years=t_years,
            rate=rate,
            div_yield=div_yield,
            is_call=is_call,
        )
        mispricing_diff = round(float(market_price) - bs["price"], 2)
        mispricing_pct = round((mispricing_diff / max(bs["price"], 0.01)) * 100.0, 2)
        if mispricing_pct >= 6.0:
            edge_verdict = "OVERPRICED (SHORT VOL / CREDIT EDGE)"
            iv_txt = f" (IV {implied_vol_pct:.1f}% vs Benchmark {volatility_pct:.1f}%)" if implied_vol_pct else ""
            edge_detail = (
                f"Option market mein +{mispricing_pct:.1f}% mehnga bik raha hai{iv_txt}. "
                "Quant edge: Vega/Theta decay capture karne ke liye Credit Spread ya Delta-Hedged Short Gamma consider karein."
            )
        elif mispricing_pct <= -6.0:
            edge_verdict = "UNDERPRICED (LONG VOL / GAMMA EDGE)"
            iv_txt = f" (IV {implied_vol_pct:.1f}% vs Benchmark {volatility_pct:.1f}%)" if implied_vol_pct else ""
            edge_detail = (
                f"Option theoretical fair value se {abs(mispricing_pct):.1f}% sasta mil raha hai{iv_txt}. "
                "Quant edge: Long Call/Put ya Delta-Neutral Gamma Scalping favorable ho sakti hai."
            )
        else:
            edge_verdict = "FAIRLY PRICED (NO VOL EDGE)"
            edge_detail = f"Market LTP ({market_price:.2f}) theoretical Fair Value ({bs['price']:.2f}) ke ±6% band mein hai."

    # 1-Standard-Deviation Expected Move by expiry
    one_sd_move = spot * sigma * math.sqrt(t_years)
    lot = max(1.0, float(lot_size))
    hedge_shares_1_lot = round(-bs["delta"] * lot, 2)
    straddle_fv = round(bs["price"] + bs_other["price"], 2)

    # Payoff curve +/-10% around spot (11 points)
    ref_cost = float(market_price) if (market_price is not None and market_price > 0) else bs["price"]
    payoff_curve: list[dict[str, float]] = []
    for k in range(-5, 6):
        s_px = round(spot * (1.0 + k * 0.02), 2)
        expiry_val = max(0.0, (s_px - strike) if is_call else (strike - s_px))
        long_pnl = (expiry_val - ref_cost) * lot
        bs_now = _bs_price_and_greeks(
            spot=s_px,
            strike=strike,
            t_years=t_years,
            sigma=sigma,
            rate=rate,
            div_yield=div_yield,
            is_call=is_call,
        )
        payoff_curve.append(
            {
                "spot": s_px,
                "expiry_pnl_lot": round(long_pnl, 2),
                "current_bs_pnl_lot": round((bs_now["price"] - ref_cost) * lot, 2),
                "delta": round(bs_now["delta"], 3),
            }
        )

    moneyness = (
        "ATM"
        if abs(spot - strike) / max(spot, 1e-6) < 0.006
        else "ITM"
        if ((is_call and spot > strike) or (not is_call and spot < strike))
        else "OTM"
    )

    return {
        "option_type": "CE" if is_call else "PE",
        "option_label": opt_label,
        "moneyness": moneyness,
        "spot": round(float(spot), 2),
        "strike": round(float(strike), 2),
        "days_to_expiry": float(days_to_expiry),
        "volatility_pct": round(float(volatility_pct), 2),
        "risk_free_rate_pct": round(float(risk_free_rate_pct), 2),
        "lot_size": lot,
        "fair_value": round(bs["price"], 2),
        "other_leg_fair_value": round(bs_other["price"], 2),
        "straddle_fair_value": straddle_fv,
        "intrinsic_value": round(intrinsic, 2),
        "time_value": round(time_value, 2),
        "market_price": round(float(market_price), 2) if (market_price is not None and market_price > 0) else None,
        "implied_volatility_pct": implied_vol_pct,
        "mispricing_diff": mispricing_diff,
        "mispricing_pct": mispricing_pct,
        "edge_verdict": edge_verdict,
        "edge_detail": edge_detail,
        "greeks": {
            "delta": round(bs["delta"], 4),
            "gamma": round(bs["gamma"], 6),
            "theta_daily": round(bs["theta_daily"], 4),
            "vega_per_1pct": round(bs["vega_per_1pct"], 4),
            "rho_per_1pct": round(bs["rho_per_1pct"], 4),
        },
        "delta_neutral_hedge": {
            "hedge_units_per_1_lot": hedge_shares_1_lot,
            "hedge_units_per_10_lots": round(hedge_shares_1_lot * 10.0, 2),
            "hedge_action": (
                f"SHORT {abs(hedge_shares_1_lot):.1f} underlying units per +1 Long Lot"
                if hedge_shares_1_lot < 0
                else f"BUY {abs(hedge_shares_1_lot):.1f} underlying units per +1 Long Lot"
            ),
        },
        "expected_move_1sd": {
            "points": round(one_sd_move, 2),
            "lower_bound": round(spot - one_sd_move, 2),
            "upper_bound": round(spot + one_sd_move, 2),
        },
        "payoff_curve": payoff_curve,
    }


_FNO_UNDERLYINGS: dict[str, dict[str, Any]] = {
    "NIFTY": {
        "canonical_symbol": "NSE:NIFTY50",
        "nse_name": "NIFTY",
        "label": "NIFTY 50 (NSE Weekly Tuesday)",
        "expiry_cycle": "WEEKLY_TUESDAY",
        "lot_size": 75,
        "strike_step": 50,
    },
    "SENSEX": {
        "canonical_symbol": "BSE:SENSEX",
        "nse_name": "SENSEX",
        "label": "BSE SENSEX (Weekly Thursday)",
        "expiry_cycle": "WEEKLY_THURSDAY",
        "lot_size": 20,
        "strike_step": 100,
    },
    "BANKNIFTY": {
        "canonical_symbol": "NSE:BANKNIFTY",
        "nse_name": "BANKNIFTY",
        "label": "BANK NIFTY (Monthly Last Tuesday)",
        "expiry_cycle": "MONTHLY_LAST_TUESDAY",
        "lot_size": 30,
        "strike_step": 100,
    },
    "FINNIFTY": {
        "canonical_symbol": "NSE:FINNIFTY",
        "nse_name": "FINNIFTY",
        "label": "FIN NIFTY (Monthly Last Tuesday)",
        "expiry_cycle": "MONTHLY_LAST_TUESDAY",
        "lot_size": 65,
        "strike_step": 50,
    },
    "MIDCPNIFTY": {
        "canonical_symbol": "NSE:MIDCPNIFTY",
        "nse_name": "MIDCPNIFTY",
        "label": "NIFTY MIDCAP SELECT (Monthly Last Tuesday)",
        "expiry_cycle": "MONTHLY_LAST_TUESDAY",
        "lot_size": 120,
        "strike_step": 25,
    },
    "BANKEX": {
        "canonical_symbol": "BSE:BANKEX",
        "nse_name": "BANKEX",
        "label": "BSE BANKEX (Monthly Last Thursday)",
        "expiry_cycle": "MONTHLY_LAST_THURSDAY",
        "lot_size": 30,
        "strike_step": 100,
    },
}


def get_sebi_expiry_context(
    underlying: str = "NIFTY",
    now_utc: datetime | None = None,
    exchange: str = "NSE",
    override_expiry_iso: str | None = None,
    override_lot_size: float | None = None,
    override_strike_step: float | None = None,
) -> dict[str, Any]:
    """Compute SEBI 2025-2026 expiry calendar & 3:00-3:30 PM VWAP settlement alert in IST."""
    key = underlying.upper().strip()
    exch = exchange.upper().strip()
    if key in _FNO_UNDERLYINGS:
        meta = _FNO_UNDERLYINGS[key]
        exch = "BSE" if meta["canonical_symbol"].startswith("BSE:") else "NSE"
    else:
        meta = {
            "canonical_symbol": f"{exch}:{key}",
            "nse_name": key,
            "label": f"{key} ({exch} F&O Monthly Last Tuesday)",
            "expiry_cycle": "MONTHLY_LAST_TUESDAY",
            "lot_size": int(override_lot_size or 1),
            "strike_step": float(override_strike_step or 10.0),
        }

    utc_now = now_utc or datetime.now(timezone.utc)
    ist_now = utc_now + timedelta(hours=5, minutes=30)
    today = ist_now.date()

    if override_expiry_iso:
        next_exp = datetime.strptime(override_expiry_iso, "%Y-%m-%d").date()
        cycle = meta["expiry_cycle"]
    else:
        cycle = meta["expiry_cycle"]
        if cycle == "WEEKLY_TUESDAY":
            days_ahead = (1 - today.weekday()) % 7  # Tuesday = 1
            if days_ahead == 0 and (ist_now.hour > 15 or (ist_now.hour == 15 and ist_now.minute > 30)):
                days_ahead = 7
            next_exp = today + timedelta(days=days_ahead)
        elif cycle == "WEEKLY_THURSDAY":
            days_ahead = (3 - today.weekday()) % 7  # Thursday = 3
            if days_ahead == 0 and (ist_now.hour > 15 or (ist_now.hour == 15 and ist_now.minute > 30)):
                days_ahead = 7
            next_exp = today + timedelta(days=days_ahead)
        else:
            target_wd = 3 if cycle == "MONTHLY_LAST_THURSDAY" else 1

            def _last_weekday(yr: int, mo: int, wd: int):
                last_dom = calendar.monthrange(yr, mo)[1]
                d = datetime(yr, mo, last_dom).date()
                offset = (d.weekday() - wd) % 7
                return d - timedelta(days=offset)

            cand = _last_weekday(today.year, today.month, target_wd)
            if cand < today or (cand == today and (ist_now.hour > 15 or (ist_now.hour == 15 and ist_now.minute > 30))):
                ny, nm = (today.year + 1, 1) if today.month == 12 else (today.year, today.month + 1)
                cand = _last_weekday(ny, nm, target_wd)
            next_exp = cand

    days_to_expiry = max(0.25, float((next_exp - today).days) + (15.5 - ist_now.hour - ist_now.minute / 60.0) / 24.0)
    is_expiry_day = next_exp == today
    in_vwap_settlement_window = bool(
        is_expiry_day and ((ist_now.hour == 15 and 0 <= ist_now.minute <= 30))
    )
    eff_lot = int(override_lot_size or meta["lot_size"])
    eff_step = float(override_strike_step or meta["strike_step"])

    return {
        "underlying": key,
        "exchange": exch,
        "fno_segment": "BFO" if exch == "BSE" else "NFO",
        "label": meta["label"],
        "canonical_symbol": meta["canonical_symbol"],
        "expiry_cycle": cycle,
        "lot_size": eff_lot,
        "strike_step": eff_step,
        "ist_now_str": ist_now.strftime("%d %b %Y %H:%M IST"),
        "next_expiry_date": next_exp.isoformat(),
        "next_expiry_label": next_exp.strftime("%a, %d %b %Y"),
        "days_to_expiry": round(days_to_expiry, 2),
        "is_expiry_day": is_expiry_day,
        "in_vwap_settlement_window": in_vwap_settlement_window,
        "sebi_rule_note": (
            "⚠️ EXPIRY 3:00–3:30 PM VWAP SETTLEMENT WINDOW: Expiry contracts settle on final 30-min VWAP & close at 3:30 PM IST — avoid naked hero-zero OTM spikes!"
            if in_vwap_settlement_window
            else f"SEBI F&O Schedule: {meta['label']} · Next Expiry {next_exp.strftime('%a, %d %b')} ({round(days_to_expiry, 1)}d). Index expiry day trades close 3:30 PM on 3:00–3:30 PM VWAP."
        ),
    }


async def fetch_india_vix() -> dict[str, Any]:
    """Fetch real India VIX (^INDIAVIX) from Yahoo Chart API without fabricating on error."""
    url = "https://query1.finance.yahoo.com/v8/finance/chart/%5EINDIAVIX?interval=1d&range=5d"
    try:
        async with httpx.AsyncClient(timeout=5.0, headers={"User-Agent": "Mozilla/5.0"}) as client:
            r = await client.get(url)
            r.raise_for_status()
            meta = r.json()["chart"]["result"][0]["meta"]
            vix_val = float(meta.get("regularMarketPrice") or 0.0)
            prev_close = float(meta.get("previousClose") or vix_val)
            if vix_val <= 0:
                return {"available": False, "value": None, "regime": "UNAVAILABLE", "guidance": "India VIX quote unavailable."}
            chg_pct = ((vix_val - prev_close) / prev_close * 100.0) if prev_close > 0 else 0.0
            if vix_val >= 18.5:
                reg = "HIGH_VIX_IV_CRUSH"
                guidance = f"India VIX high ({vix_val:.2f}) — Option premiums mehnge hain; Naked Buying mein IV Crush risk hai, Debit Spread ya Credit Selling prefer karein."
            elif vix_val <= 13.5:
                reg = "LOW_VIX_CHEAP"
                guidance = f"India VIX low ({vix_val:.2f}) — Option premiums saste hain; clean VWAP breakout par ATM/ITM Buying favorable hai."
            else:
                reg = "NORMAL_VOL"
                guidance = f"India VIX normal zone ({vix_val:.2f}) — ATM/ITM buying (Delta 0.50–0.65) ya Bull/Bear Debit Spread dono balanced hain."
            return {
                "available": True,
                "value": round(vix_val, 2),
                "change_pct": round(chg_pct, 2),
                "regime": reg,
                "guidance": guidance,
            }
    except Exception:
        return {"available": False, "value": None, "regime": "UNAVAILABLE", "guidance": "Live India VIX unreachable — using realized HV(20) benchmark."}


_OC_CACHE: dict[tuple[str, str], tuple[float, dict[str, Any]]] = {}
_OC_CACHE_TTL = 8.0


def analyze_option_chain_records(records: list[dict[str, Any]], spot: float) -> dict[str, Any]:
    """Extract PCR, Max Call/Put OI Resistance/Support, Bid/Ask/LTP/IV & Max Pain from raw NSE/Broker option-chain rows."""
    if not records:
        return {"available": False}

    total_ce_oi = 0.0
    total_pe_oi = 0.0
    by_strike: dict[float, dict[str, Any]] = {}
    max_ce_oi = (-1.0, None)
    max_pe_oi = (-1.0, None)

    for row in records:
        sp = row.get("strikePrice") or row.get("strike_price")
        if sp is None:
            continue
        strike = float(sp)
        ce = row.get("CE") or {}
        pe = row.get("PE") or {}
        ce_oi = float(ce.get("openInterest") or 0.0)
        pe_oi = float(pe.get("openInterest") or 0.0)
        total_ce_oi += ce_oi
        total_pe_oi += pe_oi
        if ce_oi > max_ce_oi[0]:
            max_ce_oi = (ce_oi, strike)
        if pe_oi > max_pe_oi[0]:
            max_pe_oi = (pe_oi, strike)
        by_strike[strike] = {
            "ce_oi": ce_oi,
            "ce_chg_oi": float(ce.get("changeinOpenInterest") or 0.0),
            "ce_ltp": float(ce.get("lastPrice") or 0.0) or None,
            "ce_bid": float(ce.get("buyPrice1") or 0.0) or None,
            "ce_ask": float(ce.get("sellPrice1") or 0.0) or None,
            "ce_volume": float(ce.get("totalTradedVolume") or 0.0) or None,
            "ce_iv": float(ce.get("impliedVolatility") or 0.0) or None,
            "pe_oi": pe_oi,
            "pe_chg_oi": float(pe.get("changeinOpenInterest") or 0.0),
            "pe_ltp": float(pe.get("lastPrice") or 0.0) or None,
            "pe_bid": float(pe.get("buyPrice1") or 0.0) or None,
            "pe_ask": float(pe.get("sellPrice1") or 0.0) or None,
            "pe_volume": float(pe.get("totalTradedVolume") or 0.0) or None,
            "pe_iv": float(pe.get("impliedVolatility") or 0.0) or None,
        }

    pcr = round(total_pe_oi / total_ce_oi, 2) if total_ce_oi > 0 else None
    if pcr is None:
        pcr_signal = "UNAVAILABLE"
    elif pcr > 1.2:
        pcr_signal = f"BULLISH / OVERBOUGHT (PCR {pcr:.2f} > 1.2 — Strong Put Writing Support)"
    elif pcr < 0.7:
        pcr_signal = f"BEARISH / OVERSOLD (PCR {pcr:.2f} < 0.7 — Heavy Call Writing Resistance)"
    else:
        pcr_signal = f"BALANCED / NEUTRAL (PCR {pcr:.2f})"

    near_strikes = sorted(k for k in by_strike.keys() if spot <= 0 or abs(k - spot) <= spot * 0.12)
    max_pain_strike = None
    min_payout = float("inf")
    for cand in near_strikes:
        payout = sum(
            max(0.0, cand - k) * by_strike[k]["ce_oi"] + max(0.0, k - cand) * by_strike[k]["pe_oi"]
            for k in near_strikes
        )
        if payout < min_payout:
            min_payout = payout
            max_pain_strike = cand

    return {
        "available": True,
        "total_ce_oi": int(total_ce_oi),
        "total_pe_oi": int(total_pe_oi),
        "pcr": pcr,
        "pcr_signal": pcr_signal,
        "max_call_oi_strike": max_ce_oi[1],
        "max_call_oi": int(max_ce_oi[0]) if max_ce_oi[0] >= 0 else None,
        "max_put_oi_strike": max_pe_oi[1],
        "max_put_oi": int(max_pe_oi[0]) if max_pe_oi[0] >= 0 else None,
        "max_pain_strike": max_pain_strike,
        "by_strike": by_strike,
    }


async def fetch_nse_option_chain_safe(
    nse_symbol: str,
    spot: float,
    *,
    is_index: bool = True,
    expiry_nse: str | None = None,
    exchange: str = "NSE",
    upstox_access_token: str | None = None,
    upstox_underlying_key: str | None = None,
    expiry_iso: str | None = None,
) -> dict[str, Any]:
    """Fetch true live NSE Option Chain v3 (Indices + All 220+ F&O Stocks) or Broker-backed BSE/NSE chain."""
    exch = exchange.upper().strip()
    sym = nse_symbol.upper().strip()
    cache_key = (f"{exch}:{sym}", expiry_nse or expiry_iso or "NEAREST")
    now = time.monotonic()
    cached = _OC_CACHE.get(cache_key)
    if cached and (now - cached[0]) < _OC_CACHE_TTL:
        return cached[1]

    # 1. If Upstox broker token is connected and we have an underlying key, works for BOTH NSE & BSE (SENSEX/BANKEX)!
    if upstox_access_token and upstox_underlying_key and expiry_iso:
        try:
            async with httpx.AsyncClient(timeout=6.0) as client:
                r = await client.get(
                    "https://api.upstox.com/v2/option/chain",
                    params={"instrument_key": upstox_underlying_key, "expiry_date": expiry_iso},
                    headers={"Authorization": f"Bearer {upstox_access_token}", "Accept": "application/json"},
                )
                if r.is_success:
                    rows = (r.json().get("data") or [])
                    if rows:
                        norm_records = []
                        for item in rows:
                            sp = item.get("strike_price")
                            ce_d = item.get("call_options") or {}
                            pe_d = item.get("put_options") or {}
                            ce_m = ce_d.get("market_data") or {}
                            pe_m = pe_d.get("market_data") or {}
                            ce_g = ce_d.get("option_greeks") or {}
                            pe_g = pe_d.get("option_greeks") or {}
                            norm_records.append(
                                {
                                    "strikePrice": sp,
                                    "CE": {
                                        "openInterest": ce_m.get("oi"),
                                        "changeinOpenInterest": (ce_m.get("oi") or 0) - (ce_m.get("prev_oi") or 0),
                                        "lastPrice": ce_m.get("ltp"),
                                        "buyPrice1": ce_m.get("bid_price"),
                                        "sellPrice1": ce_m.get("ask_price"),
                                        "totalTradedVolume": ce_m.get("volume"),
                                        "impliedVolatility": ce_g.get("iv"),
                                    },
                                    "PE": {
                                        "openInterest": pe_m.get("oi"),
                                        "changeinOpenInterest": (pe_m.get("oi") or 0) - (pe_m.get("prev_oi") or 0),
                                        "lastPrice": pe_m.get("ltp"),
                                        "buyPrice1": pe_m.get("bid_price"),
                                        "sellPrice1": pe_m.get("ask_price"),
                                        "totalTradedVolume": pe_m.get("volume"),
                                        "impliedVolatility": pe_g.get("iv"),
                                    },
                                }
                            )
                        parsed = analyze_option_chain_records(norm_records, spot)
                        parsed["source"] = f"upstox_{exch.lower()}_live"
                        parsed["expiry_used"] = expiry_iso
                        _OC_CACHE[cache_key] = (now, parsed)
                        return parsed
        except Exception:
            pass

    if exch == "BSE":
        return {
            "available": False,
            "reason": (
                f"BSE live Option Chain ({sym}) public API returns 403 without broker auth; "
                "real BSE contract expiries, strikes & lot sizes are loaded from BSE master. "
                "Connect Upstox/Dhan in Broker Gateway for live BSE LTP/OI or enter Limit Price to buy."
            ),
        }

    # 2. Live NSE Option Chain v3 (supports BOTH NSE Indices AND all 220+ NSE F&O Equities!)
    headers = {
        "User-Agent": "Mozilla/5.0 (Windows NT 10.0; Win64; x64) AppleWebKit/537.36 (KHTML, like Gecko) Chrome/131.0.0.0 Safari/537.36",
        "Accept": "application/json,text/plain,*/*",
        "Accept-Language": "en-US,en;q=0.9",
        "Referer": "https://www.nseindia.com/option-chain",
    }
    try:
        async with httpx.AsyncClient(timeout=5.0, headers=headers, follow_redirects=True) as client:
            await client.get("https://www.nseindia.com/option-chain")
            ci_res = await client.get(
                "https://www.nseindia.com/api/option-chain-contract-info",
                params={"symbol": sym},
            )
            ci_res.raise_for_status()
            ci_json = ci_res.json()
            expiry_dates = ci_json.get("expiryDates") or []
            if not expiry_dates:
                return {"available": False, "reason": f"No active NSE option expiry dates found for {sym}."}

            chosen_exp = expiry_nse if (expiry_nse and expiry_nse in expiry_dates) else expiry_dates[0]
            oc_type = "Indices" if is_index else "Equity"
            res = await client.get(
                "https://www.nseindia.com/api/option-chain-v3",
                params={"type": oc_type, "symbol": sym, "expiry": chosen_exp},
            )
            res.raise_for_status()
            payload = res.json()
            records_obj = payload.get("records") or {}
            records = records_obj.get("data") or []
            if not records:
                return {"available": False, "reason": f"NSE option chain v3 returned empty records for {sym} ({chosen_exp})."}

            eff_spot = float(records_obj.get("underlyingValue") or spot or 0.0)
            parsed = analyze_option_chain_records(records, eff_spot)
            parsed["source"] = "nse_v3_live"
            parsed["expiry_used"] = chosen_exp
            parsed["expiry_dates"] = expiry_dates
            parsed["underlying_value"] = eff_spot or None
            _OC_CACHE[cache_key] = (now, parsed)
            return parsed
    except Exception:
        return {
            "available": False,
            "reason": f"NSE live option-chain endpoint temporarily unreachable for {sym} (no fake OI/PCR generated).",
        }


async def fetch_live_option_contract_quote(
    instrument: Instrument,
    upstox_access_token: str | None = None,
) -> QuoteResponse:
    """Resolve real live LTP / Bid-Ask for an NFO: or BFO: option contract without fabricating prices."""
    meta = instrument.metadata or {}
    exch = str(meta.get("fno_exchange") or ("BSE" if instrument.exchange == "BFO" else "NSE")).upper()
    und = str(meta.get("underlying") or "").upper()
    strike = meta.get("strike_price")
    opt_type = str(meta.get("option_type") or "CE").upper()
    expiry_nse = meta.get("expiry_nse")
    expiry_iso = meta.get("expiry_date")
    is_idx = bool(meta.get("is_index", False))

    if not und or strike is None:
        return QuoteResponse(
            canonical_symbol=instrument.canonical_symbol,
            asset_class=instrument.asset_class,
            currency="INR",
            source="option_quote",
            status=DataStatus.UNAVAILABLE,
            error_detail="Incomplete option contract metadata.",
        )

    # 1. Connected Upstox live quote works directly by instrument_key for BOTH NSE_FO & BSE_FO!
    upstox_tok = str(meta.get("upstox_instrument_token") or "")
    if upstox_access_token and upstox_tok:
        try:
            async with httpx.AsyncClient(timeout=5.0) as client:
                r = await client.get(
                    "https://api.upstox.com/v2/market-quote/quotes",
                    params={"instrument_key": upstox_tok},
                    headers={"Authorization": f"Bearer {upstox_access_token}", "Accept": "application/json"},
                )
                if r.is_success:
                    data_map = r.json().get("data") or {}
                    entry = next(iter(data_map.values()), None) if data_map else None
                    if entry and entry.get("last_price") and float(entry["last_price"]) > 0:
                        return QuoteResponse(
                            canonical_symbol=instrument.canonical_symbol,
                            asset_class=instrument.asset_class,
                            currency="INR",
                            source="upstox_live_quote",
                            status=DataStatus.OK,
                            is_delayed=False,
                            price=float(entry["last_price"]),
                            volume=float(entry.get("volume") or 0.0),
                            as_of=datetime.now(timezone.utc),
                        )
        except Exception:
            pass

    # 2. Public NSE v3 live option chain for NFO contracts
    if exch == "NSE":
        oc = await fetch_nse_option_chain_safe(
            und,
            spot=0.0,
            is_index=is_idx,
            expiry_nse=str(expiry_nse) if expiry_nse else None,
            exchange="NSE",
        )
        if oc.get("available"):
            row = (oc.get("by_strike") or {}).get(float(strike))
            if row:
                prefix = "ce" if opt_type == "CE" else "pe"
                ltp = row.get(f"{prefix}_ltp")
                bid = row.get(f"{prefix}_bid")
                ask = row.get(f"{prefix}_ask")
                best_px = ltp if (ltp and ltp > 0) else (round((bid + ask) / 2.0, 2) if (bid and ask) else (bid or ask))
                if best_px and float(best_px) > 0:
                    return QuoteResponse(
                        canonical_symbol=instrument.canonical_symbol,
                        asset_class=instrument.asset_class,
                        currency="INR",
                        source="nse_v3_option_chain",
                        status=DataStatus.OK,
                        is_delayed=False,
                        price=float(best_px),
                        volume=row.get(f"{prefix}_volume"),
                        as_of=datetime.now(timezone.utc),
                    )

    return QuoteResponse(
        canonical_symbol=instrument.canonical_symbol,
        asset_class=instrument.asset_class,
        currency="INR",
        source="option_quote",
        status=DataStatus.UNAVAILABLE,
        error_detail=(
            f"Live option LTP unavailable for {instrument.canonical_symbol} right now "
            "(either illiquid/0-LTP after hours or BSE requires Upstox/Dhan broker connection). "
            "Use LIMIT order with your exact price."
        ),
    )


def compute_strike_ladder_and_sweet_spot(
    *,
    spot: float,
    strike_step: float,
    days_to_expiry: float,
    volatility_pct: float,
    risk_free_rate_pct: float = 6.75,
    dividend_yield_pct: float = 1.1,
    chain_by_strike: dict[float, dict[str, Any]] | None = None,
    strikes_override: list[float] | None = None,
    contracts_by_strike: dict[float, dict[str, dict[str, Any]]] | None = None,
    fno_segment: str = "NFO",
    underlying: str = "NIFTY",
    expiry_iso: str | None = None,
    default_lot_size: float = 75.0,
) -> dict[str, Any]:
    """Compute ATM±4 strike ladder and pick Delta 0.50-0.65 Institutional CE/PE strikes."""
    if strikes_override:
        ordered = sorted(strikes_override)
        atm_strike = min(ordered, key=lambda k: abs(k - spot))
        atm_idx = ordered.index(atm_strike)
        lo = max(0, atm_idx - 4)
        hi = min(len(ordered), atm_idx + 5)
        strikes = ordered[lo:hi]
    else:
        atm_strike = round(spot / strike_step) * strike_step
        strikes = [round(atm_strike + offset * strike_step, 2) for offset in range(-4, 5)]

    t_years = max(float(days_to_expiry), 0.25) / 365.0
    sigma = max(0.01, float(volatility_pct) / 100.0)
    rate = float(risk_free_rate_pct) / 100.0
    div_y = max(0.0, float(dividend_yield_pct) / 100.0)

    ladder: list[dict[str, Any]] = []
    best_ce: tuple[float, dict[str, Any]] | None = None
    best_pe: tuple[float, dict[str, Any]] | None = None

    exp_compact = (expiry_iso or "").replace("-", "")

    for k in strikes:
        ce_bs = _bs_price_and_greeks(spot=spot, strike=k, t_years=t_years, sigma=sigma, rate=rate, div_yield=div_y, is_call=True)
        pe_bs = _bs_price_and_greeks(spot=spot, strike=k, t_years=t_years, sigma=sigma, rate=rate, div_yield=div_y, is_call=False)
        live_row = (chain_by_strike or {}).get(k, {})
        ce_contract = ((contracts_by_strike or {}).get(k) or {}).get("CE") or {}
        pe_contract = ((contracts_by_strike or {}).get(k) or {}).get("PE") or {}

        k_str = str(int(k)) if abs(k - round(k)) < 1e-6 else f"{k:g}"
        ce_canon = ce_contract.get("canonical_symbol") or (
            f"{fno_segment}:{underlying}_{exp_compact}_{k_str}_CE" if exp_compact else None
        )
        pe_canon = pe_contract.get("canonical_symbol") or (
            f"{fno_segment}:{underlying}_{exp_compact}_{k_str}_PE" if exp_compact else None
        )

        ce_delta = ce_bs["delta"]
        pe_delta = pe_bs["delta"]
        ce_tag = "SWEET_SPOT (Δ 0.50–0.65)" if 0.50 <= ce_delta <= 0.68 else ("OTM_TRAP" if ce_delta < 0.28 else "DEEP_ITM")
        pe_tag = "SWEET_SPOT (Δ 0.50–0.65)" if 0.50 <= abs(pe_delta) <= 0.68 else ("OTM_TRAP" if abs(pe_delta) < 0.28 else "DEEP_ITM")

        row_item = {
            "strike": k,
            "is_atm": k == atm_strike,
            "ce_fair_value": round(ce_bs["price"], 2),
            "ce_delta": round(ce_delta, 3),
            "ce_theta": round(ce_bs["theta_daily"], 2),
            "ce_tag": ce_tag,
            "ce_oi": live_row.get("ce_oi"),
            "ce_chg_oi": live_row.get("ce_chg_oi"),
            "ce_ltp": live_row.get("ce_ltp"),
            "ce_bid": live_row.get("ce_bid"),
            "ce_ask": live_row.get("ce_ask"),
            "ce_iv": live_row.get("ce_iv"),
            "ce_canonical_symbol": ce_canon,
            "ce_trading_symbol": ce_contract.get("trading_symbol"),
            "ce_lot_size": ce_contract.get("lot_size") or default_lot_size,
            "pe_fair_value": round(pe_bs["price"], 2),
            "pe_delta": round(pe_delta, 3),
            "pe_theta": round(pe_bs["theta_daily"], 2),
            "pe_tag": pe_tag,
            "pe_oi": live_row.get("pe_oi"),
            "pe_chg_oi": live_row.get("pe_chg_oi"),
            "pe_ltp": live_row.get("pe_ltp"),
            "pe_bid": live_row.get("pe_bid"),
            "pe_ask": live_row.get("pe_ask"),
            "pe_iv": live_row.get("pe_iv"),
            "pe_canonical_symbol": pe_canon,
            "pe_trading_symbol": pe_contract.get("trading_symbol"),
            "pe_lot_size": pe_contract.get("lot_size") or default_lot_size,
        }
        ladder.append(row_item)

        ce_dist = abs(ce_delta - 0.57) + (0.0 if 0.50 <= ce_delta <= 0.68 else 0.5)
        pe_dist = abs(abs(pe_delta) - 0.57) + (0.0 if 0.50 <= abs(pe_delta) <= 0.68 else 0.5)
        if best_ce is None or ce_dist < best_ce[0]:
            best_ce = (
                ce_dist,
                {
                    "strike": k,
                    "fair_value": round(ce_bs["price"], 2),
                    "ltp": live_row.get("ce_ltp"),
                    "delta": round(ce_delta, 3),
                    "theta_daily": round(ce_bs["theta_daily"], 2),
                    "canonical_symbol": ce_canon,
                    "lot_size": row_item["ce_lot_size"],
                },
            )
        if best_pe is None or pe_dist < best_pe[0]:
            best_pe = (
                pe_dist,
                {
                    "strike": k,
                    "fair_value": round(pe_bs["price"], 2),
                    "ltp": live_row.get("pe_ltp"),
                    "delta": round(pe_delta, 3),
                    "theta_daily": round(pe_bs["theta_daily"], 2),
                    "canonical_symbol": pe_canon,
                    "lot_size": row_item["pe_lot_size"],
                },
            )

    return {
        "atm_strike": atm_strike,
        "recommended_ce_buy": best_ce[1] if best_ce else None,
        "recommended_pe_buy": best_pe[1] if best_pe else None,
        "ladder": ladder,
    }


def compute_spread_strategy(
    *,
    strategy_type: str,
    spot: float,
    strike_step: float,
    days_to_expiry: float,
    volatility_pct: float,
    risk_free_rate_pct: float = 6.75,
    dividend_yield_pct: float = 1.1,
    lot_size: float = 75.0,
    width_steps: int = 2,
) -> dict[str, Any]:
    """Build 2-Leg Debit Spread / Straddle / Iron Condor with net Theta savings, Max Loss/Profit & Payoff Curve."""
    st_norm = strategy_type.strip().upper()
    atm = round(spot / strike_step) * strike_step
    width = max(1, int(width_steps)) * strike_step
    t_years = max(float(days_to_expiry), 0.25) / 365.0
    sigma = max(0.01, float(volatility_pct) / 100.0)
    rate = float(risk_free_rate_pct) / 100.0
    div_y = max(0.0, float(dividend_yield_pct) / 100.0)
    lot = max(1.0, float(lot_size))

    legs: list[dict[str, Any]] = []
    if st_norm == "BEAR_PUT_SPREAD":
        k_long, k_short = atm, max(strike_step, atm - width)
        legs.append({"action": "BUY", "type": "PE", "strike": k_long})
        legs.append({"action": "SELL", "type": "PE", "strike": k_short})
        title = f"Bear Put Spread (Buy {k_long:g} PE · Sell {k_short:g} PE)"
    elif st_norm == "STRADDLE_LONG":
        legs.append({"action": "BUY", "type": "CE", "strike": atm})
        legs.append({"action": "BUY", "type": "PE", "strike": atm})
        title = f"Long ATM Straddle (Buy {atm:g} CE + PE)"
    elif st_norm == "IRON_CONDOR":
        sc, lc = atm + width, atm + 2 * width
        sp, lp = max(strike_step, atm - width), max(strike_step, atm - 2 * width)
        legs.append({"action": "SELL", "type": "CE", "strike": sc})
        legs.append({"action": "BUY", "type": "CE", "strike": lc})
        legs.append({"action": "SELL", "type": "PE", "strike": sp})
        legs.append({"action": "BUY", "type": "PE", "strike": lp})
        title = f"Iron Condor (Short {sp:g}P/{sc:g}C · Wings {lp:g}P/{lc:g}C)"
    else:
        st_norm = "BULL_CALL_SPREAD"
        k_long, k_short = atm, atm + width
        legs.append({"action": "BUY", "type": "CE", "strike": k_long})
        legs.append({"action": "SELL", "type": "CE", "strike": k_short})
        title = f"Bull Call Spread (Buy {k_long:g} CE · Sell {k_short:g} CE)"

    net_premium = 0.0  # +ve = net debit paid, -ve = net credit received
    net_delta = 0.0
    net_gamma = 0.0
    net_theta = 0.0
    net_vega = 0.0
    detailed_legs: list[dict[str, Any]] = []
    naked_theta = None

    for idx, lg in enumerate(legs):
        is_c = lg["type"] == "CE"
        sign = 1.0 if lg["action"] == "BUY" else -1.0
        bs = _bs_price_and_greeks(spot=spot, strike=lg["strike"], t_years=t_years, sigma=sigma, rate=rate, div_yield=div_y, is_call=is_c)
        if idx == 0 and lg["action"] == "BUY":
            naked_theta = abs(bs["theta_daily"])
        net_premium += sign * bs["price"]
        net_delta += sign * bs["delta"]
        net_gamma += sign * bs["gamma"]
        net_theta += sign * bs["theta_daily"]
        net_vega += sign * bs["vega_per_1pct"]
        detailed_legs.append(
            {
                "action": lg["action"],
                "type": lg["type"],
                "strike": lg["strike"],
                "fair_price": round(bs["price"], 2),
                "delta": round(sign * bs["delta"], 3),
                "theta_daily": round(sign * bs["theta_daily"], 2),
            }
        )

    theta_reduction_pct = (
        round((1.0 - abs(net_theta) / naked_theta) * 100.0, 1)
        if naked_theta and naked_theta > 1e-4 and st_norm in ("BULL_CALL_SPREAD", "BEAR_PUT_SPREAD")
        else 0.0
    )

    payoff_curve: list[dict[str, float]] = []
    min_pnl = float("inf")
    max_pnl = float("-inf")
    for step_i in range(-12, 13):
        s_px = round(spot * (1.0 + step_i * 0.008), 2)
        expiry_val = 0.0
        cur_bs_val = 0.0
        for lg in legs:
            is_c = lg["type"] == "CE"
            sign = 1.0 if lg["action"] == "BUY" else -1.0
            intrinsic = max(0.0, (s_px - lg["strike"]) if is_c else (lg["strike"] - s_px))
            expiry_val += sign * intrinsic
            bs_now = _bs_price_and_greeks(spot=s_px, strike=lg["strike"], t_years=t_years, sigma=sigma, rate=rate, div_yield=div_y, is_call=is_c)
            cur_bs_val += sign * bs_now["price"]
        exp_pnl = round((expiry_val - net_premium) * lot, 2)
        cur_pnl = round((cur_bs_val - net_premium) * lot, 2)
        min_pnl = min(min_pnl, exp_pnl)
        max_pnl = max(max_pnl, exp_pnl)
        payoff_curve.append({"spot": s_px, "expiry_pnl_lot": exp_pnl, "current_bs_pnl_lot": cur_pnl, "delta": round(net_delta, 3)})

    capital_required = round(abs(net_premium) * lot, 2) if net_premium > 0 else round(abs(min_pnl), 2)
    max_loss_val = round(abs(min_pnl), 2)
    max_profit_display = "Unlimited" if st_norm == "STRADDLE_LONG" else round(max(0.0, max_pnl), 2)
    breakeven = (
        round(atm + net_premium, 2)
        if st_norm == "BULL_CALL_SPREAD"
        else round(atm - net_premium, 2)
        if st_norm == "BEAR_PUT_SPREAD"
        else None
    )

    return {
        "strategy_type": st_norm,
        "title": title,
        "spot": round(spot, 2),
        "lot_size": lot,
        "net_debit_per_unit": round(net_premium, 2),
        "is_credit": net_premium < 0,
        "capital_required_1_lot": capital_required,
        "max_loss_1_lot": max_loss_val,
        "max_profit_1_lot": max_profit_display,
        "breakeven": breakeven,
        "theta_decay_saved_pct": max(0.0, theta_reduction_pct),
        "net_greeks": {
            "delta": round(net_delta, 3),
            "gamma": round(net_gamma, 5),
            "theta_daily": round(net_theta, 2),
            "vega_per_1pct": round(net_vega, 2),
        },
        "legs": detailed_legs,
        "payoff_curve": payoff_curve,
    }
