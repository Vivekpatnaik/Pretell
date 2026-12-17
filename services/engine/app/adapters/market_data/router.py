"""Provider router with caching, single-call Yahoo Spark batching, and zero-fabrication resilience."""

import asyncio
import time

from app.adapters.market_data.base import MarketDataAdapter, TTLCache
from app.adapters.market_data.binance_adapter import BinanceMarketAdapter
from app.adapters.market_data.finnhub_adapter import FinnhubMarketAdapter
from app.adapters.market_data.frankfurter_adapter import FrankfurterFXAdapter
from app.adapters.market_data.fred_adapter import FredBondAdapter
from app.adapters.market_data.nse_adapter import BrokerLiveQuoteAdapter, NseIndiaMarketAdapter
from app.adapters.market_data.yahoo_adapter import YahooMarketAdapter
from app.domain.models import AssetClass, DataStatus, Instrument, MarketSeriesResponse, QuoteResponse


class MarketDataRouter:
    """Routes quote & OHLCV requests across configured adapters with TTL caching."""

    def __init__(self, adapters: list[MarketDataAdapter] | None = None) -> None:
        self._broker_live = BrokerLiveQuoteAdapter()
        self._nse_live = NseIndiaMarketAdapter()
        self._finnhub = FinnhubMarketAdapter()
        self._yahoo = YahooMarketAdapter()
        self._adapters: list[MarketDataAdapter] = adapters or [
            BinanceMarketAdapter(),
            FredBondAdapter(),
            FrankfurterFXAdapter(),
            self._broker_live,
            self._nse_live,
            self._finnhub,
            self._yahoo,
        ]
        self._quote_cache: TTLCache[QuoteResponse] = TTLCache(ttl_seconds=2)
        self._ohlcv_cache: TTLCache[MarketSeriesResponse] = TTLCache(ttl_seconds=10)
        self._long_history_cache: TTLCache[MarketSeriesResponse] = TTLCache(ttl_seconds=1800)
        self._last_real_quotes: dict[str, tuple[float, QuoteResponse]] = {}
        self._last_real_ohlcv: dict[str, tuple[float, MarketSeriesResponse]] = {}
        self._inflight_quotes: dict[str, asyncio.Task[QuoteResponse]] = {}
        self._inflight_ohlcv: dict[str, asyncio.Task[MarketSeriesResponse]] = {}

    async def get_quote(self, instrument: Instrument, force_refresh: bool = False) -> QuoteResponse:
        if not force_refresh:
            cached = self._quote_cache.get(instrument.canonical_symbol)
            if cached is not None:
                return cached
            existing = self._inflight_quotes.get(instrument.canonical_symbol)
            if existing is not None:
                return await existing

        async def _load_quote() -> QuoteResponse:
            if instrument.asset_class == AssetClass.OPTION and instrument.exchange in ("NFO", "BFO"):
                from app.engines.options import fetch_live_option_contract_quote

                opt_res = await fetch_live_option_contract_quote(instrument)
                if opt_res.status in (DataStatus.OK, DataStatus.DELAYED) and opt_res.price is not None:
                    self._quote_cache.set(instrument.canonical_symbol, opt_res)
                    self._last_real_quotes[instrument.canonical_symbol] = (time.monotonic(), opt_res)
                return opt_res

            errors: list[str] = []
            rate_limited = False
            for adapter in self._adapters:
                if not adapter.supports(instrument):
                    continue
                res = await adapter.fetch_quote(instrument)
                if res.status in (DataStatus.OK, DataStatus.DELAYED) and res.price is not None:
                    self._quote_cache.set(instrument.canonical_symbol, res)
                    self._last_real_quotes[instrument.canonical_symbol] = (time.monotonic(), res)
                    return res
                if res.status == DataStatus.RATE_LIMITED:
                    rate_limited = True
                errors.append(f"{adapter.provider_name}: {res.error_detail or res.status.value}")

            # If temporarily rate-limited, return last known REAL exchange quote up to 120s old marked delayed
            if rate_limited:
                stale = self._last_real_quotes.get(instrument.canonical_symbol)
                if stale and (time.monotonic() - stale[0]) <= 120.0:
                    return stale[1].model_copy(update={"status": DataStatus.DELAYED, "is_delayed": True})

            return QuoteResponse(
                canonical_symbol=instrument.canonical_symbol,
                asset_class=instrument.asset_class,
                currency=instrument.currency,
                source="router",
                status=DataStatus.RATE_LIMITED if rate_limited else DataStatus.UNAVAILABLE,
                error_detail="; ".join(errors) if errors else "No supporting market data adapter",
            )

        task = asyncio.create_task(_load_quote())
        self._inflight_quotes[instrument.canonical_symbol] = task
        try:
            return await task
        finally:
            if self._inflight_quotes.get(instrument.canonical_symbol) is task:
                self._inflight_quotes.pop(instrument.canonical_symbol, None)

    async def get_batch_quotes(self, instruments: list[Instrument]) -> list[QuoteResponse]:
        """Fetch quotes efficiently: uses v7/finance/spark for Yahoo stocks/ETFs in 1 call per 20 symbols."""
        results: dict[str, QuoteResponse] = {}
        uncached_yahoo: list[Instrument] = []
        uncached_other: list[Instrument] = []

        for inst in instruments:
            cached = self._quote_cache.get(inst.canonical_symbol)
            if cached is not None:
                results[inst.canonical_symbol] = cached
                continue
            first_adapter = next((a for a in self._adapters if a.supports(inst)), None)
            if first_adapter in (self._yahoo, self._finnhub, self._nse_live) and self._yahoo.supports(inst):
                uncached_yahoo.append(inst)
            else:
                uncached_other.append(inst)

        if uncached_yahoo:
            spark_map = await self._yahoo.fetch_batch_quotes(uncached_yahoo)
            now = time.monotonic()
            for sym, q in spark_map.items():
                self._quote_cache.set(sym, q)
                self._last_real_quotes[sym] = (now, q)
                results[sym] = q

            # If Yahoo Spark skipped/throttled any US symbols, rescue via Finnhub (bounded)
            missing_us = [
                inst for inst in uncached_yahoo
                if inst.canonical_symbol not in results and self._finnhub.supports(inst)
            ][:12]
            if missing_us:
                fh_quotes = await asyncio.gather(
                    *(self._finnhub.fetch_quote(inst) for inst in missing_us),
                    return_exceptions=True,
                )
                for inst, q in zip(missing_us, fh_quotes):
                    if isinstance(q, QuoteResponse) and q.status in (DataStatus.OK, DataStatus.DELAYED) and q.price is not None:
                        self._quote_cache.set(inst.canonical_symbol, q)
                        self._last_real_quotes[inst.canonical_symbol] = (now, q)
                        results[inst.canonical_symbol] = q

            # Stale fallback (up to 120s) for any symbol temporarily skipped during 429 cooldown
            for inst in uncached_yahoo:
                if inst.canonical_symbol not in results:
                    stale = self._last_real_quotes.get(inst.canonical_symbol)
                    if stale and (now - stale[0]) <= 120.0:
                        results[inst.canonical_symbol] = stale[1].model_copy(
                            update={"status": DataStatus.DELAYED, "is_delayed": True}
                        )

        if uncached_other:
            other_quotes = await asyncio.gather(
                *(self.get_quote(inst) for inst in uncached_other),
                return_exceptions=True,
            )
            for inst, q in zip(uncached_other, other_quotes):
                if isinstance(q, QuoteResponse):
                    results[inst.canonical_symbol] = q

        return [results[i.canonical_symbol] for i in instruments if i.canonical_symbol in results]

    async def get_ohlcv(
        self, instrument: Instrument, timeframe: str = "1d", limit: int = 180, force_refresh: bool = False
    ) -> MarketSeriesResponse:
        cache_key = f"{instrument.canonical_symbol}:{timeframe}:{limit}"
        if not force_refresh:
            cached = self._ohlcv_cache.get(cache_key)
            if cached is not None:
                return cached
            existing = self._inflight_ohlcv.get(cache_key)
            if existing is not None:
                return await existing

        async def _load_ohlcv() -> MarketSeriesResponse:
            errors: list[str] = []
            rate_limited = False
            for adapter in self._adapters:
                if not adapter.supports(instrument):
                    continue
                res = await adapter.fetch_ohlcv(instrument, timeframe=timeframe, limit=limit)
                if res.status in (DataStatus.OK, DataStatus.DELAYED) and res.bars:
                    self._ohlcv_cache.set(cache_key, res)
                    self._last_real_ohlcv[cache_key] = (time.monotonic(), res)
                    return res
                if res.status == DataStatus.RATE_LIMITED:
                    rate_limited = True
                errors.append(f"{adapter.provider_name}: {res.error_detail or res.status.value}")

            if rate_limited:
                stale = self._last_real_ohlcv.get(cache_key)
                if stale and (time.monotonic() - stale[0]) <= 300.0:
                    return stale[1].model_copy(update={"status": DataStatus.DELAYED, "is_delayed": True})

            return MarketSeriesResponse(
                canonical_symbol=instrument.canonical_symbol,
                timeframe=timeframe,
                source="router",
                status=DataStatus.RATE_LIMITED if rate_limited else DataStatus.UNAVAILABLE,
                bars=[],
                error_detail="; ".join(errors) if errors else "No supporting OHLCV adapter",
            )

        task = asyncio.create_task(_load_ohlcv())
        self._inflight_ohlcv[cache_key] = task
        try:
            return await task
        finally:
            if self._inflight_ohlcv.get(cache_key) is task:
                self._inflight_ohlcv.pop(cache_key, None)

    async def get_long_ohlcv(
        self, instrument: Instrument, period: str = "10y", limit: int = 2600, force_refresh: bool = False
    ) -> MarketSeriesResponse:
        """Fetch up to 10 years of daily real OHLCV history for ML training (cached 30 min)."""
        cache_key = f"{instrument.canonical_symbol}:long:{period}"
        if not force_refresh:
            cached = self._long_history_cache.get(cache_key)
            if cached is not None:
                return cached

        if self._yahoo.supports(instrument):
            res = await self._yahoo.fetch_long_ohlcv(instrument, period=period, limit=limit)
            if res.status in (DataStatus.OK, DataStatus.DELAYED) and len(res.bars) >= 60:
                self._long_history_cache.set(cache_key, res)
                return res

        fallback = await self.get_ohlcv(instrument, timeframe="1d", limit=500)
        if fallback.status in (DataStatus.OK, DataStatus.DELAYED) and fallback.bars:
            self._long_history_cache.set(cache_key, fallback)
        return fallback


market_data_router = MarketDataRouter()
