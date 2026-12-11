"""Market data router endpoints (REST + real-time WebSocket stream)."""

import asyncio
from datetime import datetime, timezone
import json

from fastapi import APIRouter, HTTPException, Query, WebSocket, WebSocketDisconnect
from pydantic import BaseModel, Field
import websockets

from app.adapters.market_data.router import market_data_router
from app.adapters.market_data.yahoo_adapter import YahooMarketAdapter
from app.domain.catalog import get_instrument_by_symbol
from app.domain.market_hours import get_market_session_status, verified_now_utc
from zoneinfo import ZoneInfo
from app.domain.models import AssetClass, DataStatus, MarketSeriesResponse, QuoteResponse
from app.engines.fx import get_live_fx_rates

router = APIRouter(prefix="/v1/market", tags=["market-data"])
_yahoo_options = YahooMarketAdapter()


class BatchQuotesRequest(BaseModel):
    symbols: list[str] = Field(min_length=1, max_length=80)


@router.post("/quotes/batch", response_model=list[QuoteResponse])
async def get_batch_quotes(req: BatchQuotesRequest) -> list[QuoteResponse]:
    """Fetch real provider quotes concurrently using single-call Spark batching for Yahoo."""
    insts = []
    for sym in req.symbols:
        inst = get_instrument_by_symbol(sym)
        if inst is not None:
            insts.append(inst)
    if not insts:
        return []
    return await market_data_router.get_batch_quotes(insts)


@router.get("/time")
def get_verified_server_time() -> dict:
    """Return real-time verified UTC & IST clock synchronized with exchange/network servers."""
    utc_dt, src = verified_now_utc()
    ist_dt = utc_dt.astimezone(ZoneInfo("Asia/Kolkata"))
    return {
        "utc_iso": utc_dt.isoformat(),
        "utc_epoch_ms": int(utc_dt.timestamp() * 1000),
        "ist_time": ist_dt.strftime("%a, %d %b %Y · %H:%M:%S IST"),
        "clock_source": src,
    }


@router.get("/fx-rates")
async def get_fx_rates() -> dict:
    """Return live multi-currency FX exchange rates (USD & INR base) + currency metadata."""
    return await get_live_fx_rates()


@router.get("/session/{canonical_symbol}")
def get_market_session(canonical_symbol: str) -> dict:
    instrument = get_instrument_by_symbol(canonical_symbol)
    if instrument is None:
        raise HTTPException(status_code=404, detail=f"Unknown instrument: {canonical_symbol}")
    return get_market_session_status(instrument)


@router.get("/quote/{canonical_symbol}", response_model=QuoteResponse)
async def get_quote(canonical_symbol: str, refresh: bool = Query(default=False)) -> QuoteResponse:
    instrument = get_instrument_by_symbol(canonical_symbol)
    if instrument is None:
        raise HTTPException(status_code=404, detail=f"Unknown instrument: {canonical_symbol}")
    return await market_data_router.get_quote(instrument, force_refresh=refresh)


@router.get("/ohlcv/{canonical_symbol}", response_model=MarketSeriesResponse)
async def get_ohlcv(
    canonical_symbol: str,
    timeframe: str = Query(default="1d", pattern="^(1m|5m|15m|1h|4h|1d|1wk)$"),
    limit: int = Query(default=180, ge=10, le=500),
    refresh: bool = Query(default=False),
) -> MarketSeriesResponse:
    instrument = get_instrument_by_symbol(canonical_symbol)
    if instrument is None:
        raise HTTPException(status_code=404, detail=f"Unknown instrument: {canonical_symbol}")
    return await market_data_router.get_ohlcv(instrument, timeframe=timeframe, limit=limit, force_refresh=refresh)


@router.get("/options-chain/{canonical_symbol}")
async def get_options_chain(canonical_symbol: str) -> dict:
    instrument = get_instrument_by_symbol(canonical_symbol)
    if instrument is None:
        raise HTTPException(status_code=404, detail=f"Unknown instrument: {canonical_symbol}")
    if instrument.asset_class not in (AssetClass.OPTION, AssetClass.EQUITY, AssetClass.ETF):
        raise HTTPException(status_code=400, detail="Options chain not applicable for this asset class")
    return await asyncio.to_thread(_yahoo_options.fetch_option_chain_sync, instrument)


@router.websocket("/ws/{canonical_symbol}")
async def stream_market(websocket: WebSocket, canonical_symbol: str, timeframe: str = "1d") -> None:
    """Stream real market updates via Binance WebSocket (crypto) or honest provider polling."""
    await websocket.accept()
    instrument = get_instrument_by_symbol(canonical_symbol)
    if instrument is None:
        await websocket.send_json({"type": "error", "detail": f"Unknown instrument: {canonical_symbol}"})
        await websocket.close(code=1008)
        return

    binance_sym = instrument.provider_symbols.get("binance")
    if instrument.asset_class == AssetClass.CRYPTO and binance_sym:
        interval = timeframe if timeframe in ("1m", "5m", "15m", "1h", "4h", "1d") else "1m"
        stream_url = f"wss://stream.binance.com:9443/ws/{binance_sym.lower()}@kline_{interval}"
        try:
            async with websockets.connect(stream_url, ping_interval=20, ping_timeout=10) as ws:
                while True:
                    raw = await ws.recv()
                    msg = json.loads(raw)
                    k = msg.get("k")
                    if not k:
                        continue
                    await websocket.send_json(
                        {
                            "type": "tick",
                            "canonical_symbol": instrument.canonical_symbol,
                            "source": "binance_ws",
                            "is_delayed": False,
                            "price": float(k["c"]),
                            "bar": {
                                "time": int(k["t"] // 1000),
                                "open": float(k["o"]),
                                "high": float(k["h"]),
                                "low": float(k["l"]),
                                "close": float(k["c"]),
                                "volume": float(k["v"]),
                            },
                            "as_of": datetime.now(timezone.utc).isoformat(),
                        }
                    )
        except WebSocketDisconnect:
            return
        except Exception as exc:
            try:
                await websocket.send_json(
                    {
                        "type": "status",
                        "status": DataStatus.UNAVAILABLE.value,
                        "detail": f"Real-time WebSocket unavailable: {exc}",
                    }
                )
            except Exception:
                pass
            return

    # Non-crypto assets: live exchange polling (3s while market open, 15s when closed)
    try:
        while True:
            quote = await market_data_router.get_quote(instrument, force_refresh=True)
            await websocket.send_json(
                {
                    "type": "quote",
                    "canonical_symbol": instrument.canonical_symbol,
                    "source": quote.source,
                    "status": quote.status.value,
                    "is_delayed": quote.is_delayed,
                    "price": quote.price,
                    "open_price": quote.open_price,
                    "day_high": quote.day_high,
                    "day_low": quote.day_low,
                    "change_pct": quote.change_pct,
                    "volume": quote.volume,
                    "as_of": quote.as_of.isoformat() if quote.as_of else None,
                    "error_detail": quote.error_detail,
                }
            )
            try:
                sess_open = bool(get_market_session_status(instrument).get("is_open"))
            except Exception:
                sess_open = False
            await asyncio.sleep(3 if sess_open else 15)
    except WebSocketDisconnect:
        return
