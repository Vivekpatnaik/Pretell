"""Real-time Indian NSE & Connected Broker (Upstox / Dhan) Market Data Adapters.

Always returns real live exchange data with ZERO fabricated numbers.
Falls cleanly to UNAVAILABLE when feeds are unreachable/closed so the router
can fail over or report true status honestly.
"""

from __future__ import annotations

import asyncio
from datetime import datetime, timezone
import time
from typing import Any
from zoneinfo import ZoneInfo

import httpx

from app.adapters.market_data.base import MarketDataAdapter
from app.core.state import trading_state
from app.domain.models import (
    AssetClass,
    DataStatus,
    Instrument,
    MarketSeriesResponse,
    QuoteResponse,
)

_IST = ZoneInfo("Asia/Kolkata")

_NSE_INDEX_NAME_MAP: dict[str, str] = {
    "NSE:NIFTY50": "NIFTY 50",
    "NSE:BANKNIFTY": "NIFTY BANK",
    "NSE:FINNIFTY": "NIFTY FIN SERVICE",
    "NSE:MIDCPNIFTY": "NIFTY MID SELECT",
}


class BrokerLiveQuoteAdapter(MarketDataAdapter):
    """Priority #1 Real-Time Indian NSE/BSE Quote adapter when Upstox or Dhan is connected."""

    provider_name = "broker_live"

    def supports(self, instrument: Instrument) -> bool:
        if instrument.exchange.upper() not in ("NSE", "BSE"):
            return False
        if instrument.asset_class not in (AssetClass.EQUITY, AssetClass.ETF):
            return False
        return bool(trading_state.live_broker.get_upstox_access_token())

    async def fetch_quote(self, instrument: Instrument) -> QuoteResponse:
        upstox_tok = trading_state.live_broker.get_upstox_access_token()
        if not upstox_tok:
            return QuoteResponse(
                canonical_symbol=instrument.canonical_symbol,
                asset_class=instrument.asset_class,
                currency="INR",
                source=self.provider_name,
                status=DataStatus.UNAVAILABLE,
                error_detail="Broker live quote feed requires Upstox connection",
            )
        try:
            inst_key = await trading_state.live_broker._resolve_upstox_token(instrument)
            async with httpx.AsyncClient(timeout=4.5) as client:
                r = await client.get(
                    "https://api.upstox.com/v2/market-quote/quotes",
                    params={"instrument_key": inst_key},
                    headers={"Authorization": f"Bearer {upstox_tok}", "Accept": "application/json"},
                )
                r.raise_for_status()
                data_map = r.json().get("data") or {}
                entry = next(iter(data_map.values()), None) if data_map else None
                if not entry or not entry.get("last_price"):
                    return QuoteResponse(
                        canonical_symbol=instrument.canonical_symbol,
                        asset_class=instrument.asset_class,
                        currency="INR",
                        source="upstox_live",
                        status=DataStatus.UNAVAILABLE,
                        error_detail="Empty Upstox quote payload",
                    )
                ltp = float(entry["last_price"])
                ohlc = entry.get("ohlc") or {}
                prev_c = float(ohlc["close"]) if ohlc.get("close") else None
                chg = float(entry["net_change"]) / prev_c * 100.0 if (entry.get("net_change") is not None and prev_c) else None
                return QuoteResponse(
                    canonical_symbol=instrument.canonical_symbol,
                    asset_class=instrument.asset_class,
                    currency="INR",
                    source="upstox_live",
                    status=DataStatus.OK,
                    is_delayed=False,
                    price=round(ltp, 4),
                    open_price=float(ohlc["open"]) if ohlc.get("open") else None,
                    day_high=float(ohlc["high"]) if ohlc.get("high") else None,
                    day_low=float(ohlc["low"]) if ohlc.get("low") else None,
                    prev_close=prev_c,
                    change_pct=round(chg, 4) if chg is not None else None,
                    volume=float(entry.get("volume") or 0.0),
                    as_of=datetime.now(timezone.utc),
                )
        except Exception as exc:
            return QuoteResponse(
                canonical_symbol=instrument.canonical_symbol,
                asset_class=instrument.asset_class,
                currency="INR",
                source="upstox_live",
                status=DataStatus.UNAVAILABLE,
                error_detail=f"Upstox live quote failed: {exc}",
            )

    async def fetch_ohlcv(
        self, instrument: Instrument, timeframe: str = "1d", limit: int = 180
    ) -> MarketSeriesResponse:
        return MarketSeriesResponse(
            canonical_symbol=instrument.canonical_symbol,
            timeframe=timeframe,
            source=self.provider_name,
            status=DataStatus.UNSUPPORTED,
            error_detail="Historical bars routed via NSE/Yahoo",
        )


