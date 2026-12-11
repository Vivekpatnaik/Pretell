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
from app.engines.options import (
    analyze_option_chain_records,
    compute_black_scholes_analysis,
    compute_spread_strategy,
    compute_strike_ladder_and_sweet_spot,
    get_sebi_expiry_context,
    solve_implied_volatility,
)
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


def test_india_fno_sebi_calendar_chain_ladder_and_spreads(monkeypatch) -> None:
    from app.adapters.market_data.router import market_data_router
    import app.routers.analysis as analysis_router

    # Tuesday 2026-06-30 09:40 UTC == 15:10 IST (Monthly + Weekly Tuesday Expiry & 3:00-3:30 PM VWAP window)
    tue_expiry_utc = datetime(2026, 6, 30, 9, 40, tzinfo=timezone.utc)
    nifty_ctx = get_sebi_expiry_context("NIFTY", now_utc=tue_expiry_utc)
    bnf_ctx = get_sebi_expiry_context("BANKNIFTY", now_utc=tue_expiry_utc)
    sensex_ctx = get_sebi_expiry_context("SENSEX", now_utc=tue_expiry_utc)

    assert nifty_ctx["expiry_cycle"] == "WEEKLY_TUESDAY"
    assert nifty_ctx["is_expiry_day"] is True
    assert nifty_ctx["in_vwap_settlement_window"] is True
    assert bnf_ctx["expiry_cycle"] == "MONTHLY_LAST_TUESDAY"
    assert bnf_ctx["is_expiry_day"] is True
    assert bnf_ctx["in_vwap_settlement_window"] is True
    assert sensex_ctx["expiry_cycle"] == "WEEKLY_THURSDAY"
    assert sensex_ctx["next_expiry_date"] == "2026-07-02"
    assert sensex_ctx["is_expiry_day"] is False

    # Option Chain PCR, Max OI walls & Max Pain
    fake_records = [
        {"strikePrice": 24400, "CE": {"openInterest": 10000}, "PE": {"openInterest": 95000}},
        {"strikePrice": 24500, "CE": {"openInterest": 25000}, "PE": {"openInterest": 45000}},
        {"strikePrice": 24600, "CE": {"openInterest": 85000}, "PE": {"openInterest": 15000}},
    ]
    chain = analyze_option_chain_records(fake_records, spot=24510.0)
    assert chain["available"] is True
    assert chain["pcr"] == 1.29
    assert "BULLISH" in chain["pcr_signal"]
    assert chain["max_call_oi_strike"] == 24600.0
    assert chain["max_put_oi_strike"] == 24400.0
    assert chain["max_pain_strike"] == 24500.0

    # Strike Ladder & Delta 0.50-0.65 Sweet Spot
    ladder_res = compute_strike_ladder_and_sweet_spot(
        spot=24510.0,
        strike_step=50.0,
        days_to_expiry=6.0,
        volatility_pct=15.0,
        chain_by_strike=chain["by_strike"],
    )
    assert ladder_res["atm_strike"] == 24500.0
    assert len(ladder_res["ladder"]) == 9
    assert 0.50 <= ladder_res["recommended_ce_buy"]["delta"] <= 0.68
    assert 0.50 <= abs(ladder_res["recommended_pe_buy"]["delta"]) <= 0.68

    # 2-Leg Debit Spread & Theta Decay Savings
    bull_spread = compute_spread_strategy(
        strategy_type="BULL_CALL_SPREAD",
        spot=24500.0,
        strike_step=50.0,
        days_to_expiry=5.0,
        volatility_pct=16.0,
        lot_size=75.0,
        width_steps=2,
    )
    assert bull_spread["strategy_type"] == "BULL_CALL_SPREAD"
    assert bull_spread["theta_decay_saved_pct"] > 0.0
    assert bull_spread["max_loss_1_lot"] > 0.0
    assert isinstance(bull_spread["max_profit_1_lot"], float)
    assert len(bull_spread["payoff_curve"]) == 25

    ic_spread = compute_spread_strategy(
        strategy_type="IRON_CONDOR",
        spot=24500.0,
        strike_step=50.0,
        days_to_expiry=5.0,
        volatility_pct=16.0,
        lot_size=75.0,
        width_steps=2,
    )
    assert ic_spread["is_credit"] is True
    assert len(ic_spread["legs"]) == 4

    # HTTP Endpoint tests: /v1/analysis/options/india-desk & /v1/analysis/options/spread
    async def fake_quote(symbol_inst):
        return QuoteResponse(
            canonical_symbol=symbol_inst.canonical_symbol,
            asset_class=symbol_inst.asset_class,
            currency=symbol_inst.currency,
            source="test_mock",
            status=DataStatus.OK,
            is_delayed=False,
            price=24525.0,
        )

    async def fake_ohlcv(symbol_inst, timeframe="1d", limit=180):
        pxs = [24200.0 + i * 5.5 for i in range(60)]
        return MarketSeriesResponse(
            canonical_symbol=symbol_inst.canonical_symbol,
            timeframe=timeframe,
            source="test_mock",
            status=DataStatus.OK,
            is_delayed=False,
            bars=_make_bars(pxs),
        )

    async def fake_vix():
        return {"available": True, "value": 15.2, "change_pct": -1.4, "regime": "NORMAL_VOL", "guidance": "Normal VIX"}

    async def fake_chain(nse_symbol, spot, **kwargs):
        return {"available": False, "reason": "NSE blocked in offline test"}

    async def fake_ensure_master(force=False):
        return {"loaded_at": 1.0, "by_canonical": {}, "by_underlying": {}, "nse_equities": set(), "source": "test_mock"}

    monkeypatch.setattr(market_data_router, "get_quote", fake_quote)
    monkeypatch.setattr(market_data_router, "get_ohlcv", fake_ohlcv)
    monkeypatch.setattr(analysis_router, "fetch_india_vix", fake_vix)
    monkeypatch.setattr(analysis_router, "fetch_nse_option_chain_safe", fake_chain)
    monkeypatch.setattr(analysis_router, "ensure_fno_master_loaded", fake_ensure_master)
    import app.engines.india_fno_master as fno_master
    import app.routers.trading as trading_router
    monkeypatch.setattr(fno_master, "ensure_fno_master_loaded", fake_ensure_master)
    monkeypatch.setattr(trading_router, "ensure_fno_master_loaded", fake_ensure_master)

    client = TestClient(app)

    r_desk = client.get("/v1/analysis/options/india-desk", params={"underlying": "NIFTY"})
    assert r_desk.status_code == 200
    desk = r_desk.json()
    assert desk["underlying"] == "NIFTY"
    assert desk["spot"] == 24525.0
    assert desk["india_vix"]["value"] == 15.2
    assert desk["option_chain"]["available"] is False
    assert desk["strike_ladder"]["atm_strike"] == 24500.0
    assert desk["spread_preview"]["theta_decay_saved_pct"] > 0
    assert desk["strike_ladder"]["recommended_ce_buy"]["canonical_symbol"].startswith("NFO:NIFTY_")

    # Universe endpoint includes both NSE & BSE indices
    r_uni = client.get("/v1/analysis/options/fno-universe")
    assert r_uni.status_code == 200
    syms = {(u["exchange"], u["symbol"]) for u in r_uni.json()["underlyings"]}
    assert ("NSE", "NIFTY") in syms
    assert ("NSE", "MIDCPNIFTY") in syms
    assert ("BSE", "SENSEX") in syms
    assert ("BSE", "BANKEX") in syms

    # Dynamic NFO & BFO Option Instrument resolution & Paper Options Buying (lot-aligned)
    nifty_opt = get_instrument_by_symbol("NFO:NIFTY_20261215_24500_CE")
    sensex_opt = get_instrument_by_symbol("BFO:SENSEX_20261217_81000_PE")
    assert nifty_opt is not None and nifty_opt.lot_size == 75.0
    assert sensex_opt is not None and sensex_opt.lot_size == 20.0

    # Mock live option quote for NFO MARKET order & UNAVAILABLE for BFO (honest unauth BSE)
    async def fake_opt_quote(inst, force_refresh=False):
        if inst.exchange == "NFO":
            return QuoteResponse(
                canonical_symbol=inst.canonical_symbol,
                asset_class=inst.asset_class,
                currency="INR",
                source="nse_v3_test",
                status=DataStatus.OK,
                is_delayed=False,
                price=185.5,
            )
        if inst.exchange == "BFO":
            return QuoteResponse(
                canonical_symbol=inst.canonical_symbol,
                asset_class=inst.asset_class,
                currency="INR",
                source="option_quote",
                status=DataStatus.UNAVAILABLE,
                error_detail="BSE live LTP requires broker auth",
            )
        return await fake_quote(inst)

    monkeypatch.setattr(market_data_router, "get_quote", fake_opt_quote)

    # Buy 1 lot (75 qty) NIFTY CE MARKET
    r_buy_nse = client.post(
        "/v1/trading/orders",
        json={
            "user_id": "opt-buyer-test",
            "order": {
                "canonical_symbol": "NFO:NIFTY_20261215_24500_CE",
                "mode": "paper",
                "side": "BUY",
                "order_type": "MARKET",
                "quantity": 75,
                "idempotency_key": "idem-nse-opt-buy-1",
            },
        },
    )
    assert r_buy_nse.status_code == 200
    assert r_buy_nse.json()["status"] == "filled"
    assert r_buy_nse.json()["avg_fill_price"] == 185.5

    # Buy 1 lot (20 qty) SENSEX PE LIMIT (BSE)
    r_buy_bse = client.post(
        "/v1/trading/orders",
        json={
            "user_id": "opt-buyer-test",
            "order": {
                "canonical_symbol": "BFO:SENSEX_20261217_81000_PE",
                "mode": "paper",
                "side": "BUY",
                "order_type": "LIMIT",
                "quantity": 20,
                "limit_price": 240.0,
                "idempotency_key": "idem-bse-opt-buy-1",
            },
        },
    )
    assert r_buy_bse.status_code == 200
    assert r_buy_bse.json()["status"] == "filled"
    assert r_buy_bse.json()["quantity"] == 20

    # Non-lot multiple (e.g. 50 for NIFTY lot 75) must be rejected by RiskEngine
    r_bad_lot = client.post(
        "/v1/trading/orders",
        json={
            "user_id": "opt-buyer-test",
            "order": {
                "canonical_symbol": "NFO:NIFTY_20261215_24500_CE",
                "mode": "paper",
                "side": "BUY",
                "order_type": "LIMIT",
                "quantity": 50,
                "limit_price": 180.0,
                "idempotency_key": "idem-nse-opt-bad-lot",
            },
        },
    )
    assert r_bad_lot.status_code == 200
    assert r_bad_lot.json()["status"] == "rejected"

    r_spread = client.post(
        "/v1/analysis/options/spread",
        json={"underlying": "SENSEX", "spot": 80500.0, "strategy_type": "BEAR_PUT_SPREAD", "width_steps": 2},
    )
    assert r_spread.status_code == 200
    sb = r_spread.json()
    assert sb["strategy_type"] == "BEAR_PUT_SPREAD"
    assert sb["lot_size"] == 20.0
    assert sb["theta_decay_saved_pct"] > 0


