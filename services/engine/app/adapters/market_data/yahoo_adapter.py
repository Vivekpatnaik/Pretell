"""Yahoo Finance adapter using single-HTTP v8/chart & v7/spark batching with 429 cooldown protection."""

from __future__ import annotations

import asyncio
from concurrent.futures import ThreadPoolExecutor
from datetime import datetime, timezone
import math
import time
from typing import Any

import httpx
import pandas as pd
import yfinance as yf

from app.adapters.market_data.base import MarketDataAdapter
from app.domain.market_hours import get_market_session_status
from app.domain.models import (
    AssetClass,
    DataStatus,
    Instrument,
    MarketSeriesResponse,
    OHLCVBar,
    QuoteResponse,
)

_PERIOD_BY_TIMEFRAME = {
    "1m": "5d",
    "5m": "1mo",
    "15m": "1mo",
    "1h": "3mo",
    "4h": "3mo",
    "1d": "1y",
    "1wk": "5y",
}

_YAHOO_HEADERS = {
    "User-Agent": (
        "Mozilla/5.0 (Windows NT 10.0; Win64; x64) "
        "AppleWebKit/537.36 (KHTML, like Gecko) Chrome/131.0.0.0 Safari/537.36"
    ),
    "Accept": "application/json,text/plain,*/*",
}


def _quote_from_meta(meta: dict[str, Any], indicators: dict[str, Any] | None, instrument: Instrument) -> QuoteResponse | None:
    price = meta.get("regularMarketPrice")
    if price is None or not math.isfinite(float(price)) or float(price) <= 0:
        return None
    px = float(price)
    prev = meta.get("previousClose") or meta.get("chartPreviousClose") or px
    prev_c = float(prev) if prev and float(prev) > 0 else px
    chg = ((px - prev_c) / prev_c * 100.0) if prev_c > 0 else 0.0

    rmt = meta.get("regularMarketTime")
    quote_ts = (
        datetime.fromtimestamp(int(rmt), tz=timezone.utc)
        if isinstance(rmt, (int, float)) and rmt > 1_000_000_000
        else datetime.now(timezone.utc)
    )
    age_sec = max(0.0, (datetime.now(timezone.utc) - quote_ts).total_seconds())
    try:
        sess_open = bool(get_market_session_status(instrument).get("is_open"))
    except Exception:
        sess_open = True
    is_fresh = isinstance(rmt, (int, float)) and (
        age_sec <= 300.0 if sess_open else age_sec <= 7 * 86400.0
    )

    open_px: float | None = None
    if indicators:
        try:
            q_arr = (indicators.get("quote") or [{}])[0]
            opens = [v for v in (q_arr.get("open") or []) if isinstance(v, (int, float)) and math.isfinite(v)]
            if opens:
                open_px = float(opens[0])
        except Exception:
            pass

    dh = meta.get("regularMarketDayHigh")
    dl = meta.get("regularMarketDayLow")
    vol = meta.get("regularMarketVolume")
    curr = str(meta.get("currency") or instrument.currency).upper()

    return QuoteResponse(
        canonical_symbol=instrument.canonical_symbol,
        asset_class=instrument.asset_class,
        currency=curr,
        source="yahoo_finance",
        status=DataStatus.OK if is_fresh else DataStatus.DELAYED,
        is_delayed=not is_fresh,
        price=round(px, 6),
        open_price=round(open_px, 6) if open_px else None,
        day_high=round(float(dh), 6) if isinstance(dh, (int, float)) and dh > 0 else None,
        day_low=round(float(dl), 6) if isinstance(dl, (int, float)) and dl > 0 else None,
        prev_close=round(prev_c, 6),
        change_pct=round(chg, 4),
        volume=float(vol) if isinstance(vol, (int, float)) and vol >= 0 else None,
        as_of=quote_ts,
    )


def _assess_ohlcv_freshness(
    bars: list[OHLCVBar], instrument: Instrument, timeframe: str
) -> tuple[DataStatus, bool, str]:
    """Determine honest freshness status for real exchange OHLCV bars."""
    try:
        sess_open = bool(get_market_session_status(instrument).get("is_open"))
    except Exception:
        sess_open = False
    if sess_open and timeframe in ("1m", "5m", "15m") and bars:
        age_sec = max(0.0, time.time() - float(bars[-1].time))
        if age_sec > 900.0:
            return (
                DataStatus.DELAYED,
                True,
                "Yahoo Finance intraday feed lagging >15m (real exchange bars)",
            )
    return (
        DataStatus.OK,
        False,
        "Yahoo Finance public feed (real exchange bars)",
    )


