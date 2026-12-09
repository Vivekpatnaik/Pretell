"""Tests for Institutional Quant Engines: Regime Filter, Half-Kelly Sizing, TWAP Slicer, Pairs Stat-Arb, and Black-Scholes Options."""

from __future__ import annotations

import math
from datetime import datetime, timedelta, timezone

from fastapi.testclient import TestClient

from app.domain.catalog import get_instrument_by_symbol
from app.domain.models import (
    AnalysisHorizon,
    DataStatus,
    MarketSeriesResponse,
    OHLCVBar,
    OrderSide,
    OrderType,
    QuoteResponse,
    TradingControls,
)
from app.engines.indicators import compute_indicators
from app.engines.ml_predictor import compute_trade_action_plan
from app.engines.options import compute_black_scholes_analysis, solve_implied_volatility
from app.engines.pairs import compute_pair_analytics
from app.engines.twap import build_twap_schedule
from app.main import app


def _make_bars(closes: list[float], spread_frac: float = 0.01) -> list[OHLCVBar]:
    base = datetime(2025, 1, 1, tzinfo=timezone.utc)
    out: list[OHLCVBar] = []
    for i, c in enumerate(closes):
        out.append(
            OHLCVBar(
                time=int((base + timedelta(days=i)).timestamp()),
                open=c * (1.0 - spread_frac * 0.3),
                high=c * (1.0 + spread_frac),
                low=c * (1.0 - spread_frac),
                close=c,
                volume=100_000.0 + i * 500.0,
            )
        )
    return out


def test_regime_model_probabilities_and_gate() -> None:
    # Smooth trend bars -> trending regime with normalized probabilities summing ~100
    trend_closes = [100.0 * (1.005 ** i) for i in range(120)]
    ind_open = compute_indicators(_make_bars(trend_closes, spread_frac=0.008), regime_gate=False)
    reg = ind_open["regime"]
    assert reg["state"] in ("TRENDING_BULL", "TRENDING_BEAR", "SIDEWAYS_CHOP", "HIGH_VOL_CRASH")
    prob_sum = sum(reg["state_probs"].values())
    assert 99.0 <= prob_sum <= 101.0

    # Force a choppy mean-reverting series with wide high/low bars
    chop_closes = [100.0 + (2.5 if i % 2 == 0 else -2.5) for i in range(120)]
    ind_gated = compute_indicators(_make_bars(chop_closes, spread_frac=0.05), regime_gate=True)
    assert ind_gated["regime"]["regime_gate_active"] is True
    assert ind_gated["confluence_4in1"]["params"]["regime_gate"] is True


def test_half_kelly_sizing_mode_respects_risk_caps() -> None:
    inst = get_instrument_by_symbol("NSE:RELIANCE")
    assert inst is not None
    ctrls = TradingControls(user_id="kelly-user", max_position_pct=10.0, max_order_notional=100_000.0)
    ml = {"available": True, "prob_up_pct": 68.0, "expected_return_pct": 4.0, "optimal_hold_duration": "5–10 Trading Days"}

    plan_risk = compute_trade_action_plan(
        instrument=inst,
        horizon=AnalysisHorizon.SWING,
        stance_label="STRONG BUY",
        confluence_score=65,
        ml_pred=ml,
        last_close=1500.0,
        stop_loss=1440.0,
        take_profit=1620.0,
        indicators_snapshot={"rsi14": 60.0, "zscore20": 0.4, "chop14": 34.0},
        account_equity=500_000.0,
        cash_balance=500_000.0,
        held_qty=0.0,
        controls=ctrls,
        sizing_mode="risk_budget",
    )
    plan_kelly = compute_trade_action_plan(
        instrument=inst,
        horizon=AnalysisHorizon.SWING,
        stance_label="STRONG BUY",
        confluence_score=65,
        ml_pred=ml,
        last_close=1500.0,
        stop_loss=1440.0,
        take_profit=1620.0,
        indicators_snapshot={"rsi14": 60.0, "zscore20": 0.4, "chop14": 34.0},
        account_equity=500_000.0,
        cash_balance=500_000.0,
        held_qty=0.0,
        controls=ctrls,
        sizing_mode="half_kelly",
    )
    assert plan_risk["kelly_analysis"]["sizing_mode"] == "risk_budget"
    assert plan_kelly["kelly_analysis"]["sizing_mode"] == "half_kelly"
    assert plan_kelly["kelly_analysis"]["kelly_full_pct"] > 0
    assert plan_kelly["kelly_analysis"]["half_kelly_pct"] <= 10.0
    assert plan_kelly["capital_required"] <= 50_000.0  # capped at 10% of 500,000


def test_pairs_statistical_arbitrage_detects_divergence_and_backtests() -> None:
    # Build two correlated series that oscillate smoothly, then A diverges sharply higher at the end
    closes_b = [1000.0 + 18.0 * math.sin(i * 0.25) + 1.2 * i for i in range(110)]
    closes_a = [2000.0 + 36.0 * math.sin(i * 0.25) + 2.4 * i + 28.0 * math.sin(i * 0.7) for i in range(110)]
    closes_a[-1] = closes_a[-1] * 1.12  # +12% sudden idiosyncratic divergence

    bars_a = _make_bars(closes_a)
    bars_b = _make_bars(closes_b)
    res = compute_pair_analytics(
        bars_a=bars_a,
        bars_b=bars_b,
        symbol_a="NSE:HDFCBANK",
        symbol_b="NSE:ICICIBANK",
        lookback=110,
        z_entry=2.0,
        z_exit=0.5,
    )
    assert res["available"] is True
    assert res["current_zscore"] >= 2.0
    assert res["direction"] == "SHORT_SPREAD"
    assert "SHORT HDFCBANK" in res["signal"]
    assert res["hedge_ratio_beta"] > 0
    assert len(res["series"]) >= 30


