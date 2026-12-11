"""Unit and contract tests for market data adapters & router."""

import asyncio
from fastapi.testclient import TestClient

from app.adapters.market_data.base import MarketDataAdapter, TTLCache
from app.adapters.market_data.router import MarketDataRouter
from app.domain.catalog import get_instrument_by_symbol
from app.domain.models import DataStatus, Instrument, MarketSeriesResponse, OHLCVBar, QuoteResponse
from app.main import app


class _FailingAdapter(MarketDataAdapter):
    provider_name = "failing_primary"

    def supports(self, instrument: Instrument) -> bool:
        return True

    async def fetch_quote(self, instrument: Instrument) -> QuoteResponse:
        return QuoteResponse(
            canonical_symbol=instrument.canonical_symbol,
            asset_class=instrument.asset_class,
            currency=instrument.currency,
            source=self.provider_name,
            status=DataStatus.UNAVAILABLE,
            error_detail="simulated outage",
        )

    async def fetch_ohlcv(
        self, instrument: Instrument, timeframe: str = "1d", limit: int = 180
    ) -> MarketSeriesResponse:
        return MarketSeriesResponse(
            canonical_symbol=instrument.canonical_symbol,
            timeframe=timeframe,
            source=self.provider_name,
            status=DataStatus.RATE_LIMITED,
            error_detail="simulated 429",
        )


class _FallbackAdapter(MarketDataAdapter):
    provider_name = "fallback_ok"

    def supports(self, instrument: Instrument) -> bool:
        return True

    async def fetch_quote(self, instrument: Instrument) -> QuoteResponse:
        return QuoteResponse(
            canonical_symbol=instrument.canonical_symbol,
            asset_class=instrument.asset_class,
            currency=instrument.currency,
            source=self.provider_name,
            status=DataStatus.DELAYED,
            is_delayed=True,
            price=2500.5,
        )

    async def fetch_ohlcv(
        self, instrument: Instrument, timeframe: str = "1d", limit: int = 180
    ) -> MarketSeriesResponse:
        return MarketSeriesResponse(
            canonical_symbol=instrument.canonical_symbol,
            timeframe=timeframe,
            source=self.provider_name,
            status=DataStatus.DELAYED,
            is_delayed=True,
            bars=[OHLCVBar(time=1700000000, open=100, high=105, low=99, close=104, volume=1000)],
        )


def test_ttl_cache_stores_and_retrieves() -> None:
    cache: TTLCache[int] = TTLCache(ttl_seconds=60)
    cache.set("k", 42)
    assert cache.get("k") == 42


def test_router_fails_over_without_fabricating_data() -> None:
    inst = get_instrument_by_symbol("NSE:RELIANCE")
    assert inst is not None
    router = MarketDataRouter(adapters=[_FailingAdapter(), _FallbackAdapter()])
    quote = asyncio.run(router.get_quote(inst))
    assert quote.source == "fallback_ok"
    assert quote.price == 2500.5
    assert quote.is_delayed is True

    series = asyncio.run(router.get_ohlcv(inst, timeframe="1d", limit=10))
    assert series.source == "fallback_ok"
    assert len(series.bars) == 1


def test_router_returns_unavailable_when_all_adapters_fail() -> None:
    inst = get_instrument_by_symbol("NSE:RELIANCE")
    assert inst is not None
    router = MarketDataRouter(adapters=[_FailingAdapter()])
    quote = asyncio.run(router.get_quote(inst))
    assert quote.status == DataStatus.UNAVAILABLE
    assert quote.price is None
    assert "simulated outage" in (quote.error_detail or "")


def test_unknown_instrument_returns_404() -> None:
    client = TestClient(app)
    res = client.get("/v1/market/quote/UNKNOWN:XYZ")
    assert res.status_code == 404


def test_every_catalog_instrument_has_supporting_adapter() -> None:
    from app.adapters.market_data.router import market_data_router
    from app.domain.catalog import DEFAULT_INSTRUMENTS

    for inst in DEFAULT_INSTRUMENTS:
        assert any(adapter.supports(inst) for adapter in market_data_router._adapters), (
            f"No supporting market data adapter for {inst.canonical_symbol}"
        )


def test_websocket_unknown_symbol_returns_error_message() -> None:
    client = TestClient(app)
    with client.websocket_connect("/v1/market/ws/UNKNOWN:XYZ") as ws:
        msg = ws.receive_json()
        assert msg["type"] == "error"


