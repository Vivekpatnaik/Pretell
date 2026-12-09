"""Tests for backtesting, risk engine, paper trading, idempotency, kill switch, and live-mode locks."""

import asyncio
from fastapi.testclient import TestClient

from app.core.state import TradingStateManager
from app.domain.catalog import get_instrument_by_symbol
from app.domain.models import ExecutionMode, OHLCVBar, OrderRequest, OrderSide, OrderType
from app.engines.backtester import (
    STRATEGY_CATALOG,
    compare_backtest_strategies,
    run_backtest,
)
from app.main import app


def _oscillating_bars(n: int = 80) -> list[OHLCVBar]:
    bars: list[OHLCVBar] = []
    for i in range(n):
        wave = 100.0 + (i % 15) * 1.5 - (i % 7) * 0.8
        bars.append(
            OHLCVBar(
                time=1700000000 + i * 86400,
                open=wave - 0.5,
                high=wave + 1.2,
                low=wave - 1.2,
                close=wave,
                volume=5000.0,
            )
        )
    return bars


def test_backtest_strategies_produce_metrics_and_equity_curve() -> None:
    bars = _oscillating_bars()
    for strat in ("ema_crossover", "rsi_mean_reversion", "bollinger_breakout"):
        res = run_backtest(bars=bars, strategy_name=strat, initial_capital=100_000.0)
        assert res["available"] is True
        assert len(res["equity_curve"]) == len(bars)
        assert "sharpe_ratio" in res["metrics"]
        assert "max_drawdown_pct" in res["metrics"]


def test_paper_order_lifecycle_and_pnl() -> None:
    mgr = TradingStateManager()
    inst = get_instrument_by_symbol("NSE:RELIANCE")
    assert inst is not None

    buy = OrderRequest(
        canonical_symbol="NSE:RELIANCE",
        mode=ExecutionMode.PAPER,
        side=OrderSide.BUY,
        order_type=OrderType.LIMIT,
        quantity=10,
        limit_price=2500.0,
        idempotency_key="idem-buy-0001",
    )
    buy_res = asyncio.run(mgr.submit_order(user_id="trader-1", order=buy, instrument=inst))
    assert buy_res["status"] == "filled"
    assert buy_res["filled_quantity"] == 10

    acct_after_buy = mgr.paper_broker.get_account("trader-1")
    assert acct_after_buy.cash_balance == 1_000_000.0 - 25_000.0
    assert acct_after_buy.positions["NSE:RELIANCE"].quantity == 10

    sell = OrderRequest(
        canonical_symbol="NSE:RELIANCE",
        mode=ExecutionMode.PAPER,
        side=OrderSide.SELL,
        order_type=OrderType.LIMIT,
        quantity=10,
        limit_price=2600.0,
        idempotency_key="idem-sell-0001",
    )
    sell_res = asyncio.run(mgr.submit_order(user_id="trader-1", order=sell, instrument=inst))
    assert sell_res["status"] == "filled"

    acct_after_sell = mgr.paper_broker.get_account("trader-1")
    assert acct_after_sell.cash_balance == 1_001_000.0
    assert acct_after_sell.realized_pnl == 1_000.0


def test_idempotency_prevents_duplicate_execution() -> None:
    mgr = TradingStateManager()
    inst = get_instrument_by_symbol("NASDAQ:AAPL")
    assert inst is not None

    req = OrderRequest(
        canonical_symbol="NASDAQ:AAPL",
        mode=ExecutionMode.PAPER,
        side=OrderSide.BUY,
        order_type=OrderType.LIMIT,
        quantity=5,
        limit_price=200.0,
        idempotency_key="idem-unique-12345",
    )
    first = asyncio.run(mgr.submit_order(user_id="trader-2", order=req, instrument=inst))
    second = asyncio.run(mgr.submit_order(user_id="trader-2", order=req, instrument=inst))
    assert first["id"] == second["id"]
    assert first["idempotent_replay"] is False
    assert second["idempotent_replay"] is True
    assert mgr.paper_broker.get_account("trader-2").cash_balance == 999_000.0


