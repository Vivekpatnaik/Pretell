"""Unit tests for indicators, news sentiment, and advisory-only AI proposals."""

from app.adapters.ai.advisory import build_deterministic_quant_proposal
from app.domain.catalog import get_instrument_by_symbol
from app.domain.models import AnalysisHorizon, OHLCVBar, TradeStance
from app.engines.indicators import compute_indicators
from app.engines.news import score_headline_sentiment


def _sample_uptrend_bars(n: int = 60) -> list[OHLCVBar]:
    bars: list[OHLCVBar] = []
    price = 100.0
    for i in range(n):
        price += 1.2
        bars.append(
            OHLCVBar(
                time=1700000000 + i * 86400,
                open=price - 0.5,
                high=price + 1.0,
                low=price - 1.0,
                close=price,
                volume=10000.0 + i * 100,
            )
        )
    return bars


def test_compute_indicators_returns_expected_keys() -> None:
    res = compute_indicators(_sample_uptrend_bars())
    assert res["available"] is True
    snap = res["snapshot"]
    for key in (
        "last_close",
        "ema20",
        "ema50",
        "rsi14",
        "macd",
        "atr14",
        "bb_upper",
        "bb_lower",
        "support_1",
        "resistance_1",
        "trend_regime",
        "stoch_k",
        "adx14",
        "vwap",
        "psar",
        "hma20",
        "cmf20",
        "roc12",
        "ao",
        "trix15",
        "uo",
        "fib_500",
        "ema200",
        "linreg_mid",
        "chandelier_long",
        "aroon_up",
        "stoch_rsi_k",
        "chop14",
        "zscore20",
        "vi_plus",
        "market_state",
        "sma20",
        "sma50",
        "wma20",
        "dema20",
        "tema20",
        "alligator_lips",
        "camarilla_h3",
        "mom10",
        "rvi10",
        "chaikin_osc",
        "dpo20",
        "eom14",
        "mass25",
        "vol_osc",
        "kst",
        "coppock",
        "bull_power",
        "hv20",
        "stddev20",
        "squeeze_momentum",
        "squeeze_state",
        "ut_bot_stop",
        "smc_bias",
        "vp_poc",
    ):
        assert snap[key] is not None
    assert snap["ema20"] > snap["ema50"]
    assert snap["rsi14"] > 60.0
    assert "rsi14" in res["oscillators"]
    assert "cmf20" in res["oscillators"]
    assert "chop14" in res["oscillators"]
    assert "zscore20" in res["oscillators"]
    assert "kst_line" in res["oscillators"]
    assert "chaikin_osc" in res["oscillators"]
    assert "squeeze_mom" in res["oscillators"]
    assert "linreg_mid" in res["overlays"]
    assert "alligator_jaw" in res["overlays"]
    assert "ichimoku_senkou_a" in res["overlays"]
    assert "ut_bot" in res["overlays"]
    assert len(res["scoreboard"]) == 50
    assert "confluence_4in1" in res
    assert "rsi" in res["interpretations"]
    assert isinstance(res["signals"], list)


def test_all_in_one_confluence_4in1_strong_signals() -> None:
    up_res = compute_indicators(_sample_uptrend_bars(80))
    c4_up = up_res["confluence_4in1"]
    assert c4_up["signal"] == "STRONG BUY"
    assert c4_up["buy_score"] == 4
    assert any(s.get("strength") == "strong" and s["side"] == "BUY" for s in up_res["signals"])

    # Build monotonic downtrend bars to test STRONG SELL
    down_bars: list[OHLCVBar] = []
    price = 300.0
    for i in range(80):
        price -= 1.5
        down_bars.append(
            OHLCVBar(
                time=1700000000 + i * 86400,
                open=price + 0.5,
                high=price + 1.0,
                low=price - 1.0,
                close=price,
                volume=12000.0,
            )
        )
    dn_res = compute_indicators(down_bars)
    c4_dn = dn_res["confluence_4in1"]
    assert c4_dn["signal"] == "STRONG SELL"
    assert c4_dn["sell_score"] == 4
    assert any(s.get("strength") == "strong" and s["side"] == "SELL" for s in dn_res["signals"])
    assert len(dn_res["strong_signals"]) >= 1

    # Verify custom tuning parameters (e.g., EMA 50, ST 7/2.0, RSI 50/50)
    custom_res = compute_indicators(
        _sample_uptrend_bars(80),
        c4_ema_len=50,
        c4_st_period=7,
        c4_st_mult=2.0,
        c4_rsi_buy=50.0,
        c4_rsi_sell=50.0,
    )
    assert custom_res["confluence_4in1"]["params"]["ema_len"] == 50
    assert custom_res["confluence_4in1"]["params"]["rsi_buy"] == 50.0
    assert "c4_ema" in custom_res["overlays"] and "c4_supertrend" in custom_res["overlays"]


