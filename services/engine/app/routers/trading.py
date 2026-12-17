"""Trading controls, approval-gated execution, real-time mark-to-market paper portfolio & audit logs."""

import asyncio
from fastapi import APIRouter, Depends, HTTPException, Query
from pydantic import BaseModel, Field

from app.adapters.market_data.router import market_data_router
from app.core.audit import audit_logger
from app.core.config import get_settings
from app.core.security import (
    require_operator_auth,
    sanitize_user_id,
    validate_alpaca_base_url,
)
from app.core.state import trading_state
from app.domain.catalog import get_instrument_by_symbol
from app.domain.models import AssetClass, DataStatus, ExecutionMode, OrderRequest, OrderSide, OrderType
from app.engines.india_fno_master import ensure_fno_master_loaded
from app.engines.options import fetch_live_option_contract_quote
from app.engines.profit_edge import compute_trade_journal_analytics
from app.engines.twap import build_twap_schedule

router = APIRouter(prefix="/v1/trading", tags=["trading"])


class KillSwitchRequest(BaseModel):
    user_id: str = "local-paper-user"
    active: bool
    reason: str = Field(default="", max_length=240)


class ControlsUpdateRequest(BaseModel):
    user_id: str = "local-paper-user"
    max_position_pct: float | None = Field(default=None, gt=0, le=100)
    max_daily_loss_pct: float | None = Field(default=None, gt=0, le=50)
    max_open_orders: int | None = Field(default=None, ge=1, le=500)
    max_order_notional: float | None = Field(default=None, gt=0, le=10_000_000)


class ApprovalRequest(BaseModel):
    user_id: str = "local-paper-user"
    order: OrderRequest


class SubmitOrderBody(BaseModel):
    user_id: str = "local-paper-user"
    order: OrderRequest


class TwapOrderRequest(BaseModel):
    user_id: str = "local-paper-user"
    canonical_symbol: str
    mode: ExecutionMode = ExecutionMode.PAPER
    side: OrderSide
    order_type: OrderType = OrderType.MARKET
    total_quantity: float = Field(gt=0)
    slices: int = Field(default=4, ge=2, le=20)
    duration_minutes: int = Field(default=30, ge=5, le=360)
    limit_price: float | None = Field(default=None, gt=0)
    reference_price: float | None = Field(default=None, gt=0)
    stop_loss: float | None = Field(default=None, gt=0)
    take_profit: float | None = Field(default=None, gt=0)
    idempotency_key: str = Field(min_length=8, max_length=128)
    execute_now: bool = False


class BrokerConnectRequest(BaseModel):
    user_id: str = "local-paper-user"
    provider: str = Field(max_length=24)
    dhan_client_id: str = Field(default="", max_length=128)
    dhan_access_token: str = Field(default="", max_length=2048)
    upstox_access_token: str = Field(default="", max_length=2048)
    alpaca_api_key: str = Field(default="", max_length=256)
    alpaca_api_secret: str = Field(default="", max_length=512)
    alpaca_base_url: str = Field(default="https://paper-api.alpaca.markets", max_length=128)


class LiveUnlockRequest(BaseModel):
    user_id: str = "local-paper-user"
    unlock: bool


@router.get("/broker/status", dependencies=[Depends(require_operator_auth)])
async def get_broker_status() -> dict:
    return await trading_state.live_broker.verify_and_status()


@router.get("/broker/holding/{symbol}", dependencies=[Depends(require_operator_auth)])
async def get_live_symbol_holding(symbol: str) -> dict:
    instrument = get_instrument_by_symbol(symbol)
    if instrument is None:
        raise HTTPException(status_code=404, detail=f"Unknown instrument: {symbol}")
    qty = await trading_state.live_broker.get_symbol_holding_qty(instrument)
    return {"canonical_symbol": instrument.canonical_symbol, "quantity": qty}