def test_risk_engine_blocks_concentration_notional_and_kill_switch() -> None:
    mgr = TradingStateManager()
    inst = get_instrument_by_symbol("NASDAQ:AAPL")
    assert inst is not None

    # Exceeds default max_order_notional (100,000) and max_position_pct (10%)
    oversized = OrderRequest(
        canonical_symbol="NASDAQ:AAPL",
        mode=ExecutionMode.PAPER,
        side=OrderSide.BUY,
        order_type=OrderType.LIMIT,
        quantity=1000,
        limit_price=200.0,
        idempotency_key="idem-oversized-1",
    )
    rej = asyncio.run(mgr.submit_order(user_id="trader-3", order=oversized, instrument=inst))
    assert rej["status"] == "rejected"
    assert any("max_order_notional" in r for r in rej["risk_check"]["reasons"])

    # Activate kill switch and verify small valid order is also blocked
    asyncio.run(mgr.set_kill_switch("trader-3", active=True, reason="Volatility halt"))
    small = OrderRequest(
        canonical_symbol="NASDAQ:AAPL",
        mode=ExecutionMode.PAPER,
        side=OrderSide.BUY,
        order_type=OrderType.LIMIT,
        quantity=1,
        limit_price=200.0,
        idempotency_key="idem-small-after-kill",
    )
    rej_kill = asyncio.run(mgr.submit_order(user_id="trader-3", order=small, instrument=inst))
    assert rej_kill["status"] == "rejected"
    assert any("Kill switch is ACTIVE" in r for r in rej_kill["risk_check"]["reasons"])


def test_live_order_is_always_blocked_by_default() -> None:
    mgr = TradingStateManager()
    inst = get_instrument_by_symbol("NASDAQ:AAPL")
    assert inst is not None

    live_order = OrderRequest(
        canonical_symbol="NASDAQ:AAPL",
        mode=ExecutionMode.LIVE,
        side=OrderSide.BUY,
        order_type=OrderType.LIMIT,
        quantity=1,
        limit_price=200.0,
        idempotency_key="idem-live-blocked-1",
    )
    # Even with an approval token, live mode stays locked by server & account controls
    approval = mgr.create_approval_token("trader-4", live_order)
    live_with_token = live_order.model_copy(update={"approval_token": approval["approval_token"]})
    res = asyncio.run(mgr.submit_order(user_id="trader-4", order=live_with_token, instrument=inst))
    assert res["status"] == "rejected"
    assert any("LIVE_TRADING_ENABLED" in r for r in res["risk_check"]["reasons"])


def test_trading_http_endpoints_smoke(monkeypatch) -> None:
    import app.routers.trading as trading_router_mod
    from app.domain.models import DataStatus, QuoteResponse

    async def _mock_quote(inst):
        return QuoteResponse(
            canonical_symbol=inst.canonical_symbol,
            asset_class=inst.asset_class,
            currency=inst.currency,
            source="mock_smoke",
            status=DataStatus.OK,
            price=200.0,
        )

    monkeypatch.setattr(trading_router_mod.market_data_router, "get_quote", _mock_quote)
    client = TestClient(app)
    r_ctrl = client.get("/v1/trading/controls", params={"user_id": "http-user"})
    assert r_ctrl.status_code == 200
    assert r_ctrl.json()["paper_mode_only"] is True

    r_order = client.post(
        "/v1/trading/orders",
        json={
            "user_id": "http-user",
            "order": {
                "canonical_symbol": "NASDAQ:AAPL",
                "mode": "paper",
                "side": "BUY",
                "order_type": "LIMIT",
                "quantity": 2,
                "limit_price": 200.0,
                "idempotency_key": "http-smoke-order-1",
            },
        },
    )
    assert r_order.status_code == 200
    assert r_order.json()["status"] == "filled"

    r_port = client.get("/v1/trading/portfolio", params={"user_id": "http-user"})
    assert r_port.status_code == 200
    assert r_port.json()["cash_balance"] == 999600.0

    r_logs = client.get("/v1/trading/audit-logs", params={"user_id": "http-user"})
    assert r_logs.status_code == 200
    assert len(r_logs.json()) >= 1