class YahooMarketAdapter(MarketDataAdapter):
    provider_name = "yahoo_finance"

    def __init__(self) -> None:
        self._client = httpx.Client(headers=_YAHOO_HEADERS, timeout=5.5, follow_redirects=True)
        self._cooldown_until: float = 0.0
        self._host_idx: int = 0

    def _next_host(self) -> str:
        self._host_idx = (self._host_idx + 1) % 2
        return "https://query1.finance.yahoo.com" if self._host_idx == 0 else "https://query2.finance.yahoo.com"

    def _in_cooldown(self) -> bool:
        return time.monotonic() < self._cooldown_until

    def _trigger_cooldown(self, seconds: float = 15.0) -> None:
        self._cooldown_until = max(self._cooldown_until, time.monotonic() + seconds)

    def supports(self, instrument: Instrument) -> bool:
        return "yahoo" in instrument.provider_symbols

    def _fetch_quote_sync(self, instrument: Instrument) -> QuoteResponse:
        symbol = instrument.provider_symbols.get("yahoo")
        if not symbol:
            return QuoteResponse(
                canonical_symbol=instrument.canonical_symbol,
                asset_class=instrument.asset_class,
                currency=instrument.currency,
                source=self.provider_name,
                status=DataStatus.UNSUPPORTED,
                error_detail="Missing Yahoo symbol mapping",
            )

        if self._in_cooldown():
            return QuoteResponse(
                canonical_symbol=instrument.canonical_symbol,
                asset_class=instrument.asset_class,
                currency=instrument.currency,
                source=self.provider_name,
                status=DataStatus.RATE_LIMITED,
                error_detail="Yahoo Finance cooldown active after 429 rate limit",
            )

        # 1. Fast single-HTTP call (v8/finance/chart 1m) — zero crumb cookies needed
        try:
            url = f"{self._next_host()}/v8/finance/chart/{symbol}"
            resp = self._client.get(url, params={"range": "1d", "interval": "1m"})
            if resp.status_code == 429:
                self._trigger_cooldown(15.0)
                return QuoteResponse(
                    canonical_symbol=instrument.canonical_symbol,
                    asset_class=instrument.asset_class,
                    currency=instrument.currency,
                    source=self.provider_name,
                    status=DataStatus.RATE_LIMITED,
                    error_detail="Yahoo Finance rate limit (429); cooling down briefly",
                )
            if resp.status_code == 200:
                res_list = (resp.json().get("chart") or {}).get("result") or []
                if res_list:
                    entry = res_list[0]
                    q_obj = _quote_from_meta(entry.get("meta") or {}, entry.get("indicators"), instrument)
                    if q_obj is not None:
                        return q_obj
        except (httpx.TimeoutException, httpx.ConnectError) as exc:
            return QuoteResponse(
                canonical_symbol=instrument.canonical_symbol,
                asset_class=instrument.asset_class,
                currency=instrument.currency,
                source=self.provider_name,
                status=DataStatus.UNAVAILABLE,
                error_detail=f"Yahoo Finance network timeout: {exc}",
            )
        except Exception:
            pass

        # 2. Fallback to yfinance only if direct chart call didn't resolve cleanly
        try:
            ticker = yf.Ticker(symbol)
            hist = ticker.history(period="5d", interval="1d")
            if hist is not None and not hist.empty:
                hist = hist.dropna(subset=["Open", "High", "Low", "Close"])
            if hist is None or hist.empty:
                return QuoteResponse(
                    canonical_symbol=instrument.canonical_symbol,
                    asset_class=instrument.asset_class,
                    currency=instrument.currency,
                    source=self.provider_name,
                    status=DataStatus.UNAVAILABLE,
                    error_detail=f"No recent bars returned by Yahoo for {symbol}",
                )
            last_row = hist.iloc[-1]
            last_close = float(last_row["Close"])
            prev_close = float(hist.iloc[-2]["Close"]) if len(hist) >= 2 else last_close
            change_pct = ((last_close - prev_close) / prev_close * 100.0) if prev_close else 0.0
            vol = float(last_row["Volume"]) if "Volume" in last_row and last_row["Volume"] == last_row["Volume"] else 0.0
            last_ts = hist.index[-1]
            bar_dt = (
                last_ts.to_pydatetime().astimezone(timezone.utc)
                if hasattr(last_ts, "to_pydatetime")
                else datetime.now(timezone.utc)
            )
            return QuoteResponse(
                canonical_symbol=instrument.canonical_symbol,
                asset_class=instrument.asset_class,
                currency=instrument.currency,
                source=self.provider_name,
                status=DataStatus.DELAYED,
                is_delayed=True,
                price=round(last_close, 6),
                open_price=round(float(last_row["Open"]), 6),
                day_high=round(float(last_row["High"]), 6),
                day_low=round(float(last_row["Low"]), 6),
                prev_close=round(prev_close, 6),
                change_pct=round(change_pct, 4),
                volume=vol,
                as_of=bar_dt,
            )
        except Exception as exc:
            msg = str(exc)
            is_rl = "429" in msg or "Too Many Requests" in msg or "Rate limit" in msg
            if is_rl:
                self._trigger_cooldown(15.0)
            return QuoteResponse(
                canonical_symbol=instrument.canonical_symbol,
                asset_class=instrument.asset_class,
                currency=instrument.currency,
                source=self.provider_name,
                status=DataStatus.RATE_LIMITED if is_rl else DataStatus.UNAVAILABLE,
                error_detail=f"Yahoo quote error: {msg}",
            )

    def _fetch_batch_quotes_sync(self, instruments: list[Instrument]) -> dict[str, QuoteResponse]:
        """Fetch up to 20 Yahoo quotes per single v7/finance/spark HTTP request."""
        out: dict[str, QuoteResponse] = {}
        if not instruments or self._in_cooldown():
            return out

        sym_to_insts: dict[str, list[Instrument]] = {}
        for inst in instruments:
            y_sym = inst.provider_symbols.get("yahoo")
            if y_sym:
                sym_to_insts.setdefault(y_sym.upper(), []).append(inst)

        y_syms = list(sym_to_insts.keys())
        chunks = [y_syms[i : i + 20] for i in range(0, len(y_syms), 20)]

        def _fetch_chunk(chunk: list[str]) -> dict[str, QuoteResponse]:
            chunk_out: dict[str, QuoteResponse] = {}
            if self._in_cooldown():
                return chunk_out
            try:
                resp = self._client.get(
                    f"{self._next_host()}/v7/finance/spark",
                    params={"symbols": ",".join(chunk), "range": "1d", "interval": "5m"},
                )
                if resp.status_code == 429:
                    self._trigger_cooldown(15.0)
                    return chunk_out
                if resp.status_code != 200:
                    return chunk_out
                for item in (resp.json().get("spark") or {}).get("result") or []:
                    sym_key = str(item.get("symbol", "")).upper()
                    resp_arr = item.get("response") or []
                    if not sym_key or not resp_arr:
                        continue
                    r0 = resp_arr[0]
                    meta = r0.get("meta") or {}
                    ind = r0.get("indicators")
                    for inst in sym_to_insts.get(sym_key, []):
                        q_obj = _quote_from_meta(meta, ind, inst)
                        if q_obj is not None:
                            chunk_out[inst.canonical_symbol] = q_obj
            except Exception:
                pass
            return chunk_out

        if len(chunks) == 1:
            out.update(_fetch_chunk(chunks[0]))
        elif chunks:
            with ThreadPoolExecutor(max_workers=min(6, len(chunks))) as pool:
                for chunk_res in pool.map(_fetch_chunk, chunks):
                    out.update(chunk_res)
        return out

    async def fetch_batch_quotes(self, instruments: list[Instrument]) -> dict[str, QuoteResponse]:
        return await asyncio.to_thread(self._fetch_batch_quotes_sync, instruments)

    def _fetch_ohlcv_sync(
        self, instrument: Instrument, timeframe: str, limit: int, period_override: str | None = None
    ) -> MarketSeriesResponse:
        symbol = instrument.provider_symbols.get("yahoo")
        period = period_override or _PERIOD_BY_TIMEFRAME.get(timeframe)
        if not symbol or not period:
            return MarketSeriesResponse(
                canonical_symbol=instrument.canonical_symbol,
                timeframe=timeframe,
                source=self.provider_name,
                status=DataStatus.UNSUPPORTED,
                error_detail=f"Unsupported symbol or timeframe ({timeframe}) for Yahoo",
            )

        if self._in_cooldown():
            return MarketSeriesResponse(
                canonical_symbol=instrument.canonical_symbol,
                timeframe=timeframe,
                source=self.provider_name,
                status=DataStatus.RATE_LIMITED,
                error_detail="Yahoo Finance cooldown active after 429 rate limit",
            )

        yf_interval = "1h" if timeframe == "4h" else timeframe

        # 1. Fast single-HTTP v8/finance/chart query (avoids crumb overhead & reduces 429s)
        try:
            resp = self._client.get(
                f"{self._next_host()}/v8/finance/chart/{symbol}",
                params={"range": period, "interval": yf_interval},
            )
            if resp.status_code == 429:
                self._trigger_cooldown(15.0)
                return MarketSeriesResponse(
                    canonical_symbol=instrument.canonical_symbol,
                    timeframe=timeframe,
                    source=self.provider_name,
                    status=DataStatus.RATE_LIMITED,
                    error_detail="Yahoo Finance OHLCV rate limited (429)",
                )
            if resp.status_code == 200:
                res_list = (resp.json().get("chart") or {}).get("result") or []
                if res_list:
                    r0 = res_list[0]
                    timestamps = r0.get("timestamp") or []
                    q0 = ((r0.get("indicators") or {}).get("quote") or [{}])[0]
                    opens = q0.get("open") or []
                    highs = q0.get("high") or []
                    lows = q0.get("low") or []
                    closes = q0.get("close") or []
                    vols = q0.get("volume") or []

                    rows = []
                    for idx_i, ts in enumerate(timestamps):
                        if ts is None or idx_i >= len(closes):
                            continue
                        o = opens[idx_i] if idx_i < len(opens) else None
                        h = highs[idx_i] if idx_i < len(highs) else None
                        l = lows[idx_i] if idx_i < len(lows) else None
                        c = closes[idx_i]
                        if None in (o, h, l, c):
                            continue
                        o_f, h_f, l_f, c_f = float(o), float(h), float(l), float(c)
                        if not (math.isfinite(o_f) and math.isfinite(h_f) and math.isfinite(l_f) and math.isfinite(c_f)):
                            continue
                        v = vols[idx_i] if idx_i < len(vols) and vols[idx_i] is not None else 0.0
                        rows.append({"time": int(ts), "Open": o_f, "High": h_f, "Low": l_f, "Close": c_f, "Volume": float(v) if math.isfinite(float(v)) else 0.0})

                    if rows:
                        if timeframe == "4h":
                            df = pd.DataFrame(rows)
                            df["dt"] = pd.to_datetime(df["time"], unit="s", utc=True)
                            df = df.set_index("dt").resample("4h").agg({
                                "Open": "first",
                                "High": "max",
                                "Low": "min",
                                "Close": "last",
                                "Volume": "sum",
                            }).dropna()
                            bars = [
                                OHLCVBar(
                                    time=int(dt_idx.timestamp()),
                                    open=round(float(row["Open"]), 6),
                                    high=round(float(row["High"]), 6),
                                    low=round(float(row["Low"]), 6),
                                    close=round(float(row["Close"]), 6),
                                    volume=float(row["Volume"]),
                                )
                                for dt_idx, row in df.tail(max(1, min(limit, 3000))).iterrows()
                            ]
                        else:
                            seen_ts: set[int] = set()
                            bars = []
                            for r in rows[-max(1, min(limit, 3000)):]:
                                if r["time"] in seen_ts:
                                    continue
                                seen_ts.add(r["time"])
                                bars.append(
                                    OHLCVBar(
                                        time=r["time"],
                                        open=round(r["Open"], 6),
                                        high=round(r["High"], 6),
                                        low=round(r["Low"], 6),
                                        close=round(r["Close"], 6),
                                        volume=r["Volume"],
                                    )
                                )
                        if bars:
                            ohlcv_status, ohlcv_delayed, ohlcv_note = _assess_ohlcv_freshness(
                                bars, instrument, timeframe
                            )
                            return MarketSeriesResponse(
                                canonical_symbol=instrument.canonical_symbol,
                                timeframe=timeframe,
                                source=self.provider_name,
                                status=ohlcv_status,
                                is_delayed=ohlcv_delayed,
                                delay_note=ohlcv_note,
                                bars=bars,
                            )
        except (httpx.TimeoutException, httpx.ConnectError) as exc:
            return MarketSeriesResponse(
                canonical_symbol=instrument.canonical_symbol,
                timeframe=timeframe,
                source=self.provider_name,
                status=DataStatus.UNAVAILABLE,
                error_detail=f"Yahoo OHLCV network timeout: {exc}",
            )
        except Exception:
            pass

        # 2. Fallback to yfinance only if direct chart query returned empty
        try:
            ticker = yf.Ticker(symbol)
            hist = ticker.history(period=period, interval=yf_interval)
            if hist is None or hist.empty:
                return MarketSeriesResponse(
                    canonical_symbol=instrument.canonical_symbol,
                    timeframe=timeframe,
                    source=self.provider_name,
                    status=DataStatus.UNAVAILABLE,
                    error_detail=f"Empty OHLCV history from Yahoo for {symbol}",
                )
            if timeframe == "4h":
                hist = hist.resample("4h").agg({
                    "Open": "first",
                    "High": "max",
                    "Low": "min",
                    "Close": "last",
                    "Volume": "sum",
                })
            hist = hist.dropna(subset=["Open", "High", "Low", "Close"])
            if hist.empty:
                return MarketSeriesResponse(
                    canonical_symbol=instrument.canonical_symbol,
                    timeframe=timeframe,
                    source=self.provider_name,
                    status=DataStatus.UNAVAILABLE,
                    error_detail=f"No valid OHLCV bars returned by Yahoo for {symbol}",
                )
            tail = hist.tail(max(1, min(limit, 3000)))
            bars = []
            seen_ts = set()
            for idx, row in tail.iterrows():
                ts = int(idx.timestamp())
                if ts in seen_ts:
                    continue
                o, h, l, c = float(row["Open"]), float(row["High"]), float(row["Low"]), float(row["Close"])
                if not (math.isfinite(o) and math.isfinite(h) and math.isfinite(l) and math.isfinite(c)):
                    continue
                raw_vol = float(row["Volume"]) if "Volume" in row else 0.0
                vol = raw_vol if math.isfinite(raw_vol) else 0.0
                seen_ts.add(ts)
                bars.append(
                    OHLCVBar(
                        time=ts,
                        open=round(o, 6),
                        high=round(h, 6),
                        low=round(l, 6),
                        close=round(c, 6),
                        volume=vol,
                    )
                )
            ohlcv_status, ohlcv_delayed, ohlcv_note = _assess_ohlcv_freshness(
                bars, instrument, timeframe
            )
            return MarketSeriesResponse(
                canonical_symbol=instrument.canonical_symbol,
                timeframe=timeframe,
                source=self.provider_name,
                status=ohlcv_status,
                is_delayed=ohlcv_delayed,
                delay_note=ohlcv_note,
                bars=bars,
            )
        except Exception as exc:
            msg = str(exc)
            is_rl = "429" in msg or "Too Many Requests" in msg or "Rate limit" in msg
            if is_rl:
                self._trigger_cooldown(15.0)
            return MarketSeriesResponse(
                canonical_symbol=instrument.canonical_symbol,
                timeframe=timeframe,
                source=self.provider_name,
                status=DataStatus.RATE_LIMITED if is_rl else DataStatus.UNAVAILABLE,
                error_detail=f"Yahoo OHLCV error: {msg}",
            )

    def fetch_option_chain_sync(self, instrument: Instrument) -> dict[str, Any]:
        symbol = instrument.provider_symbols.get("yahoo_chain") or instrument.provider_symbols.get("yahoo")
        if not symbol:
            return {"status": DataStatus.UNSUPPORTED.value, "error_detail": "No option chain symbol mapping"}
        try:
            ticker = yf.Ticker(symbol)
            expirations = list(ticker.options or [])
            if not expirations:
                return {
                    "canonical_symbol": instrument.canonical_symbol,
                    "source": self.provider_name,
                    "status": DataStatus.UNAVAILABLE.value,
                    "expirations": [],
                }
            front_exp = expirations[0]
            chain = ticker.option_chain(front_exp)
            calls = chain.calls.head(10)[["contractSymbol", "strike", "lastPrice", "impliedVolatility"]].to_dict("records")
            puts = chain.puts.head(10)[["contractSymbol", "strike", "lastPrice", "impliedVolatility"]].to_dict("records")
            return {
                "canonical_symbol": instrument.canonical_symbol,
                "source": self.provider_name,
                "status": DataStatus.DELAYED.value,
                "is_delayed": True,
                "expirations": expirations[:8],
                "active_expiration": front_exp,
                "calls": calls,
                "puts": puts,
            }
        except Exception as exc:
            return {
                "canonical_symbol": instrument.canonical_symbol,
                "source": self.provider_name,
                "status": DataStatus.UNAVAILABLE.value,
                "error_detail": f"Option chain unavailable: {exc}",
            }

    async def fetch_quote(self, instrument: Instrument) -> QuoteResponse:
        return await asyncio.to_thread(self._fetch_quote_sync, instrument)

    async def fetch_ohlcv(
        self, instrument: Instrument, timeframe: str = "1d", limit: int = 180
    ) -> MarketSeriesResponse:
        return await asyncio.to_thread(self._fetch_ohlcv_sync, instrument, timeframe, limit)

    async def fetch_long_ohlcv(
        self, instrument: Instrument, period: str = "10y", limit: int = 2600
    ) -> MarketSeriesResponse:
        return await asyncio.to_thread(self._fetch_ohlcv_sync, instrument, "1d", limit, period)