def test_dynamic_nse_and_bse_resolution() -> None:
    nse = get_instrument_by_symbol("NSE:ZOMATO")
    assert nse is not None
    assert nse.exchange == "NSE"
    assert nse.currency == "INR"
    assert nse.provider_symbols["yahoo"] == "ZOMATO.NS"

    bse = get_instrument_by_symbol("BSE:500325")
    assert bse is not None
    assert bse.exchange == "BSE"
    assert bse.provider_symbols["yahoo"] == "500325.BO"

    ns_direct = get_instrument_by_symbol("INFY.NS")
    assert ns_direct is not None
    assert ns_direct.canonical_symbol == "NSE:INFY"


def test_country_endpoints_and_batch_quotes() -> None:
    client = TestClient(app)
    r_countries = client.get("/v1/instruments/countries")
    assert r_countries.status_code == 200
    codes = {c["code"] for c in r_countries.json()}
    assert {"IN", "US", "UK", "DE", "JP", "CRYPTO", "ALL"}.issubset(codes)

    r_in = client.get("/v1/instruments/by-country/IN")
    assert r_in.status_code == 200
    assert any(item["canonical_symbol"] == "NSE:RELIANCE" for item in r_in.json())

    r_jp = client.get("/v1/instruments/by-country/JP")
    assert r_jp.status_code == 200
    assert any(item["canonical_symbol"] == "TSE:7203.T" for item in r_jp.json())

    r_dir_macro = client.get("/v1/instruments/directory/MACRO", params={"offset": 0, "limit": 10})
    assert r_dir_macro.status_code == 200
    body = r_dir_macro.json()
    assert body["country"] == "MACRO"
    assert len(body["instruments"]) >= 4
    assert body["total"] >= len(body["instruments"])


def test_market_session_status_and_endpoint() -> None:
    from datetime import datetime, timezone
    from app.domain.market_hours import get_market_session_status

    nse = get_instrument_by_symbol("NSE:RELIANCE")
    assert nse is not None
    # Mon 10:30 IST = Mon 05:00 UTC (NSE OPEN)
    nse_open = get_market_session_status(nse, datetime(2026, 12, 7, 5, 0, tzinfo=timezone.utc))
    assert nse_open["is_open"] is True
    assert nse_open["session_state"] == "OPEN"
    assert "IST" in nse_open["ist_time"]

    # Mon 18:30 IST = Mon 13:00 UTC (NSE CLOSED)
    nse_closed = get_market_session_status(nse, datetime(2026, 12, 7, 13, 0, tzinfo=timezone.utc))
    assert nse_closed["is_open"] is False
    assert nse_closed["session_state"] == "CLOSED"

    btc = get_instrument_by_symbol("CRYPTO:BTCUSDT")
    assert btc is not None
    btc_live = get_market_session_status(btc, datetime(2026, 12, 6, 3, 0, tzinfo=timezone.utc))
    assert btc_live["is_open"] is True
    assert btc_live["session_state"] == "LIVE_24_7"

    client = TestClient(app)
    res = client.get("/v1/market/session/NSE:RELIANCE")
    assert res.status_code == 200
    assert res.json()["exchange"] == "NSE"
    assert res.json()["trading_hours"] == "09:15 – 15:30 IST (Mon–Fri)"


def test_finnhub_adapter_supports_only_us_and_crypto_when_keyed() -> None:
    from app.adapters.market_data.finnhub_adapter import FinnhubMarketAdapter, resolve_finnhub_symbol

    aapl = get_instrument_by_symbol("NASDAQ:AAPL")
    rel = get_instrument_by_symbol("NSE:RELIANCE")
    btc = get_instrument_by_symbol("CRYPTO:BTCUSDT")
    assert aapl is not None and rel is not None and btc is not None

    assert resolve_finnhub_symbol(aapl) == "AAPL"
    assert resolve_finnhub_symbol(btc) == "BINANCE:BTCUSDT"
    assert resolve_finnhub_symbol(rel) is None

    adapter_with_key = FinnhubMarketAdapter(api_key="dummy-key")
    assert adapter_with_key.supports(aapl) is True
    assert adapter_with_key.supports(btc) is True
    assert adapter_with_key.supports(rel) is False

    adapter_no_key = FinnhubMarketAdapter(api_key="")
    assert adapter_no_key.supports(aapl) is False

    ohlcv = asyncio.run(adapter_with_key.fetch_ohlcv(aapl))
    assert ohlcv.status == DataStatus.UNSUPPORTED