def test_nse_stock_options_universe_desk_and_spreads(monkeypatch) -> None:
    from app.adapters.market_data.router import market_data_router
    import app.routers.analysis as analysis_router

    async def fake_quote(symbol_inst, **_kwargs):
        px = 31.0 if symbol_inst.exchange == "NFO" else 1325.0
        return QuoteResponse(
            canonical_symbol=symbol_inst.canonical_symbol,
            asset_class=symbol_inst.asset_class,
            currency="INR",
            source="test_mock",
            status=DataStatus.OK,
            is_delayed=False,
            price=px,
        )

    async def fake_ohlcv(symbol_inst, timeframe="1d", limit=180, **_kwargs):
        pxs = [1280.0 + (i % 10) * 5.0 for i in range(60)]
        return MarketSeriesResponse(
            canonical_symbol=symbol_inst.canonical_symbol,
            timeframe=timeframe,
            source="test_mock",
            status=DataStatus.OK,
            is_delayed=False,
            bars=_make_bars(pxs),
        )

    async def fake_vix():
        return {"available": True, "value": 14.8, "change_pct": -0.5, "regime": "NORMAL_VOL", "guidance": "Normal"}

    async def fake_equity_chain(sym, spot, **_kwargs):
        return {
            "available": True,
            "source": "nse_v3_live",
            "expiry_used": "31-Dec-2026",
            "expiry_dates": ["31-Dec-2026", "28-Jan-2027"],
            "total_ce_oi": 120000,
            "total_pe_oi": 156000,
            "pcr": 1.3,
            "pcr_signal": "BULLISH",
            "max_call_oi_strike": 1350.0,
            "max_put_oi_strike": 1300.0,
            "max_pain_strike": 1325.0,
            "by_strike": {
                1300.0: {"ce_oi": 15000, "pe_oi": 80000, "ce_ltp": 48.0, "pe_ltp": 19.5},
                1325.0: {"ce_oi": 25000, "pe_oi": 30000, "ce_ltp": 31.0, "pe_ltp": 28.0},
                1350.0: {"ce_oi": 75000, "pe_oi": 12000, "ce_ltp": 18.0, "pe_ltp": 46.5},
            },
        }

    async def fake_contracts_empty(underlying, exchange="NSE", expiry_iso=None):
        return {
            "available": False,
            "expiries": [],
            "selected_expiry": None,
            "lot_size": 500,
            "contracts_by_strike": {},
        }

    monkeypatch.setattr(market_data_router, "get_quote", fake_quote)
    monkeypatch.setattr(market_data_router, "get_ohlcv", fake_ohlcv)
    monkeypatch.setattr(analysis_router, "fetch_india_vix", fake_vix)
    monkeypatch.setattr(analysis_router, "fetch_nse_option_chain_safe", fake_equity_chain)
    monkeypatch.setattr(analysis_router, "get_contracts_for_underlying", fake_contracts_empty)

    client = TestClient(app)

    # 1. Filtered NSE Stock Options universe
    r_uni = client.get("/v1/analysis/options/fno-universe", params={"exchange": "NSE", "asset_type": "EQUITY"})
    assert r_uni.status_code == 200
    uni_body = r_uni.json()
    assert uni_body["stocks_count"] >= 60
    assert uni_body["indices_count"] == 0
    assert any(u["symbol"] == "RELIANCE" and u["lot_size"] == 500 for u in uni_body["underlyings"])

    # 2. NSE Stock Options Desk builds expiries & strike ladder for RELIANCE cleanly
    r_desk = client.get("/v1/analysis/options/india-desk", params={"underlying": "RELIANCE", "exchange": "NSE"})
    assert r_desk.status_code == 200
    desk = r_desk.json()
    assert desk["underlying"] == "RELIANCE"
    assert desk["asset_type"] == "EQUITY"
    assert desk["fno_segment"] == "NFO"
    assert desk["sebi_expiry"]["lot_size"] == 500
    assert len(desk["expiries"]) == 2
    assert desk["selected_expiry"] == "2026-12-31"
    ce_canon = desk["strike_ladder"]["recommended_ce_buy"]["canonical_symbol"]
    assert ce_canon.startswith("NFO:RELIANCE_20261231_")

    # 3. Stock Option Spread must use RELIANCE parameters (lot 500, spot ~1325), NOT fallback to NIFTY!
    r_spread = client.post(
        "/v1/analysis/options/spread",
        json={"underlying": "RELIANCE", "strategy_type": "BULL_CALL_SPREAD", "width_steps": 1},
    )
    assert r_spread.status_code == 200
    sp = r_spread.json()
    assert sp["spot"] == 1325.0
    assert sp["lot_size"] == 500.0
    assert 1200.0 <= sp["legs"][0]["strike"] <= 1400.0

    # 4. Buying RELIANCE Stock Option (1 lot = 500 qty)
    r_buy_stk = client.post(
        "/v1/trading/orders",
        json={
            "user_id": "opt-stock-buyer-test",
            "order": {
                "canonical_symbol": ce_canon,
                "mode": "paper",
                "side": "BUY",
                "order_type": "LIMIT",
                "quantity": 500,
                "limit_price": 32.0,
                "idempotency_key": "idem-nse-stock-opt-buy-1",
            },
        },
    )
    assert r_buy_stk.status_code == 200
    assert r_buy_stk.json()["status"] == "filled"
    assert r_buy_stk.json()["quantity"] == 500