@router.post("/broker/connect", dependencies=[Depends(require_operator_auth)])
async def connect_broker(req: BrokerConnectRequest) -> dict:
    uid = sanitize_user_id(req.user_id)
    prov = req.provider.lower().strip()
    if prov not in ("dhan", "upstox", "alpaca"):
        raise HTTPException(status_code=400, detail="Supported free brokers: dhan, upstox, alpaca")

    safe_alpaca_url = validate_alpaca_base_url(req.alpaca_base_url) if prov == "alpaca" else "https://paper-api.alpaca.markets"

    trading_state.live_broker.set_runtime_credentials(
        prov,
        {
            "dhan_client_id": req.dhan_client_id,
            "dhan_access_token": req.dhan_access_token,
            "upstox_access_token": req.upstox_access_token,
            "alpaca_api_key": req.alpaca_api_key,
            "alpaca_api_secret": req.alpaca_api_secret,
            "alpaca_base_url": safe_alpaca_url,
        },
    )
    status = await trading_state.live_broker.verify_and_status()
    audit_logger.log(
        user_id=uid,
        event_type="LIVE_BROKER_CONNECTED" if status.get("connected") else "LIVE_BROKER_AUTH_FAILED",
        severity="info" if status.get("connected") else "warning",
        entity_type="broker_gateway",
        entity_id=prov,
        payload={"provider": prov, "connected": status.get("connected")},
    )
    if not status.get("connected"):
        trading_state.live_broker.clear_runtime_credentials()
        raise HTTPException(
            status_code=401,
            detail=status.get("error_detail") or f"Could not verify {prov} credentials",
        )
    return status


@router.post("/broker/disconnect", dependencies=[Depends(require_operator_auth)])
def disconnect_broker(user_id: str = Query(default="local-paper-user")) -> dict:
    uid = sanitize_user_id(user_id)
    trading_state.live_broker.clear_runtime_credentials()
    trading_state.update_controls(uid, paper_mode_only=True, live_trading_unlocked=False)
    audit_logger.log(
        user_id=uid,
        event_type="LIVE_BROKER_DISCONNECTED",
        severity="info",
        entity_type="broker_gateway",
        entity_id=uid,
    )
    return {"connected": False, "provider": "none", "paper_mode_only": True}


@router.post("/broker/unlock", dependencies=[Depends(require_operator_auth)])
async def unlock_live_mode(req: LiveUnlockRequest) -> dict:
    uid = sanitize_user_id(req.user_id)
    settings = get_settings()
    if req.unlock:
        if not settings.live_trading_enabled:
            raise HTTPException(
                status_code=403,
                detail="Server safety lock active: set LIVE_TRADING_ENABLED=true in backend .env first.",
            )
        status = await trading_state.live_broker.verify_and_status()
        if not status.get("connected"):
            raise HTTPException(
                status_code=400,
                detail="Connect and verify a broker (Dhan / Upstox / Alpaca) before unlocking Live Mode.",
            )
        ctrl = trading_state.update_controls(
            uid, paper_mode_only=False, live_trading_unlocked=True
        )
    else:
        ctrl = trading_state.update_controls(
            uid, paper_mode_only=True, live_trading_unlocked=False
        )
    audit_logger.log(
        user_id=uid,
        event_type="LIVE_MODE_UNLOCKED" if req.unlock else "LIVE_MODE_LOCKED",
        severity="warning" if req.unlock else "info",
        entity_type="trading_controls",
        entity_id=uid,
    )
    return ctrl.model_dump()


@router.get("/controls")
def get_controls(user_id: str = Query(default="local-paper-user")) -> dict:
    uid = sanitize_user_id(user_id)
    return trading_state.get_controls(uid).model_dump()


@router.patch("/controls", dependencies=[Depends(require_operator_auth)])
def update_controls(req: ControlsUpdateRequest) -> dict:
    uid = sanitize_user_id(req.user_id)
    updates = {
        k: v
        for k, v in req.model_dump(exclude={"user_id"}).items()
        if v is not None
    }
    ctrl = trading_state.update_controls(uid, **updates)
    audit_logger.log(
        user_id=uid,
        event_type="RISK_LIMITS_UPDATED",
        entity_type="trading_controls",
        entity_id=uid,
        payload=updates,
    )
    return ctrl.model_dump()


@router.post("/kill-switch", dependencies=[Depends(require_operator_auth)])
async def toggle_kill_switch(req: KillSwitchRequest) -> dict:
    uid = sanitize_user_id(req.user_id)
    ctrl = await trading_state.set_kill_switch(uid, active=req.active, reason=req.reason)
    return ctrl.model_dump()


@router.post("/approvals/request", dependencies=[Depends(require_operator_auth)])
def request_order_approval(req: ApprovalRequest) -> dict:
    uid = sanitize_user_id(req.user_id)
    instrument = get_instrument_by_symbol(req.order.canonical_symbol)
    if instrument is None:
        raise HTTPException(status_code=404, detail=f"Unknown instrument: {req.order.canonical_symbol}")
    return trading_state.create_approval_token(uid, req.order)