def test_resting_limit_order_and_bracket_execution() -> None:
    mgr = TradingStateManager()
    inst = get_instrument_by_symbol("NSE:RELIANCE")
    assert inst is not None

    # Resting BUY LIMIT below current reference_price remains open until price drops
    buy_lim = OrderRequest(
        canonical_symbol="NSE:RELIANCE",
        mode=ExecutionMode.PAPER,
        side=OrderSide.BUY,
        order_type=OrderType.LIMIT,
        quantity=5,
        limit_price=1400.0,
        reference_price=1500.0,
        stop_loss=1350.0,
        take_profit=1550.0,
        idempotency_key="idem-resting-buy-1",
    )
    res_open = asyncio.run(mgr.submit_order(user_id="trader-5", order=buy_lim, instrument=inst))
    assert res_open["status"] == "open"
    assert mgr.paper_broker.get_account("trader-5").cash_balance == 1_000_000.0

    # Tick drops to 1395 -> resting Limit fills automatically
    evs = mgr.process_live_price_tick(user_id="trader-5", symbol="NSE:RELIANCE", live_price=1395.0)
    assert len(evs) == 1
    assert evs[0]["event"] == "limit_filled"
    acct = mgr.paper_broker.get_account("trader-5")
    assert acct.positions["NSE:RELIANCE"].quantity == 5
    assert acct.cash_balance == 1_000_000.0 - 5 * 1395.0

    # Tick rallies to 1560 -> Take Profit triggers automatically
    evs2 = mgr.process_live_price_tick(user_id="trader-5", symbol="NSE:RELIANCE", live_price=1560.0)
    assert len(evs2) == 1
    assert evs2[0]["event"] == "take_profit_triggered"
    acct2 = mgr.paper_broker.get_account("trader-5")
    assert "NSE:RELIANCE" not in acct2.positions or acct2.positions["NSE:RELIANCE"].quantity == 0.0
    assert acct2.realized_pnl == round((1560.0 - 1395.0) * 5, 4)

    # Cancel open order works cleanly
    buy_lim2 = buy_lim.model_copy(update={"idempotency_key": "idem-resting-buy-2"})
    res_open2 = asyncio.run(mgr.submit_order(user_id="trader-5", order=buy_lim2, instrument=inst))
    assert res_open2["status"] == "open"
    cancelled = mgr.cancel_order(user_id="trader-5", order_id=res_open2["id"])
    assert cancelled is not None
    assert cancelled["status"] == "cancelled"


def test_broker_status_and_safety_unlock_endpoints() -> None:
    client = TestClient(app)
    r_status = client.get("/v1/trading/broker/status")
    assert r_status.status_code == 200
    body = r_status.json()
    assert body["live_trading_enabled"] is False
    assert body["connected"] is False

    # Unlock stays blocked when LIVE_TRADING_ENABLED=false
    r_unlock = client.post("/v1/trading/broker/unlock", json={"user_id": "http-user", "unlock": True})
    assert r_unlock.status_code == 403

    # Disconnect safely resets controls to paper_mode_only=True
    r_disc = client.post("/v1/trading/broker/disconnect", params={"user_id": "http-user"})
    assert r_disc.status_code == 200
    assert r_disc.json()["paper_mode_only"] is True


def test_enhanced_backtest_all_strategies_benchmarks_sl_tp_and_compare() -> None:
    bars = _oscillating_bars(n=120)
    for strat in STRATEGY_CATALOG:
        res = run_backtest(
            bars=bars,
            strategy_name=strat,
            initial_capital=100_000.0,
            stop_loss_pct=3.0,
            take_profit_pct=6.0,
        )
        assert res["available"] is True
        m = res["metrics"]
        assert "buy_hold_return_pct" in m
        assert "alpha_pct" in m
        assert "profit_factor" in m
        assert "sortino_ratio" in m
        assert "calmar_ratio" in m
        assert "cagr_pct" in m
        assert "exposure_pct" in m
        assert "insights" in res and len(res["insights"]["highlights"]) >= 1
        assert "benchmark_equity" in res["equity_curve"][0]
        assert "drawdown_pct" in res["equity_curve"][0]

    comp = compare_backtest_strategies(bars=bars, initial_capital=100_000.0, stop_loss_pct=3.0)
    assert comp["available"] is True
    assert comp["best_strategy"] in STRATEGY_CATALOG
    assert len(comp["leaderboard"]) == len(STRATEGY_CATALOG)

    client = TestClient(app)
    r_strat = client.get("/v1/backtest/strategies")
    assert r_strat.status_code == 200
    ids = {item["id"] for item in r_strat.json()["strategies"]}
    assert ids == set(STRATEGY_CATALOG.keys())