class NseIndiaMarketAdapter(MarketDataAdapter):
    """Real-Time NSE India public REST quote feed for NSE Equities & Benchmark Indices."""

    provider_name = "nse_india_live"

    def __init__(self) -> None:
        self._cooldown_until: float = 0.0
        self._indices_cache: tuple[float, dict[str, dict[str, Any]]] | None = None

    def supports(self, instrument: Instrument) -> bool:
        if instrument.exchange.upper() != "NSE":
            return False
        if instrument.asset_class not in (AssetClass.EQUITY, AssetClass.ETF):
            return False
        return (
            instrument.canonical_symbol in _NSE_INDEX_NAME_MAP
            or instrument.asset_class == AssetClass.EQUITY
            or instrument.canonical_symbol.startswith("NSE:")
        )

    def _in_cooldown(self) -> bool:
        return time.monotonic() < self._cooldown_until

    def _trigger_cooldown(self, seconds: float = 45.0) -> None:
        self._cooldown_until = max(self._cooldown_until, time.monotonic() + seconds)

    async def fetch_quote(self, instrument: Instrument) -> QuoteResponse:
        if self._in_cooldown():
            return QuoteResponse(
                canonical_symbol=instrument.canonical_symbol,
                asset_class=instrument.asset_class,
                currency="INR",
                source=self.provider_name,
                status=DataStatus.UNAVAILABLE,
                error_detail="NSE live feed brief cooldown active",
            )

        headers = {
            "User-Agent": "Mozilla/5.0 (Windows NT 10.0; Win64; x64) AppleWebKit/537.36 (KHTML, like Gecko) Chrome/131.0.0.0 Safari/537.36",
            "Accept": "application/json,text/plain,*/*",
            "Accept-Language": "en-US,en;q=0.9",
            "Referer": "https://www.nseindia.com/",
        }

        try:
            # 1. Index quote via /api/allIndices
            idx_name = _NSE_INDEX_NAME_MAP.get(instrument.canonical_symbol)
            if idx_name:
                now = time.monotonic()
                idx_map: dict[str, dict[str, Any]] | None = None
                if self._indices_cache and (now - self._indices_cache[0]) <= 3.0:
                    idx_map = self._indices_cache[1]
                else:
                    async with httpx.AsyncClient(timeout=4.5, headers=headers, follow_redirects=True) as client:
                        await client.get("https://www.nseindia.com")
                        r = await client.get("https://www.nseindia.com/api/allIndices")
                        r.raise_for_status()
                        rows = r.json().get("data") or []
                        idx_map = {str(x.get("index") or "").upper(): x for x in rows if x.get("index")}
                        if idx_map:
                            self._indices_cache = (now, idx_map)
                row = (idx_map or {}).get(idx_name.upper())
                if row and row.get("last") is not None:
                    px = float(row["last"])
                    return QuoteResponse(
                        canonical_symbol=instrument.canonical_symbol,
                        asset_class=instrument.asset_class,
                        currency="INR",
                        source=self.provider_name,
                        status=DataStatus.OK,
                        is_delayed=False,
                        price=round(px, 4),
                        open_price=float(row["open"]) if row.get("open") else None,
                        day_high=float(row["high"]) if row.get("high") else None,
                        day_low=float(row["low"]) if row.get("low") else None,
                        prev_close=float(row["previousClose"]) if row.get("previousClose") else None,
                        change_pct=float(row["percentChange"]) if row.get("percentChange") is not None else None,
                        as_of=datetime.now(timezone.utc),
                    )
                return QuoteResponse(
                    canonical_symbol=instrument.canonical_symbol,
                    asset_class=instrument.asset_class,
                    currency="INR",
                    source=self.provider_name,
                    status=DataStatus.UNAVAILABLE,
                    error_detail=f"NSE index {idx_name} not present in allIndices payload",
                )

            # 2. Equity/ETF quote via /api/quote-equity
            ticker = instrument.canonical_symbol.split(":", 1)[-1].upper()
            async with httpx.AsyncClient(timeout=4.5, headers=headers, follow_redirects=True) as client:
                await client.get("https://www.nseindia.com")
                r = await client.get(
                    "https://www.nseindia.com/api/quote-equity",
                    params={"symbol": ticker},
                )
                if r.status_code in (401, 403, 429):
                    self._trigger_cooldown(45.0)
                    return QuoteResponse(
                        canonical_symbol=instrument.canonical_symbol,
                        asset_class=instrument.asset_class,
                        currency="INR",
                        source=self.provider_name,
                        status=DataStatus.RATE_LIMITED if r.status_code == 429 else DataStatus.UNAVAILABLE,
                        error_detail=f"NSE quote-equity returned {r.status_code}",
                    )
                r.raise_for_status()
                body = r.json()
                pinfo = body.get("priceInfo") or {}
                ltp = pinfo.get("lastPrice")
                if ltp is None or float(ltp) <= 0:
                    return QuoteResponse(
                        canonical_symbol=instrument.canonical_symbol,
                        asset_class=instrument.asset_class,
                        currency="INR",
                        source=self.provider_name,
                        status=DataStatus.UNAVAILABLE,
                        error_detail=f"NSE quote-equity returned empty lastPrice for {ticker}",
                    )

                hl = pinfo.get("intraDayHighLow") or {}
                meta_ts = (body.get("metadata") or {}).get("lastUpdateTime")
                as_of_dt = datetime.now(timezone.utc)
                if isinstance(meta_ts, str) and meta_ts.strip():
                    for fmt in ("%d-%b-%Y %H:%M:%S", "%d-%b-%Y %H:%M"):
                        try:
                            as_of_dt = datetime.strptime(meta_ts.strip(), fmt).replace(tzinfo=_IST).astimezone(timezone.utc)
                            break
                        except Exception:
                            pass

                return QuoteResponse(
                    canonical_symbol=instrument.canonical_symbol,
                    asset_class=instrument.asset_class,
                    currency="INR",
                    source=self.provider_name,
                    status=DataStatus.OK,
                    is_delayed=False,
                    price=round(float(ltp), 4),
                    open_price=float(pinfo["open"]) if pinfo.get("open") else None,
                    day_high=float(hl["max"]) if hl.get("max") else None,
                    day_low=float(hl["min"]) if hl.get("min") else None,
                    prev_close=float(pinfo["previousClose"]) if pinfo.get("previousClose") else None,
                    change_pct=round(float(pinfo["pChange"]), 4) if pinfo.get("pChange") is not None else None,
                    as_of=as_of_dt,
                )
        except Exception as exc:
            self._trigger_cooldown(30.0)
            return QuoteResponse(
                canonical_symbol=instrument.canonical_symbol,
                asset_class=instrument.asset_class,
                currency="INR",
                source=self.provider_name,
                status=DataStatus.UNAVAILABLE,
                error_detail=f"NSE live quote error: {exc}",
            )

    async def fetch_ohlcv(
        self, instrument: Instrument, timeframe: str = "1d", limit: int = 180
    ) -> MarketSeriesResponse:
        return MarketSeriesResponse(
            canonical_symbol=instrument.canonical_symbol,
            timeframe=timeframe,
            source=self.provider_name,
            status=DataStatus.UNSUPPORTED,
            error_detail="OHLCV chart bars routed via Yahoo Finance adapter",
        )