@router.post("/orders", dependencies=[Depends(require_operator_auth)])
async def submit_order(req: SubmitOrderBody) -> dict:
    uid = sanitize_user_id(req.user_id)
    if req.order.canonical_symbol.strip().upper().startswith(("NFO:", "BFO:")):
        await ensure_fno_master_loaded()
    instrument = get_instrument_by_symbol(req.order.canonical_symbol)
    if instrument is None:
        raise HTTPException(status_code=404, detail=f"Unknown instrument: {req.order.canonical_symbol}")

    order = req.order
    # Always resolve fresh real-time market price for MARKET orders (or to check LIMIT marketability)
    upstox_tok = trading_state.live_broker.get_upstox_access_token()
    if instrument.asset_class == AssetClass.OPTION and upstox_tok:
        live_quote = await fetch_live_option_contract_quote(instrument, upstox_access_token=upstox_tok)
    else:
        live_quote = await market_data_router.get_quote(instrument)
    live_price = (
        live_quote.price
        if live_quote.status in (DataStatus.OK, DataStatus.DELAYED) and live_quote.price is not None
        else None
    )

    if order.order_type == OrderType.MARKET:
        if live_price is not None:
            order = order.model_copy(update={"reference_price": live_price})
        elif order.reference_price is None:
            raise HTTPException(
                status_code=503,
                detail=f"Cannot execute MARKET order without real live price ({live_quote.error_detail or 'quote unavailable'}).",
            )
    elif order.reference_price is None:
        if live_price is not None:
            order = order.model_copy(update={"reference_price": live_price})
        elif order.limit_price is not None:
            order = order.model_copy(update={"reference_price": order.limit_price})

    return await trading_state.submit_order(
        user_id=uid, order=order, instrument=instrument
    )


@router.post("/orders/twap", dependencies=[Depends(require_operator_auth)])
async def plan_or_execute_twap(req: TwapOrderRequest) -> dict:
    """Preview or execute a lot-aligned TWAP sliced order through RiskEngine."""
    uid = sanitize_user_id(req.user_id)
    instrument = get_instrument_by_symbol(req.canonical_symbol)
    if instrument is None:
        raise HTTPException(status_code=404, detail=f"Unknown instrument: {req.canonical_symbol}")

    live_quote = await market_data_router.get_quote(instrument)
    live_price = (
        live_quote.price
        if live_quote.status in (DataStatus.OK, DataStatus.DELAYED) and live_quote.price is not None
        else None
    )
    eff_ref = req.reference_price or live_price or req.limit_price
    if eff_ref is None or eff_ref <= 0:
        raise HTTPException(status_code=503, detail="Cannot schedule TWAP without valid reference/live price.")

    plan = build_twap_schedule(
        instrument=instrument,
        side=req.side,
        order_type=req.order_type,
        total_quantity=req.total_quantity,
        slices=req.slices,
        duration_minutes=req.duration_minutes,
        reference_price=float(eff_ref),
        limit_price=req.limit_price,
    )

    executed_orders: list[dict] = []
    if req.execute_now:
        if req.mode == ExecutionMode.LIVE:
            raise HTTPException(
                status_code=403,
                detail="Live TWAP multi-slice auto-execution requires explicit per-slice human approval via standard Live Broker ticket.",
            )
        for item in plan["schedule"]:
            child_order = OrderRequest(
                canonical_symbol=instrument.canonical_symbol,
                mode=ExecutionMode.PAPER,
                side=req.side,
                order_type=req.order_type,
                quantity=item["quantity"],
                limit_price=req.limit_price,
                reference_price=float(eff_ref),
                stop_loss=req.stop_loss,
                take_profit=req.take_profit,
                idempotency_key=f"{req.idempotency_key}-twap-{item['slice_index']}",
            )
            res = await trading_state.submit_order(user_id=uid, order=child_order, instrument=instrument)
            executed_orders.append(res)
            if res.get("status") == "rejected":
                break

        audit_logger.log(
            user_id=uid,
            event_type="TWAP_PAPER_EXECUTED",
            entity_type="twap_order",
            entity_id=req.idempotency_key,
            payload={
                "symbol": instrument.canonical_symbol,
                "slices_dispatched": len(executed_orders),
                "total_quantity": plan["total_quantity"],
            },
        )

    return {
        "plan": plan,
        "executed": bool(req.execute_now and executed_orders),
        "executed_orders": executed_orders,
    }