def test_live_order_uses_live_broker_balance_and_holdings_when_unlocked(monkeypatch) -> None:
    from types import SimpleNamespace
    import app.core.state as state_mod

    mgr = TradingStateManager()
    inst = get_instrument_by_symbol("NASDAQ:AAPL")
    assert inst is not None

    monkeypatch.setattr(
        state_mod,
        "get_settings",
        lambda: SimpleNamespace(
            live_trading_enabled=True,
            default_execution_mode=ExecutionMode.PAPER,
        ),
    )

    state = {"cash": 50_000.0, "held": 0.0, "placed": []}

    class _MockLiveBroker:
        adapter_name = "mock_live_broker"

        def is_configured(self) -> bool:
            return True

        async def verify_and_status(self) -> dict:
            return {
                "live_trading_enabled": True,
                "provider": "alpaca",
                "configured": True,
                "connected": True,
                "masked_account": "ALPACA-MOCK",
                "available_balance": state["cash"],
                "currency": "USD",
                "error_detail": None,
            }

        async def get_symbol_holding_qty(self, _instrument) -> float | None:
            return state["held"]

        async def place_order(self, *, user_id: str, order: OrderRequest, instrument, fill_price: float) -> dict:
            state["placed"].append((order.side.value, order.quantity, fill_price))
            return {
                "external_order_id": f"MOCK-LIVE-{len(state['placed'])}",
                "status": "submitted",
                "filled_quantity": 0.0,
                "avg_fill_price": fill_price,
                "filled_at": "2026-12-08T00:00:00+00:00",
            }

    mgr.live_broker = _MockLiveBroker()  # type: ignore[assignment]
    mgr.update_controls("live-trader", paper_mode_only=False, live_trading_unlocked=True)

    # 1. Live BUY without approval token is rejected
    buy_order = OrderRequest(
        canonical_symbol="NASDAQ:AAPL",
        mode=ExecutionMode.LIVE,
        side=OrderSide.BUY,
        order_type=OrderType.LIMIT,
        quantity=5,
        limit_price=200.0,
        reference_price=200.0,
        idempotency_key="idem-live-mock-buy-no-token",
    )
    res_no_tok = asyncio.run(mgr.submit_order(user_id="live-trader", order=buy_order, instrument=inst))
    assert res_no_tok["status"] == "rejected"
    assert any("approval_token" in r for r in res_no_tok["risk_check"]["reasons"])

    # 2. Live BUY with valid HMAC approval dispatches against live broker
    buy_with_tok = buy_order.model_copy(
        update={
            "idempotency_key": "idem-live-mock-buy-ok",
            "approval_token": mgr.create_approval_token("live-trader", buy_order)["approval_token"],
        }
    )
    res_buy = asyncio.run(mgr.submit_order(user_id="live-trader", order=buy_with_tok, instrument=inst))
    assert res_buy["status"] == "submitted"
    assert res_buy["external_order_id"] == "MOCK-LIVE-1"

    # 3. Live SELL fails when live broker reports 0 held (even if paper held was > 0)
    sell_order = OrderRequest(
        canonical_symbol="NASDAQ:AAPL",
        mode=ExecutionMode.LIVE,
        side=OrderSide.SELL,
        order_type=OrderType.MARKET,
        quantity=2,
        reference_price=200.0,
        idempotency_key="idem-live-mock-sell-empty",
    )
    sell_empty_tok = sell_order.model_copy(
        update={"approval_token": mgr.create_approval_token("live-trader", sell_order)["approval_token"]}
    )
    res_sell_fail = asyncio.run(mgr.submit_order(user_id="live-trader", order=sell_empty_tok, instrument=inst))
    assert res_sell_fail["status"] == "rejected"
    assert any("exceeds held position 0.0" in r for r in res_sell_fail["risk_check"]["reasons"])

    # 4. Live SELL succeeds when live broker reports held qty >= order qty
    state["held"] = 5.0
    sell_ok = sell_order.model_copy(
        update={
            "idempotency_key": "idem-live-mock-sell-ok",
            "approval_token": mgr.create_approval_token("live-trader", sell_order)["approval_token"],
        }
    )
    res_sell_ok = asyncio.run(mgr.submit_order(user_id="live-trader", order=sell_ok, instrument=inst))
    assert res_sell_ok["status"] == "submitted"
    assert res_sell_ok["external_order_id"] == "MOCK-LIVE-2"
