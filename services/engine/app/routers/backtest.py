"""Backtesting router endpoints with benchmark comparison, risk brackets, and multi-strategy ranking."""

from fastapi import APIRouter, HTTPException
from pydantic import BaseModel, Field

from app.adapters.market_data.router import market_data_router
from app.core.audit import audit_logger
from app.core.security import sanitize_user_id
from app.domain.catalog import get_instrument_by_symbol
from app.domain.models import DataStatus, Instrument, MarketSeriesResponse
from app.engines.backtester import (
    STRATEGY_CATALOG,
    compare_backtest_strategies,
    run_backtest,
)

router = APIRouter(prefix="/v1/backtest", tags=["backtesting"])


class BacktestRequest(BaseModel):
    canonical_symbol: str
    strategy_name: str = Field(default="ema_crossover")
    timeframe: str = Field(default="1d")
    lookback: str = Field(default="1y")
    limit: int = Field(default=250, ge=40, le=2600)
    initial_capital: float = Field(default=100_000.0, gt=0)
    fee_bps: float = Field(default=5.0, ge=0, le=100)
    slippage_bps: float = Field(default=5.0, ge=0, le=100)
    stop_loss_pct: float = Field(default=0.0, ge=0.0, le=50.0)
    take_profit_pct: float = Field(default=0.0, ge=0.0, le=300.0)
    compare_all: bool = Field(default=False)
    params: dict = Field(default_factory=dict)
    user_id: str = Field(default="local-paper-user")


async def _load_backtest_series(instrument: Instrument, req: BacktestRequest) -> MarketSeriesResponse:
    lb = (req.lookback or "1y").lower()
    if req.timeframe == "1d" and lb in ("1y", "2y", "3y", "5y", "10y"):
        bars_cap = {"1y": 300, "2y": 560, "3y": 820, "5y": 1350, "10y": 2600}.get(lb, 2600)
        series = await market_data_router.get_long_ohlcv(instrument, period=lb, limit=bars_cap)
        if series.status in (DataStatus.OK, DataStatus.DELAYED) and len(series.bars) >= 35:
            return series
    return await market_data_router.get_ohlcv(instrument, timeframe=req.timeframe, limit=min(500, req.limit))


@router.get("/strategies")
async def list_backtest_strategies() -> dict:
    return {
        "strategies": [
            {"id": sid, **meta}
            for sid, meta in STRATEGY_CATALOG.items()
        ]
    }


@router.post("/run")
async def execute_backtest(req: BacktestRequest) -> dict:
    uid = sanitize_user_id(req.user_id)
    instrument = get_instrument_by_symbol(req.canonical_symbol)
    if instrument is None:
        raise HTTPException(status_code=404, detail=f"Unknown instrument: {req.canonical_symbol}")

    series = await _load_backtest_series(instrument, req)
    if series.status not in (DataStatus.OK, DataStatus.DELAYED) or not series.bars:
        raise HTTPException(
            status_code=503,
            detail=f"Cannot backtest without historical market data: {series.error_detail or series.status.value}",
        )

    run_compare = req.compare_all or req.strategy_name == "compare_all"
    if run_compare:
        comp = compare_backtest_strategies(
            bars=series.bars,
            initial_capital=req.initial_capital,
            fee_bps=req.fee_bps,
            slippage_bps=req.slippage_bps,
            stop_loss_pct=req.stop_loss_pct,
            take_profit_pct=req.take_profit_pct,
            timeframe=req.timeframe,
        )
        if not comp.get("available"):
            raise HTTPException(status_code=400, detail=comp.get("error_detail", "Comparison failed"))
        result = comp
    else:
        result = run_backtest(
            bars=series.bars,
            strategy_name=req.strategy_name,
            initial_capital=req.initial_capital,
            fee_bps=req.fee_bps,
            slippage_bps=req.slippage_bps,
            stop_loss_pct=req.stop_loss_pct,
            take_profit_pct=req.take_profit_pct,
            timeframe=req.timeframe,
            params=req.params,
        )
        if not result.get("available"):
            raise HTTPException(status_code=400, detail=result.get("error_detail", "Backtest failed"))
        # Also include quick leaderboard across all 6 strategies so user sees relative performance immediately
        comp = compare_backtest_strategies(
            bars=series.bars,
            initial_capital=req.initial_capital,
            fee_bps=req.fee_bps,
            slippage_bps=req.slippage_bps,
            stop_loss_pct=req.stop_loss_pct,
            take_profit_pct=req.take_profit_pct,
            timeframe=req.timeframe,
        )
        if comp.get("available"):
            result["best_strategy"] = comp.get("best_strategy")
            result["leaderboard"] = comp.get("leaderboard", [])

    audit_logger.log(
        user_id=uid,
        event_type="BACKTEST_EXECUTED",
        entity_type="backtest",
        payload={
            "symbol": instrument.canonical_symbol,
            "strategy": result.get("strategy_name", req.strategy_name),
            "lookback": req.lookback,
            "stop_loss_pct": req.stop_loss_pct,
            "take_profit_pct": req.take_profit_pct,
            "metrics": result["metrics"],
        },
    )
    return {
        "canonical_symbol": instrument.canonical_symbol,
        "currency": instrument.currency,
        "timeframe": req.timeframe,
        "lookback": req.lookback,
        "data_source": series.source,
        **result,
    }


@router.post("/compare")
async def compare_strategies(req: BacktestRequest) -> dict:
    req.compare_all = True
    return await execute_backtest(req)
