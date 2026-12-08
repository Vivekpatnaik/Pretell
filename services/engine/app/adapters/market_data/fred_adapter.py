"""Optional FRED (Federal Reserve Economic Data) adapter for sovereign bond yields."""

from datetime import datetime, timezone

import httpx

from app.adapters.market_data.base import MarketDataAdapter
from app.core.config import get_settings
from app.domain.models import (
    AssetClass,
    DataStatus,
    Instrument,
    MarketSeriesResponse,
    OHLCVBar,
    QuoteResponse,
)


class FredBondAdapter(MarketDataAdapter):
    provider_name = "fred"
    BASE_URL = "https://api.stlouisfed.org/fred/series/observations"

    def supports(self, instrument: Instrument) -> bool:
        settings = get_settings()
        return (
            bool(settings.fred_api_key)
            and instrument.asset_class == AssetClass.BOND
            and "fred" in instrument.provider_symbols
        )

    async def fetch_quote(self, instrument: Instrument) -> QuoteResponse:
        series_id = instrument.provider_symbols.get("fred")
        api_key = get_settings().fred_api_key
        if not series_id or not api_key:
            return QuoteResponse(
                canonical_symbol=instrument.canonical_symbol,
                asset_class=instrument.asset_class,
                currency=instrument.currency,
                source=self.provider_name,
                status=DataStatus.UNAVAILABLE,
                error_detail="FRED_API_KEY not configured",
            )
        try:
            async with httpx.AsyncClient(timeout=8.0) as client:
                resp = await client.get(
                    self.BASE_URL,
                    params={
                        "series_id": series_id,
                        "api_key": api_key,
                        "file_type": "json",
                        "sort_order": "desc",
                        "limit": 5,
                    },
                )
                resp.raise_for_status()
                obs = [o for o in resp.json().get("observations", []) if o.get("value") not in (".", None)]
                if not obs:
                    return QuoteResponse(
                        canonical_symbol=instrument.canonical_symbol,
                        asset_class=instrument.asset_class,
                        currency=instrument.currency,
                        source=self.provider_name,
                        status=DataStatus.UNAVAILABLE,
                        error_detail="No numeric FRED observations returned",
                    )
                latest = float(obs[0]["value"])
                return QuoteResponse(
                    canonical_symbol=instrument.canonical_symbol,
                    asset_class=instrument.asset_class,
                    currency=instrument.currency,
                    source=self.provider_name,
                    status=DataStatus.DELAYED,
                    is_delayed=True,
                    price=latest,
                    as_of=datetime.now(timezone.utc),
                )
        except Exception as exc:
            return QuoteResponse(
                canonical_symbol=instrument.canonical_symbol,
                asset_class=instrument.asset_class,
                currency=instrument.currency,
                source=self.provider_name,
                status=DataStatus.UNAVAILABLE,
                error_detail=f"FRED request failed: {exc}",
            )

    async def fetch_ohlcv(
        self, instrument: Instrument, timeframe: str = "1d", limit: int = 180
    ) -> MarketSeriesResponse:
        series_id = instrument.provider_symbols.get("fred")
        api_key = get_settings().fred_api_key
        if not series_id or not api_key or timeframe != "1d":
            return MarketSeriesResponse(
                canonical_symbol=instrument.canonical_symbol,
                timeframe=timeframe,
                source=self.provider_name,
                status=DataStatus.UNSUPPORTED,
                error_detail="FRED supports daily yield series when FRED_API_KEY is set",
            )
        try:
            async with httpx.AsyncClient(timeout=8.0) as client:
                resp = await client.get(
                    self.BASE_URL,
                    params={
                        "series_id": series_id,
                        "api_key": api_key,
                        "file_type": "json",
                        "sort_order": "desc",
                        "limit": min(limit, 500),
                    },
                )
                resp.raise_for_status()
                obs = [o for o in resp.json().get("observations", []) if o.get("value") not in (".", None)]
                bars: list[OHLCVBar] = []
                for o in reversed(obs):
                    val = float(o["value"])
                    ts = int(
                        datetime.strptime(o["date"], "%Y-%m-%d")
                        .replace(tzinfo=timezone.utc)
                        .timestamp()
                    )
                    bars.append(OHLCVBar(time=ts, open=val, high=val, low=val, close=val, volume=0.0))
                return MarketSeriesResponse(
                    canonical_symbol=instrument.canonical_symbol,
                    timeframe=timeframe,
                    source=self.provider_name,
                    status=DataStatus.DELAYED,
                    is_delayed=True,
                    delay_note="FRED daily Treasury yield series",
                    bars=bars,
                )
        except Exception as exc:
            return MarketSeriesResponse(
                canonical_symbol=instrument.canonical_symbol,
                timeframe=timeframe,
                source=self.provider_name,
                status=DataStatus.UNAVAILABLE,
                error_detail=f"FRED series failed: {exc}",
            )