def test_compute_indicators_handles_insufficient_bars() -> None:
    res = compute_indicators(_sample_uptrend_bars(5))
    assert res["available"] is False


def test_headline_sentiment_scoring() -> None:
    label_pos, score_pos = score_headline_sentiment("Company beats earnings and surges on strong growth")
    assert label_pos == "positive"
    assert score_pos > 0

    label_neg, score_neg = score_headline_sentiment("Firm misses guidance amid investigation warning")
    assert label_neg == "negative"
    assert score_neg < 0


def test_advisory_proposal_is_always_advisory_only() -> None:
    inst = get_instrument_by_symbol("NASDAQ:AAPL")
    assert inst is not None
    ind = compute_indicators(_sample_uptrend_bars())
    proposal, provider, verdict = build_deterministic_quant_proposal(
        user_id="u1",
        instrument=inst,
        horizon=AnalysisHorizon.SWING,
        indicators_snapshot=ind["snapshot"],
        news_summary={"sentiment_score": 0.5},
        scoreboard=ind["scoreboard"],
    )
    assert provider == "quant_10y_ml"
    assert proposal.advisory_only is True
    assert proposal.stance in (TradeStance.BUY, TradeStance.SELL, TradeStance.HOLD)
    assert verdict["verdict_label"] in ("STRONG BUY", "BUY", "HOLD / WAIT", "SELL", "STRONG SELL")
    assert len(ind["scoreboard"]) >= 10
    assert "action_plan" in verdict
    if proposal.stop_loss and proposal.suggested_limit_price:
        assert proposal.stop_loss != proposal.suggested_limit_price


def test_10y_ml_trainer_and_position_sizing() -> None:
    import math
    from app.domain.models import TradingControls
    from app.engines.ml_predictor import compute_trade_action_plan, train_and_predict_10y

    # Generate ~10 years (2500 daily bars) of realistic cyclical uptrend data
    bars: list[OHLCVBar] = []
    px = 500.0
    for i in range(2500):
        step = 0.25 + 1.5 * math.sin(i / 28.0)
        px = max(50.0, px + step)
        bars.append(
            OHLCVBar(
                time=1400000000 + i * 86400,
                open=px - 0.8,
                high=px + 2.0,
                low=px - 2.0,
                close=px,
                volume=50000.0 + (i % 40) * 1200.0,
            )
        )

    ml = train_and_predict_10y(bars, AnalysisHorizon.SWING)
    assert ml["available"] is True
    assert ml["bars_trained"] == 2500
    assert ml["years_covered"] >= 6.0
    assert 0.0 <= ml["prob_up_pct"] <= 100.0
    assert 0.0 <= ml["oos_accuracy_pct"] <= 100.0
    assert "5d" in ml["horizons"]
    assert ml["optimal_hold_duration"]

    inst = get_instrument_by_symbol("NSE:RELIANCE")
    assert inst is not None
    ctrls = TradingControls(user_id="u1")

    buy_plan = compute_trade_action_plan(
        instrument=inst,
        horizon=AnalysisHorizon.SWING,
        stance_label="STRONG BUY",
        confluence_score=55,
        ml_pred=ml,
        last_close=1500.0,
        stop_loss=1440.0,
        take_profit=1608.0,
        indicators_snapshot={"rsi14": 58.0, "zscore20": 0.4, "chop14": 34.0},
        account_equity=100_000.0,
        cash_balance=100_000.0,
        held_qty=0.0,
        controls=ctrls,
    )
    assert buy_plan["recommended_quantity"] >= 1
    assert buy_plan["capital_required"] <= 10_000.0  # respects 10% max_position_pct
    assert buy_plan["short_selling"]["status"] == "NO — DO NOT SHORT"

    short_plan = compute_trade_action_plan(
        instrument=inst,
        horizon=AnalysisHorizon.INTRADAY,
        stance_label="STRONG SELL",
        confluence_score=-52,
        ml_pred={**ml, "prob_up_pct": 34.0, "expected_return_pct": -2.1},
        last_close=1500.0,
        stop_loss=1550.0,
        take_profit=1410.0,
        indicators_snapshot={"rsi14": 42.0, "zscore20": -0.6, "chop14": 35.0},
        account_equity=100_000.0,
        cash_balance=100_000.0,
        held_qty=0.0,
        controls=ctrls,
    )
    assert "INTRADAY" in short_plan["short_selling"]["status"]
    assert short_plan["recommended_quantity"] >= 1