@router.post("/orders/{order_id}/cancel", dependencies=[Depends(require_operator_auth)])
def cancel_order(order_id: str, user_id: str = Query(default="local-paper-user")) -> dict:
    uid = sanitize_user_id(user_id)
    res = trading_state.cancel_order(user_id=uid, order_id=order_id)
    if res is None:
        raise HTTPException(status_code=404, detail="Open order not found or already filled/cancelled")
    return res


@router.get("/orders")
def list_orders(user_id: str = Query(default="local-paper-user")) -> list[dict]:
    uid = sanitize_user_id(user_id)
    return trading_state.list_orders(uid)


@router.get("/journal-analytics")
def get_journal_analytics(user_id: str = Query(default="local-paper-user")) -> dict:
    """Real win-rate, profit factor, expectancy & tilt guard from actual filled paper orders."""
    uid = sanitize_user_id(user_id)
    acct = trading_state.paper_broker.get_account(uid)
    orders = trading_state.list_orders(uid)
    controls = trading_state.get_controls(uid)
    return compute_trade_journal_analytics(orders, acct, controls)


@router.get("/portfolio")
async def get_portfolio(user_id: str = Query(default="local-paper-user")) -> dict:
    uid = sanitize_user_id(user_id)
    acct = trading_state.paper_broker.get_account(uid)
    orders = trading_state.list_orders(uid)

    # Collect unique active symbols (open positions + resting open limit orders)
    active_symbols = {p.canonical_symbol for p in acct.positions.values() if p.quantity > 0}
    active_symbols.update(o["canonical_symbol"] for o in orders if o.get("status") == "open")

    live_prices: dict[str, float] = {}
    if active_symbols:
        syms = list(active_symbols)
        quotes = await asyncio.gather(
            *(
                market_data_router.get_quote(inst)
                for sym in syms
                if (inst := get_instrument_by_symbol(sym)) is not None
            ),
            return_exceptions=True,
        )
        valid_syms = [s for s in syms if get_instrument_by_symbol(s) is not None]
        for sym, q in zip(valid_syms, quotes):
            if isinstance(q, Exception):
                continue
            if q.status in (DataStatus.OK, DataStatus.DELAYED) and q.price is not None and q.price > 0:
                live_prices[sym] = q.price
                trading_state.process_live_price_tick(
                    user_id=uid, symbol=sym, live_price=q.price
                )

    # Re-read account after processing live triggers
    acct = trading_state.paper_broker.get_account(uid)
    positions_list: list[dict] = []
    invested_cost = 0.0
    market_value_total = 0.0
    total_unrealized_pnl = 0.0

    for p in acct.positions.values():
        if p.quantity <= 0:
            continue
        cost = p.quantity * p.avg_entry_price
        cur_px = live_prices.get(p.canonical_symbol)
        mkt_val = p.quantity * (cur_px if cur_px is not None else p.avg_entry_price)
        unreal = (cur_px - p.avg_entry_price) * p.quantity if cur_px is not None else 0.0
        unreal_pct = ((cur_px - p.avg_entry_price) / p.avg_entry_price * 100.0) if (cur_px is not None and p.avg_entry_price > 0) else 0.0

        invested_cost += cost
        market_value_total += mkt_val
        total_unrealized_pnl += unreal
        positions_list.append(
            {
                **p.model_dump(),
                "current_price": round(cur_px, 6) if cur_px is not None else None,
                "market_value": round(mkt_val, 2),
                "unrealized_pnl": round(unreal, 2),
                "unrealized_pnl_pct": round(unreal_pct, 2),
            }
        )

    return {
        "user_id": acct.user_id,
        "mode": "paper",
        "currency": acct.currency,
        "initial_cash": acct.initial_cash,
        "cash_balance": round(acct.cash_balance, 2),
        "invested_cost": round(invested_cost, 2),
        "market_value": round(market_value_total, 2),
        "unrealized_pnl": round(total_unrealized_pnl, 2),
        "estimated_equity": round(acct.cash_balance + market_value_total, 2),
        "realized_pnl": round(acct.realized_pnl, 2),
        "positions": positions_list,
    }


@router.post("/portfolio/reset", dependencies=[Depends(require_operator_auth)])
def reset_portfolio(user_id: str = Query(default="local-paper-user")) -> dict:
    uid = sanitize_user_id(user_id)
    return trading_state.reset_paper_account(uid)


@router.get("/audit-logs")
def get_audit_logs(
    user_id: str = Query(default="local-paper-user"),
    limit: int = Query(default=100, ge=1, le=500),
) -> list[dict]:
    uid = sanitize_user_id(user_id)
    return [e.model_dump(mode="json") for e in audit_logger.list_for_user(uid, limit=limit)]