def test_nse_india_adapter_supports_nse_only_and_never_fabricates() -> None:
    from app.adapters.market_data.nse_adapter import NseIndiaMarketAdapter

    nse_rel = get_instrument_by_symbol("NSE:RELIANCE")
    nse_nifty = get_instrument_by_symbol("NSE:NIFTY50")
    bse_sensex = get_instrument_by_symbol("BSE:SENSEX")
    us_aapl = get_instrument_by_symbol("NASDAQ:AAPL")
    assert nse_rel and nse_nifty and bse_sensex and us_aapl

    adapter = NseIndiaMarketAdapter()
    assert adapter.supports(nse_rel) is True
    assert adapter.supports(nse_nifty) is True
    assert adapter.supports(bse_sensex) is False
    assert adapter.supports(us_aapl) is False

    adapter._trigger_cooldown(30.0)
    cooled = asyncio.run(adapter.fetch_quote(nse_rel))
    assert cooled.status == DataStatus.UNAVAILABLE
    assert cooled.price is None


def test_yahoo_session_aware_freshness_and_fast_fail_on_timeout(monkeypatch) -> None:
    import time as _time
    import httpx
    from app.adapters.market_data import yahoo_adapter

    rel = get_instrument_by_symbol("NSE:RELIANCE")
    assert rel is not None

    now_ts = _time.time()

    # 1. Closed market official close (5 hours old) -> OK, not falsely marked DELAYED
    monkeypatch.setattr(yahoo_adapter, "get_market_session_status", lambda _inst: {"is_open": False})
    q_closed = yahoo_adapter._quote_from_meta(
        {"regularMarketPrice": 1295.5, "previousClose": 1290.0, "regularMarketTime": int(now_ts - 5 * 3600)},
        None,
        rel,
    )
    assert q_closed is not None
    assert q_closed.status == DataStatus.OK
    assert q_closed.is_delayed is False

    # 2. Open market stale quote (20 min old) -> DELAYED; fresh (30s) -> OK
    monkeypatch.setattr(yahoo_adapter, "get_market_session_status", lambda _inst: {"is_open": True})
    q_stale = yahoo_adapter._quote_from_meta(
        {"regularMarketPrice": 1295.5, "previousClose": 1290.0, "regularMarketTime": int(now_ts - 1200)},
        None,
        rel,
    )
    assert q_stale is not None
    assert q_stale.status == DataStatus.DELAYED
    assert q_stale.is_delayed is True

    q_live = yahoo_adapter._quote_from_meta(
        {"regularMarketPrice": 1295.5, "previousClose": 1290.0, "regularMarketTime": int(now_ts - 30)},
        None,
        rel,
    )
    assert q_live is not None
    assert q_live.status == DataStatus.OK
    assert q_live.is_delayed is False

    # 3. Daily 1d bars are OK (not delayed); stale 1m intraday bar during open session -> DELAYED
    daily_bars = [OHLCVBar(time=int(now_ts - 86400), open=100, high=102, low=99, close=101, volume=1000)]
    st_daily, del_daily, _ = yahoo_adapter._assess_ohlcv_freshness(daily_bars, rel, "1d")
    assert st_daily == DataStatus.OK
    assert del_daily is False

    stale_1m = [OHLCVBar(time=int(now_ts - 1800), open=100, high=102, low=99, close=101, volume=100)]
    st_1m, del_1m, _ = yahoo_adapter._assess_ohlcv_freshness(stale_1m, rel, "1m")
    assert st_1m == DataStatus.DELAYED
    assert del_1m is True

    # 4. Timeout fast-fail returns UNAVAILABLE with zero fabricated price/bars
    adapter = yahoo_adapter.YahooMarketAdapter()

    def _raise_timeout(*_args, **_kwargs):
        raise httpx.ReadTimeout("simulated timeout")

    monkeypatch.setattr(adapter._client, "get", _raise_timeout)
    q_to = adapter._fetch_quote_sync(rel)
    assert q_to.status == DataStatus.UNAVAILABLE
    assert q_to.price is None

    s_to = adapter._fetch_ohlcv_sync(rel, "1d", 50)
    assert s_to.status == DataStatus.UNAVAILABLE
    assert s_to.bars == []