def test_multi_strategy_scanner_ranks_intraday_and_swing_setups(monkeypatch) -> None:
    from fastapi.testclient import TestClient

    from app.adapters.market_data.router import market_data_router
    from app.domain.models import DataStatus, MarketSeriesResponse, TradingControls
    from app.engines.scanner import _SCAN_CACHE, evaluate_instrument_strategies
    from app.main import app

    inst = get_instrument_by_symbol("NSE:RELIANCE")
    assert inst is not None
    bars = _sample_uptrend_bars(120)
    ind = compute_indicators(bars)
    ctrls = TradingControls(user_id="scanner-test")

    opps = evaluate_instrument_strategies(
        inst=inst,
        daily_ind=ind,
        intraday_ind=ind,
        ml_pred={"available": True, "prob_up_pct": 66.0, "expected_return_pct": 4.2, "oos_accuracy_pct": 61.5},
        account_equity=100_000.0,
        controls=ctrls,
        requested_strategy="all",
    )
    strategies = {o["strategy"] for o in opps}
    assert "intraday_breakout" in strategies
    assert "swing_momentum" in strategies
    for o in opps:
        assert o["risk_reward"] > 0
        assert o["stop_loss"] != o["entry_price"]
        assert 0 <= o["score"] <= 95

    _SCAN_CACHE.clear()

    async def fake_ohlcv(symbol_inst, timeframe="1d", limit=180):
        return MarketSeriesResponse(
            canonical_symbol=symbol_inst.canonical_symbol,
            timeframe=timeframe,
            source="test_mock",
            status=DataStatus.OK,
            is_delayed=False,
            bars=bars,
        )

    async def fake_long(symbol_inst, period="10y", limit=1500):
        return MarketSeriesResponse(
            canonical_symbol=symbol_inst.canonical_symbol,
            timeframe="1d",
            source="test_mock",
            status=DataStatus.OK,
            is_delayed=False,
            bars=bars,
        )

    monkeypatch.setattr(market_data_router, "get_ohlcv", fake_ohlcv)
    monkeypatch.setattr(market_data_router, "get_long_ohlcv", fake_long)

    client = TestClient(app)
    res = client.get("/v1/analysis/scan", params={"country": "IN", "strategy": "intraday_breakout", "limit": 5})
    assert res.status_code == 200
    body = res.json()
    assert body["country"] == "IN"
    assert body["strategy"] == "intraday_breakout"
    assert body["opportunities_found"] >= 1
    assert "guarantees 100% profit" in body["probabilistic_disclaimer"].lower()


