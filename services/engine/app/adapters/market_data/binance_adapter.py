"""Binance public REST market data adapter (no API key required)."""

from datetime import datetime, timezone

import httpx

from app.adapters.market_data.base import MarketDataAdapter
from app.domain.models import (
    AssetClass,
    DataStatus,
    Instrument,
    MarketSeriesResponse,
    OHLCVBar,
    QuoteResponse,
)

_TIMEFRAME_MAP = {
    "1m": "1m",
    "5m": "5m",
    "15m": "15m",
    "1h": "1h",
    "4h": "4h",
    "1d": "1d",
    "1wk": "1w",
}


class BinanceMarketAdapter(MarketDataAdapter):
    provider_name = "binance_public"
    BASE_URL = "https://api.binance.com/api/v3"

    def __init__(self, timeout_seconds: float = 8.0) -> None:
        self._timeout = timeout_seconds

    def supports(self, instrument: Instrument) -> bool:
        return (
            instrument.asset_class == AssetClass.CRYPTO
            and "binance" in instrument.provider_symbols
        )

    async def fetch_quote(self, instrument: Instrument) -> QuoteResponse:
        symbol = instrument.provider_symbols.get("binance")
        if not symbol:
            return QuoteResponse(
                canonical_symbol=instrument.canonical_symbol,
                asset_class=instrument.asset_class,
                currency=instrument.currency,
                source=self.provider_name,
                status=DataStatus.UNSUPPORTED,
                error_detail="Missing binance symbol mapping",
            )
        try:
            async with httpx.AsyncClient(timeout=self._timeout) as client:
                resp = await client.get(
                    f"{self.BASE_URL}/ticker/24hr", params={"symbol": symbol}
                )
                if resp.status_code == 429:
                    return QuoteResponse(
                        canonical_symbol=instrument.canonical_symbol,
                        asset_class=instrument.asset_class,
                        currency=instrument.currency,
                        source=self.provider_name,
                        status=DataStatus.RATE_LIMITED,
                        error_detail="Binance public rate limit reached",
                    )
                resp.raise_for_status()
                data = resp.json()
                return QuoteResponse(
                    canonical_symbol=instrument.canonical_symbol,
                    asset_class=instrument.asset_class,
                    currency=instrument.currency,
                    source=self.provider_name,
                    status=DataStatus.OK,
                    is_delayed=False,
                    price=float(data["lastPrice"]),
                    open_price=float(data["openPrice"]),
                    day_high=float(data["highPrice"]),
                    day_low=float(data["lowPrice"]),
                    prev_close=float(data["prevClosePrice"]),
                    change_pct=float(data["priceChangePercent"]),
                    volume=float(data["volume"]),
                    as_of=datetime.now(timezone.utc),
                )
        except Exception as exc:
            return QuoteResponse(
                canonical_symbol=instrument.canonical_symbol,
                asset_class=instrument.asset_class,
                currency=instrument.currency,
                source=self.provider_name,
                status=DataStatus.UNAVAILABLE,
                error_detail=f"Binance request failed: {exc}",
            )

    async def fetch_ohlcv(
        self, instrument: Instrument, timeframe: str = "1d", limit: int = 180
    ) -> MarketSeriesResponse:
        symbol = instrument.provider_symbols.get("binance")
        interval = _TIMEFRAME_MAP.get(timeframe)
        if not symbol or not interval:
            return MarketSeriesResponse(
                canonical_symbol=instrument.canonical_symbol,
                timeframe=timeframe,
                source=self.provider_name,
                status=DataStatus.UNSUPPORTED,
                error_detail="Unsupported symbol or timeframe for Binance",
            )
        try:
            async with httpx.AsyncClient(timeout=self._timeout) as client:
                resp = await client.get(
                    f"{self.BASE_URL}/klines",
                    params={
                        "symbol": symbol,
                        "interval": interval,
                        "limit": max(1, min(limit, 500)),
                    },
                )
                if resp.status_code == 429:
                    return MarketSeriesResponse(
                        canonical_symbol=instrument.canonical_symbol,
                        timeframe=timeframe,
                        source=self.provider_name,
                        status=DataStatus.RATE_LIMITED,
                        error_detail="Binance public rate limit reached",
                    )
                resp.raise_for_status()
                raw_klines = resp.json()
                bars = [
                    OHLCVBar(
                        time=int(k[0] // 1000),
                        open=float(k[1]),
                        high=float(k[2]),
                        low=float(k[3]),
                        close=float(k[4]),
                        volume=float(k[5]),
                    )
                    for k in raw_klines
                ]
                return MarketSeriesResponse(
                    canonical_symbol=instrument.canonical_symbol,
                    timeframe=timeframe,
                    source=self.provider_name,
                    status=DataStatus.OK,
                    is_delayed=False,
                    delay_note="Binance public spot REST",
                    bars=bars,
                )
        except Exception as exc:
            return MarketSeriesResponse(
                canonical_symbol=instrument.canonical_symbol,
                timeframe=timeframe,
                source=self.provider_name,
                status=DataStatus.UNAVAILABLE,
                error_detail=f"Binance klines failed: {exc}",
            )