def test_black_scholes_put_call_parity_iv_recovery_and_mispricing() -> None:
    spot = 24000.0
    strike = 24000.0
    dte = 30.0
    vol_pct = 18.0
    rate_pct = 6.75

    call_res = compute_black_scholes_analysis(
        spot=spot,
        strike=strike,
        days_to_expiry=dte,
        volatility_pct=vol_pct,
        risk_free_rate_pct=rate_pct,
        option_type="CE",
        lot_size=75.0,
    )
    put_res = compute_black_scholes_analysis(
        spot=spot,
        strike=strike,
        days_to_expiry=dte,
        volatility_pct=vol_pct,
        risk_free_rate_pct=rate_pct,
        option_type="PE",
        lot_size=75.0,
    )
    # Put-Call Parity: C - P = S - K * e^(-rT)
    t = dte / 365.0
    rhs = spot - strike * math.exp(-(rate_pct / 100.0) * t)
    assert abs((call_res["fair_value"] - put_res["fair_value"]) - rhs) < 0.25
    assert 0.45 <= call_res["greeks"]["delta"] <= 0.65
    assert -0.55 <= put_res["greeks"]["delta"] <= -0.35

    # Round-trip Implied Volatility solver accuracy
    recovered_iv = solve_implied_volatility(
        market_price=call_res["fair_value"],
        spot=spot,
        strike=strike,
        t_years=t,
        rate=rate_pct / 100.0,
        div_yield=0.0,
        is_call=True,
    )
    assert recovered_iv is not None
    assert abs(recovered_iv - vol_pct) < 0.1

    # Mispricing flag when option LTP is 20% above fair value
    overpriced = compute_black_scholes_analysis(
        spot=spot,
        strike=strike,
        days_to_expiry=dte,
        volatility_pct=vol_pct,
        risk_free_rate_pct=rate_pct,
        option_type="CE",
        market_price=call_res["fair_value"] * 1.20,
        lot_size=75.0,
    )
    assert "OVERPRICED" in overpriced["edge_verdict"]
    assert overpriced["implied_volatility_pct"] > vol_pct


def test_twap_slicer_schedule_and_http_endpoints(monkeypatch) -> None:
    from app.adapters.market_data.router import market_data_router

    inst = get_instrument_by_symbol("NSE:RELIANCE")
    assert inst is not None

    sched = build_twap_schedule(
        instrument=inst,
        side=OrderSide.BUY,
        order_type=OrderType.MARKET,
        total_quantity=10,
        slices=4,
        duration_minutes=30,
        reference_price=1500.0,
    )
    assert sched["slices_count"] == 4
    assert sum(s["quantity"] for s in sched["schedule"]) == 10
    assert sched["est_slippage_reduction_bps"] > 0

    async def fake_quote(symbol_inst):
        return QuoteResponse(
            canonical_symbol=symbol_inst.canonical_symbol,
            asset_class=symbol_inst.asset_class,
            currency=symbol_inst.currency,
            source="test_mock",
            status=DataStatus.OK,
            is_delayed=False,
            price=1500.0,
        )

    async def fake_ohlcv(symbol_inst, timeframe="1d", limit=180):
        pxs = [1400.0 + i * 1.5 for i in range(120)]
        return MarketSeriesResponse(
            canonical_symbol=symbol_inst.canonical_symbol,
            timeframe=timeframe,
            source="test_mock",
            status=DataStatus.OK,
            is_delayed=False,
            bars=_make_bars(pxs),
        )

    monkeypatch.setattr(market_data_router, "get_quote", fake_quote)
    monkeypatch.setattr(market_data_router, "get_ohlcv", fake_ohlcv)

    client = TestClient(app)

    # 1. Options Pricer endpoint auto-fetches spot & HV from symbol
    r_opt = client.post(
        "/v1/analysis/options/pricer",
        json={
            "canonical_symbol": "NSE:RELIANCE",
            "strike": 1500.0,
            "days_to_expiry": 15.0,
            "option_type": "CE",
            "lot_size": 250.0,
        },
    )
    assert r_opt.status_code == 200
    assert r_opt.json()["fair_value"] > 0
    assert r_opt.json()["delta_neutral_hedge"]["hedge_units_per_1_lot"] < 0

    # 2. Pairs endpoint
    r_pair = client.get(
        "/v1/analysis/pairs/analyze",
        params={"symbol_a": "NSE:HDFCBANK", "symbol_b": "NSE:ICICIBANK", "lookback": 90},
    )
    assert r_pair.status_code == 200
    assert r_pair.json()["available"] is True

    # 3. TWAP Paper Execution endpoint
    r_twap = client.post(
        "/v1/trading/orders/twap",
        json={
            "user_id": "twap-test-user",
            "canonical_symbol": "NSE:RELIANCE",
            "mode": "paper",
            "side": "BUY",
            "order_type": "MARKET",
            "total_quantity": 8,
            "slices": 4,
            "duration_minutes": 20,
            "idempotency_key": "idem-twap-paper-run-1",
            "execute_now": True,
        },
    )
    assert r_twap.status_code == 200
    twap_body = r_twap.json()
    assert twap_body["executed"] is True
    assert len(twap_body["executed_orders"]) == 4
    assert all(o["status"] == "filled" for o in twap_body["executed_orders"])