def test_currency_and_fx_conversion_in_ai_plan() -> None:
    from fastapi.testclient import TestClient

    from app.domain.models import TradingControls
    from app.engines.fx import build_currency_context, get_exchange_rate
    from app.engines.ml_predictor import compute_trade_action_plan
    from app.main import app

    fx_snap = {
        "available": True,
        "base": "USD",
        "source": "test_ecb",
        "as_of": "2026-12-07T00:00:00Z",
        "rates_per_usd": {"USD": 1.0, "INR": 85.0, "JPY": 150.0, "EUR": 0.92},
        "inr_per_usd": 85.0,
    }
    assert abs((get_exchange_rate("JPY", "INR", fx_snap) or 0) - (85.0 / 150.0)) < 1e-4

    ctx = build_currency_context("USD", "INR", fx_snap)
    assert ctx["instrument_symbol"] == "$"
    assert ctx["account_symbol"] == "₹"
    assert ctx["rate_inst_to_account"] == 85.0

    aapl = get_instrument_by_symbol("NASDAQ:AAPL")
    assert aapl is not None
    ctrls = TradingControls(user_id="fx-user", max_position_pct=10.0, max_order_notional=100_000.0)

    # Equity 850,000 INR (= 10,000 USD); 10% cap = 85,000 INR (= 1,000 USD) -> max 4 shares @ $220
    plan = compute_trade_action_plan(
        instrument=aapl,
        horizon=AnalysisHorizon.SWING,
        stance_label="STRONG BUY",
        confluence_score=50,
        ml_pred={"available": True, "prob_up_pct": 62.0, "expected_return_pct": 3.5, "optimal_hold_duration": "5–10 Trading Days"},
        last_close=220.0,
        stop_loss=205.0,
        take_profit=250.0,
        indicators_snapshot={"rsi14": 56.0, "zscore20": 0.2, "chop14": 35.0},
        account_equity=850_000.0,
        cash_balance=850_000.0,
        held_qty=0.0,
        controls=ctrls,
        account_currency="INR",
        fx_snapshot=fx_snap,
    )
    assert plan["recommended_quantity"] >= 1
    assert plan["capital_required_account"] is not None
    assert plan["capital_required_account"] <= 85_000.0 + 1e-3  # FX-converted 10% cap respected!
    assert plan["capital_required_usd"] == plan["capital_required"]

    client = TestClient(app)
    r_fx = client.get("/v1/market/fx-rates")
    assert r_fx.status_code == 200
    assert "INR" in r_fx.json()["currencies"]
    assert "JPY" in r_fx.json()["currencies"]


def test_confidence_checklist_mtf_and_portfolio_advisor(monkeypatch) -> None:
    import asyncio
    import math
    from fastapi.testclient import TestClient

    from app.adapters.market_data.router import market_data_router
    from app.domain.models import DataStatus, MarketSeriesResponse
    from app.engines.confidence import (
        build_pre_trade_checklist,
        compute_historical_signal_proof,
        compute_mtf_confluence,
        evaluate_held_positions_advice,
    )
    from app.main import app

    bars = _sample_uptrend_bars(120)
    cyclical_bars = [
        OHLCVBar(
            time=1700000000 + i * 86400,
            open=100.0 + 10.0 * math.sin(i / 5.0) - 0.5,
            high=100.0 + 10.0 * math.sin(i / 5.0) + 1.5,
            low=100.0 + 10.0 * math.sin(i / 5.0) - 1.5,
            close=100.0 + 10.0 * math.sin(i / 5.0),
            volume=15000.0,
        )
        for i in range(140)
    ]
    ind = compute_indicators(bars)
    proof = compute_historical_signal_proof(cyclical_bars)
    assert proof["available"] is True
    assert proof["bars_tested"] == 140
    assert proof["closed_trades"] >= 1

    async def fake_ohlcv(symbol_inst, timeframe="1d", limit=180):
        return MarketSeriesResponse(
            canonical_symbol=symbol_inst.canonical_symbol,
            timeframe=timeframe,
            source="test_mock",
            status=DataStatus.OK,
            is_delayed=False,
            bars=bars,
        )

    monkeypatch.setattr(market_data_router, "get_ohlcv", fake_ohlcv)

    inst = get_instrument_by_symbol("NSE:RELIANCE")
    assert inst is not None
    mtf = asyncio.run(compute_mtf_confluence(inst))
    assert mtf["total_checked"] == 5
    assert mtf["aligned_direction"] == "BUY"

    chk = build_pre_trade_checklist(
        indicators_snapshot=ind["snapshot"],
        stance="BUY",
        entry_price=240.0,
        stop_loss=228.0,
        take_profit=270.0,
        mtf_confluence=mtf,
        market_mood={"available": True, "mood": "RISK_ON", "label": "Risk-ON", "guidance": "Index strong"},
    )
    assert chk["clarity_score"] >= 60
    assert chk["total_checks"] >= 5

    adv = asyncio.run(
        evaluate_held_positions_advice(
            [
                {
                    "canonical_symbol": "NSE:RELIANCE",
                    "quantity": 10,
                    "avg_entry_price": 200.0,
                    "current_price": 240.0,
                    "stop_loss": None,
                    "unrealized_pnl": 400.0,
                    "unrealized_pnl_pct": 20.0,
                }
            ]
        )
    )
    assert len(adv) == 1
    assert "TRAIL SL" in adv[0]["recommendation"]

    client = TestClient(app)
    res_mood = client.get("/v1/analysis/market-mood", params={"country": "IN"})
    assert res_mood.status_code == 200
    assert res_mood.json()["mood"] in ("RISK_ON", "NEUTRAL", "RISK_OFF")

    res_adv = client.get("/v1/analysis/portfolio-advisor")
    assert res_adv.status_code == 200
    assert "positions" in res_adv.json()


