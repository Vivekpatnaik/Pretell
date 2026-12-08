"""Finnhub REST adapter for US equities/ETFs, crypto quotes, company profile, metrics, and news."""

from datetime import datetime, timezone
import time

import httpx

from app.adapters.market_data.base import MarketDataAdapter
from app.core.config import get_settings
from app.domain.models import (
    AssetClass,
    DataStatus,
    Instrument,
    MarketSeriesResponse,
    QuoteResponse,
)

_US_EXCHANGES = {"NASDAQ", "NYSE", "AMEX", "ARCA", "BATS", "NYSEARCA", "US"}


def resolve_finnhub_symbol(instrument: Instrument) -> str | None:
    """Return Finnhub ticker symbol for supported free-tier assets (US equities/ETFs & crypto)."""
    explicit = instrument.provider_symbols.get("finnhub")
    if explicit:
        return explicit.strip()

    if instrument.asset_class == AssetClass.CRYPTO:
        binance_sym = instrument.provider_symbols.get("binance")
        if binance_sym:
            return f"BINANCE:{binance_sym.strip().upper()}"
        return None

    if instrument.asset_class not in (AssetClass.EQUITY, AssetClass.ETF):
        return None

    exchange = instrument.exchange.upper()
    if exchange in _US_EXCHANGES:
        raw_sym = (instrument.provider_symbols.get("yahoo") or instrument.canonical_symbol.split(":")[-1]).strip()
        if "." in raw_sym and raw_sym.split(".")[-1].upper() in {"NS", "BO", "L", "DE", "T", "TO", "HK", "AX", "PA", "SI", "KS", "SW"}:
            return None
        return raw_sym.upper()

    return None


class FinnhubMarketAdapter(MarketDataAdapter):
    """Real-time US equity & crypto quote adapter backed by Finnhub REST API."""

    provider_name = "finnhub"
    BASE_URL = "https://finnhub.io/api/v1"

    def __init__(self, api_key: str | None = None, timeout_seconds: float = 8.0) -> None:
        self._explicit_api_key = api_key
        self._timeout = timeout_seconds
        self._cooldown_until: float = 0.0

    @property
    def api_key(self) -> str:
        if self._explicit_api_key is not None:
            return self._explicit_api_key.strip()
        return get_settings().finnhub_api_key.strip()

    def _in_cooldown(self) -> bool:
        return time.monotonic() < self._cooldown_until

    def _trigger_cooldown(self, seconds: float = 15.0) -> None:
        self._cooldown_until = max(self._cooldown_until, time.monotonic() + seconds)

    def supports(self, instrument: Instrument) -> bool:
        return bool(self.api_key) and resolve_finnhub_symbol(instrument) is not None

    async def fetch_quote(self, instrument: Instrument) -> QuoteResponse:
        token = self.api_key
        symbol = resolve_finnhub_symbol(instrument)
        if not token or not symbol:
            return QuoteResponse(
                canonical_symbol=instrument.canonical_symbol,
                asset_class=instrument.asset_class,
                currency=instrument.currency,
                source=self.provider_name,
                status=DataStatus.UNSUPPORTED,
                error_detail="Symbol or Finnhub API key not configured",
            )

        if self._in_cooldown():
            return QuoteResponse(
                canonical_symbol=instrument.canonical_symbol,
                asset_class=instrument.asset_class,
                currency=instrument.currency,
                source=self.provider_name,
                status=DataStatus.RATE_LIMITED,
                error_detail="Finnhub temporary rate-limit cooldown active",
            )

        try:
            async with httpx.AsyncClient(timeout=self._timeout) as client:
                resp = await client.get(
                    f"{self.BASE_URL}/quote",
                    params={"symbol": symbol},
                    headers={"X-Finnhub-Token": token},
                )
            if resp.status_code == 429:
                self._trigger_cooldown(15.0)
                return QuoteResponse(
                    canonical_symbol=instrument.canonical_symbol,
                    asset_class=instrument.asset_class,
                    currency=instrument.currency,
                    source=self.provider_name,
                    status=DataStatus.RATE_LIMITED,
                    error_detail="Finnhub rate limit (429)",
                )
            if resp.status_code in (401, 403):
                return QuoteResponse(
                    canonical_symbol=instrument.canonical_symbol,
                    asset_class=instrument.asset_class,
                    currency=instrument.currency,
                    source=self.provider_name,
                    status=DataStatus.UNAVAILABLE,
                    error_detail=f"Finnhub auth/access error ({resp.status_code})",
                )
            resp.raise_for_status()
            payload = resp.json()
            price = payload.get("c")
            if price is None or float(price) <= 0:
                return QuoteResponse(
                    canonical_symbol=instrument.canonical_symbol,
                    asset_class=instrument.asset_class,
                    currency=instrument.currency,
                    source=self.provider_name,
                    status=DataStatus.UNAVAILABLE,
                    error_detail="Finnhub returned empty quote",
                )

            price_f = round(float(price), 4)
            prev_close = float(payload["pc"]) if payload.get("pc") else None
            change_pct = float(payload["dp"]) if payload.get("dp") is not None else None
            if change_pct is None and prev_close and prev_close > 0:
                change_pct = ((price_f - prev_close) / prev_close) * 100.0
            ts = payload.get("t")
            as_of = (
                datetime.fromtimestamp(int(ts), tz=timezone.utc)
                if ts and int(ts) > 0
                else datetime.now(timezone.utc)
            )
            return QuoteResponse(
                canonical_symbol=instrument.canonical_symbol,
                asset_class=instrument.asset_class,
                currency=instrument.currency,
                source=self.provider_name,
                status=DataStatus.OK,
                is_delayed=False,
                price=price_f,
                open_price=round(float(payload["o"]), 4) if payload.get("o") else None,
                day_high=round(float(payload["h"]), 4) if payload.get("h") else None,
                day_low=round(float(payload["l"]), 4) if payload.get("l") else None,
                prev_close=round(prev_close, 4) if prev_close else None,
                change_pct=round(change_pct, 3) if change_pct is not None else None,
                as_of=as_of,
            )
        except Exception as exc:
            return QuoteResponse(
                canonical_symbol=instrument.canonical_symbol,
                asset_class=instrument.asset_class,
                currency=instrument.currency,
                source=self.provider_name,
                status=DataStatus.UNAVAILABLE,
                error_detail=f"Finnhub quote error: {exc}",
            )

    async def fetch_ohlcv(
        self, instrument: Instrument, timeframe: str = "1d", limit: int = 180
    ) -> MarketSeriesResponse:
        """Free-tier Finnhub does not include historical candles; defer cleanly to OHLCV adapters."""
        return MarketSeriesResponse(
            canonical_symbol=instrument.canonical_symbol,
            timeframe=timeframe,
            source=self.provider_name,
            status=DataStatus.UNSUPPORTED,
            bars=[],
            error_detail="Finnhub candles disabled on free tier; deferring to OHLCV provider",
        )
