"""Black-Scholes-Merton Options Fair Value, Greeks, Implied Volatility & Delta-Neutral Engine."""

from __future__ import annotations

import math
from typing import Any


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