def test_guided_two_agent_advisor_sizes_to_capital_and_filters_beginners(monkeypatch) -> None:
    from fastapi.testclient import TestClient

    from app.engines import guided_advisor
    from app.main import app

    async def fake_fx():
        return {"available": True, "base": "USD", "rates_per_usd": {"USD": 1.0, "INR": 90.0}, "inr_per_usd": 90.0}

    async def fake_mood(country: str):
        return {
            "available": True,
            "country": country,
            "symbol": "NSE:NIFTY50" if country == "IN" else "NYSE:SPY",
            "name": "NIFTY 50" if country == "IN" else "S&P 500",
            "price": 26000.0 if country == "IN" else 720.0,
            "currency": "INR" if country == "IN" else "USD",
            "change_pct": 0.55 if country == "IN" else -0.6,
            "mood": "RISK_ON" if country == "IN" else "RISK_OFF",
            "label": "Market Tailwind" if country == "IN" else "Market Caution",
            "guidance": "Positive trend" if country == "IN" else "Stay cautious",
        }

    async def fake_scan(**kwargs):
        return {
            "country": "IN",
            "strategy": "all",
            "scanned_count": 10,
            "opportunities_found": 4,
            "opportunities": [
                {
                    "canonical_symbol": "NSE:AXISBANK",
                    "name": "Axis Bank Ltd",
                    "exchange": "NSE",
                    "currency": "INR",
                    "currency_symbol": "₹",
                    "strategy": "swing_momentum",
                    "strategy_label": "Swing Momentum (5–15D)",
                    "action": "BUY",
                    "score": 95,
                    "entry_price": 1450.6,
                    "stop_loss": 1390.63,
                    "target_price": 1557.21,
                    "risk_reward": 1.78,
                    "suggested_qty": 10,
                    "hold_window": "5–15 Trading Days",
                    "ml_prob_up_pct": 52.7,
                    "ml_expected_return_pct": 0.8,
                    "ml_oos_accuracy_pct": 58.6,
                    "confluence_score": 93,
                    "reasons": ["Daily uptrend"],
                },
                {
                    "canonical_symbol": "NSE:MARUTI",
                    "name": "Maruti Suzuki",
                    "exchange": "NSE",
                    "currency": "INR",
                    "currency_symbol": "₹",
                    "strategy": "swing_momentum",
                    "strategy_label": "Swing Momentum (5–15D)",
                    "action": "BUY",
                    "score": 95,
                    "entry_price": 13802.0,
                    "stop_loss": 13223.15,
                    "target_price": 14831.07,
                    "risk_reward": 1.78,
                    "suggested_qty": 1,
                    "hold_window": "5–15 Trading Days",
                    "ml_prob_up_pct": 58.1,
                    "ml_expected_return_pct": 0.72,
                    "ml_oos_accuracy_pct": 46.6,
                    "confluence_score": 74,
                    "reasons": ["Daily uptrend"],
                },
                {
                    "canonical_symbol": "NSE:WEAK",
                    "name": "Weak Bearish Stock",
                    "exchange": "NSE",
                    "currency": "INR",
                    "currency_symbol": "₹",
                    "strategy": "short_breakdown",
                    "strategy_label": "Bearish / Short Breakdown",
                    "action": "SELL",
                    "score": 90,
                    "entry_price": 500.0,
                    "stop_loss": 525.0,
                    "target_price": 450.0,
                    "risk_reward": 2.0,
                    "suggested_qty": 5,
                    "hold_window": "Intraday",
                    "ml_prob_up_pct": 30.0,
                    "ml_expected_return_pct": -1.5,
                    "ml_oos_accuracy_pct": 55.0,
                    "confluence_score": -70,
                    "reasons": ["Bearish stack"],
                },
            ],
        }

    monkeypatch.setattr(guided_advisor, "get_live_fx_rates", fake_fx)
    monkeypatch.setattr(guided_advisor, "get_market_mood", fake_mood)
    monkeypatch.setattr(guided_advisor, "scan_market_opportunities", fake_scan)

    client = TestClient(app)
    res = client.post(
        "/v1/analysis/guided-advisor",
        json={
            "capital": 15000,
            "capital_currency": "INR",
            "market": "IN",
            "horizon": "swing",
            "risk_profile": "balanced",
            "goal": "steady_growth",
            "experience": "beginner",
        },
    )
    assert res.status_code == 200
    body = res.json()
    assert body["agent_1_market_study"]["mood"] == "RISK_ON"
    recs = body["agent_2_user_advisor"]["recommendations"]
    assert len(recs) == 1
    assert recs[0]["canonical_symbol"] == "NSE:AXISBANK"
    assert recs[0]["suggested_qty"] == 3  # floor((15000*0.015)/59.97)=3, <= 7500/1450.6=5
    assert recs[0]["max_loss_user"] <= 225.0
    avoid_syms = {a["canonical_symbol"] for a in body["agent_2_user_advisor"]["avoid_list"]}
    assert "NSE:MARUTI" in avoid_syms
    assert "NSE:WEAK" in avoid_syms
    assert "100% guaranteed profit" in body["honest_disclaimer"]


