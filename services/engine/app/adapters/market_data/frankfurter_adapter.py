"""Frankfurter (ECB reference rates) Forex market data adapter."""

from datetime import date, datetime, timedelta, timezone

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


class FrankfurterFXAdapter(MarketDataAdapter):
    provider_name = "frankfurter_ecb"
    BASE_URL = "https://api.frankfurter.dev/v1"

    def __init__(self, timeout_seconds: float = 8.0) -> None:
        self._timeout = timeout_seconds

    def supports(self, instrument: Instrument) -> bool:
        return (
            instrument.asset_class == AssetClass.FOREX
            and "frankfurter" in instrument.provider_symbols
        )

    def _parse_pair(self, instrument: Instrument) -> tuple[str, str] | None:
        raw = instrument.provider_symbols.get("frankfurter", "")
        if "/" not in raw:
            return None
        base, quote = raw.split("/", 1)
        return base.strip().upper(), quote.strip().upper()

    async def fetch_quote(self, instrument: Instrument) -> QuoteResponse:
        pair = self._parse_pair(instrument)
        if not pair:
            return QuoteResponse(
                canonical_symbol=instrument.canonical_symbol,
                asset_class=instrument.asset_class,
                currency=instrument.currency,
                source=self.provider_name,
                status=DataStatus.UNSUPPORTED,
                error_detail="Invalid Frankfurter FX pair mapping",
            )
        base, quote = pair
        try:
            async with httpx.AsyncClient(timeout=self._timeout) as client:
                resp = await client.get(
                    f"{self.BASE_URL}/latest", params={"base": base, "symbols": quote}
                )
                resp.raise_for_status()
                data = resp.json()
                rate = float(data["rates"][quote])
                return QuoteResponse(
                    canonical_symbol=instrument.canonical_symbol,
                    asset_class=instrument.asset_class,
                    currency=instrument.currency,
                    source=self.provider_name,
                    status=DataStatus.DELAYED,
                    is_delayed=True,
                    price=rate,
                    as_of=datetime.now(timezone.utc),
                )
        except Exception as exc:
            return QuoteResponse(
                canonical_symbol=instrument.canonical_symbol,
                asset_class=instrument.asset_class,
                currency=instrument.currency,
                source=self.provider_name,
                status=DataStatus.UNAVAILABLE,
                error_detail=f"Frankfurter FX failed: {exc}",
            )

    async def fetch_ohlcv(
        self, instrument: Instrument, timeframe: str = "1d", limit: int = 180
    ) -> MarketSeriesResponse:
        pair = self._parse_pair(instrument)
        if not pair or timeframe not in ("1d", "1wk"):
            return MarketSeriesResponse(
                canonical_symbol=instrument.canonical_symbol,
                timeframe=timeframe,
                source=self.provider_name,
                status=DataStatus.UNSUPPORTED,
                error_detail="Frankfurter supports daily/weekly FX reference rates only",
            )
        base, quote = pair
        end_d = date.today()
        start_d = end_d - timedelta(days=max(30, min(limit * 2, 730)))
        try:
            async with httpx.AsyncClient(timeout=self._timeout) as client:
                resp = await client.get(
                    f"{self.BASE_URL}/{start_d.isoformat()}..{end_d.isoformat()}",
                    params={"base": base, "symbols": quote},
                )
                resp.raise_for_status()
                rates_by_date: dict[str, dict[str, float]] = resp.json().get("rates", {})
                bars: list[OHLCVBar] = []
                for ds in sorted(rates_by_date.keys())[-limit:]:
                    val = float(rates_by_date[ds][quote])
                    ts = int(
                        datetime.strptime(ds, "%Y-%m-%d")
                        .replace(tzinfo=timezone.utc)
                        .timestamp()
                    )
                    bars.append(
                        OHLCVBar(
                            time=ts, open=val, high=val, low=val, close=val, volume=0.0
                        )
                    )
                return MarketSeriesResponse(
                    canonical_symbol=instrument.canonical_symbol,
                    timeframe=timeframe,
                    source=self.provider_name,
                    status=DataStatus.DELAYED,
                    is_delayed=True,
                    delay_note="ECB daily FX reference rate (close-only series)",
                    bars=bars,
                )
        except Exception as exc:
            return MarketSeriesResponse(
                canonical_symbol=instrument.canonical_symbol,
                timeframe=timeframe,
                source=self.provider_name,
                status=DataStatus.UNAVAILABLE,
                error_detail=f"Frankfurter series failed: {exc}",
            )