def test_short_term_live_pulse_bull_bear_and_unavailable(monkeypatch) -> None:
    from fastapi.testclient import TestClient

    from app.adapters.market_data.router import market_data_router
    from app.domain.models import DataStatus, MarketSeriesResponse, OHLCVBar, QuoteResponse
    from app.engines.confidence import _MOOD_CACHE
    from app.main import app

    up_bars = _sample_uptrend_bars(100)
    down_bars = [
        OHLCVBar(
            time=1700000000 + i * 300,
            open=200.0 - i * 0.8 + (0.4 if i % 4 == 0 else 0.0),
            high=200.5 - i * 0.8 + (0.6 if i % 4 == 0 else 0.0),
            low=199.0 - i * 0.8,
            close=199.4 - i * 0.8 + (0.2 if i % 4 == 0 else 0.0),
            volume=1500.0 + i * 25.0,
        )
        for i in range(100)
    ]

    mode = {"dir": "bull"}

    async def fake_quote(symbol_inst, **_kwargs):
        if mode["dir"] == "unavailable":
            return QuoteResponse(
                canonical_symbol=symbol_inst.canonical_symbol,
                asset_class=symbol_inst.asset_class,
                currency="INR",
                source="router",
                status=DataStatus.UNAVAILABLE,
            )
        px = up_bars[-1].close if mode["dir"] == "bull" else down_bars[-1].close
        return QuoteResponse(
            canonical_symbol=symbol_inst.canonical_symbol,
            asset_class=symbol_inst.asset_class,
            currency="INR",
            source="nse_india_live",
            status=DataStatus.OK,
            is_delayed=False,
            price=px,
            change_pct=1.4 if mode["dir"] == "bull" else -1.6,
        )

    async def fake_ohlcv(symbol_inst, timeframe="1d", limit=180, **_kwargs):
        if mode["dir"] == "unavailable":
            return MarketSeriesResponse(
                canonical_symbol=symbol_inst.canonical_symbol,
                timeframe=timeframe,
                source="router",
                status=DataStatus.UNAVAILABLE,
                bars=[],
                error_detail="Feed offline",
            )
        bars = up_bars if mode["dir"] == "bull" else down_bars
        return MarketSeriesResponse(
            canonical_symbol=symbol_inst.canonical_symbol,
            timeframe=timeframe,
            source="yahoo_finance",
            status=DataStatus.OK,
            is_delayed=False,
            bars=bars[-min(limit, len(bars)):],
        )

    monkeypatch.setattr(market_data_router, "get_quote", fake_quote)
    monkeypatch.setattr(market_data_router, "get_ohlcv", fake_ohlcv)
    _MOOD_CACHE.clear()

    client = TestClient(app)

    # 1. Bullish short-term on symbol + market mood
    r_bull = client.get("/v1/analysis/short-term/NSE:RELIANCE", params={"refresh": True})
    assert r_bull.status_code == 200
    st_bull = r_bull.json()
    assert st_bull["available"] is True
    assert st_bull["bias"] == "BULLISH"
    assert st_bull["composite_score"] >= 12
    assert {tf["timeframe"] for tf in st_bull["timeframes"]} == {"5m", "15m", "1h"}
    assert st_bull["data_source"] == "nse_india_live"

    r_mood = client.get("/v1/analysis/market-mood", params={"country": "IN", "refresh": True})
    assert r_mood.status_code == 200
    assert r_mood.json()["short_term"]["bias"] == "BULLISH"

    # 2. Bearish short-term
    mode["dir"] = "bear"
    r_bear = client.get("/v1/analysis/short-term/NSE:RELIANCE", params={"refresh": True})
    assert r_bear.status_code == 200
    st_bear = r_bear.json()
    assert st_bear["available"] is True
    assert st_bear["bias"] == "BEARISH"
    assert st_bear["composite_score"] <= -12

    # 3. Unavailable bars -> honest UNAVAILABLE, zero fake data
    mode["dir"] = "unavailable"
    r_unavail = client.get("/v1/analysis/short-term/NSE:RELIANCE", params={"refresh": True})
    assert r_unavail.status_code == 200
    st_u = r_unavail.json()
    assert st_u["available"] is False
    assert st_u["bias"] == "UNAVAILABLE"
    assert st_u["price"] is None


def test_live_quote_sync_and_intraday_ml_prediction(monkeypatch) -> None:
    from fastapi.testclient import TestClient

    from app.adapters.market_data.router import market_data_router
    from app.domain.models import DataStatus, MarketSeriesResponse, QuoteResponse
    from app.engines.ml_predictor import sync_bars_with_live_quote, train_and_predict_intraday
    from app.main import app

    base_bars = _sample_uptrend_bars(100)
    live_q = QuoteResponse(
        canonical_symbol="NSE:RELIANCE",
        asset_class=get_instrument_by_symbol("NSE:RELIANCE").asset_class,
        currency="INR",
        source="nse_india_live",
        status=DataStatus.OK,
        is_delayed=False,
        price=1342.5,
        day_high=1346.0,
        day_low=1315.0,
    )
    synced = sync_bars_with_live_quote(base_bars, live_q)
    assert synced[-1].close == 1342.5
    assert base_bars[-1].close != 1342.5  # original list not mutated

    intraday_res = train_and_predict_intraday(base_bars, live_price=1342.5)
    assert intraday_res["available"] is True
    assert intraday_res["live_spot"] == 1342.5
    assert "1h" in intraday_res["horizons"]
    assert intraday_res["predicted_price"] > 0

    insufficient = train_and_predict_intraday(base_bars[:20], live_price=1342.5)
    assert insufficient["available"] is False

    # End-to-end /v1/analysis/propose anchors live_spot to real live quote & attaches intraday ML
    async def fake_quote(symbol_inst, **_kwargs):
        return QuoteResponse(
            canonical_symbol=symbol_inst.canonical_symbol,
            asset_class=symbol_inst.asset_class,
            currency="INR",
            source="nse_india_live",
            status=DataStatus.OK,
            is_delayed=False,
            price=1342.5,
        )

    async def fake_ohlcv(symbol_inst, timeframe="1d", limit=180, **_kwargs):
        return MarketSeriesResponse(
            canonical_symbol=symbol_inst.canonical_symbol,
            timeframe=timeframe,
            source="yahoo_finance",
            status=DataStatus.OK,
            is_delayed=False,
            bars=base_bars[-min(limit, len(base_bars)):],
        )

    async def fake_long(symbol_inst, period="10y", limit=2600, **_kwargs):
        return MarketSeriesResponse(
            canonical_symbol=symbol_inst.canonical_symbol,
            timeframe="1d",
            source="yahoo_finance",
            status=DataStatus.OK,
            is_delayed=False,
            bars=base_bars,
        )

    monkeypatch.setattr(market_data_router, "get_quote", fake_quote)
    monkeypatch.setattr(market_data_router, "get_ohlcv", fake_ohlcv)
    monkeypatch.setattr(market_data_router, "get_long_ohlcv", fake_long)

    client = TestClient(app)
    res = client.post(
        "/v1/analysis/propose",
        json={"canonical_symbol": "NSE:RELIANCE", "horizon": "swing", "timeframe": "1d", "refresh": True},
    )
    assert res.status_code == 200
    body = res.json()
    ml = body["ml_prediction"]
    assert ml["available"] is True
    assert ml["live_spot"] == 1342.5
    assert ml["predicted_target_price"] > 0
    assert ml["intraday"]["available"] is True
    assert ml["intraday"]["live_spot"] == 1342.5




