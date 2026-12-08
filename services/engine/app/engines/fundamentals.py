"""Fundamental & real market profile snapshot engine with screener + OHLCV fallback."""

import asyncio
from datetime import datetime, timezone
import math
import time

import httpx
import yfinance as yf

from app.adapters.market_data.finnhub_adapter import resolve_finnhub_symbol
from app.core.config import get_settings
from app.domain.catalog import get_cached_screener_stats
from app.domain.models import AssetClass, DataStatus, Instrument

_FUND_CACHE: dict[str, tuple[float, dict]] = {}
_FUND_TTL_SEC = 900.0


def _fetch_finnhub_metrics_sync(finnhub_sym: str, token: str) -> dict:
    """Fetch company profile2 + TTM financial metrics from Finnhub for US equities/ETFs."""
    out: dict = {}
    headers = {"X-Finnhub-Token": token}
    try:
        with httpx.Client(timeout=8.0) as client:
            prof_resp = client.get(
                "https://finnhub.io/api/v1/stock/profile2",
                params={"symbol": finnhub_sym},
                headers=headers,
            )
            if prof_resp.status_code == 200:
                prof = prof_resp.json() or {}
                if prof.get("finnhubIndustry"):
                    out["industry"] = prof["finnhubIndustry"]
                    out.setdefault("sector", prof["finnhubIndustry"])
                if prof.get("marketCapitalization"):
                    out["market_cap"] = float(prof["marketCapitalization"]) * 1_000_000.0

            met_resp = client.get(
                "https://finnhub.io/api/v1/stock/metric",
                params={"symbol": finnhub_sym, "metric": "all"},
                headers=headers,
            )
            if met_resp.status_code == 200:
                m = (met_resp.json() or {}).get("metric") or {}
                mapping = {
                    "pe_trailing": m.get("peTTM") or m.get("peBasicExclExtraTTM"),
                    "price_to_book": m.get("pbQuarterly") or m.get("pbAnnual"),
                    "eps_trailing": m.get("epsTTM") or m.get("epsBasicExclExtraItemsTTM"),
                    "beta": m.get("beta"),
                    "fifty_two_week_high": m.get("52WeekHigh"),
                    "fifty_two_week_low": m.get("52WeekLow"),
                    "current_ratio": m.get("currentRatioQuarterly"),
                    "debt_to_equity": m.get("totalDebt/totalEquityQuarterly"),
                }
                if m.get("dividendYieldIndicatedAnnual") is not None:
                    mapping["dividend_yield"] = float(m["dividendYieldIndicatedAnnual"]) / 100.0
                if m.get("netProfitMarginTTM") is not None:
                    mapping["profit_margins"] = float(m["netProfitMarginTTM"]) / 100.0
                if m.get("operatingMarginTTM") is not None:
                    mapping["operating_margins"] = float(m["operatingMarginTTM"]) / 100.0
                if m.get("roeTTM") is not None:
                    mapping["return_on_equity"] = float(m["roeTTM"]) / 100.0
                if m.get("10DayAverageTradingVolume"):
                    mapping["avg_volume_20d"] = int(float(m["10DayAverageTradingVolume"]) * 1_000_000.0)
                for k, v in mapping.items():
                    if v is not None:
                        out[k] = round(float(v), 4) if isinstance(v, float) else v
    except Exception:
        pass
    return out


def _fetch_fundamentals_sync(instrument: Instrument) -> dict:
    canon = instrument.canonical_symbol.upper()
    now = time.monotonic()
    cached = _FUND_CACHE.get(canon)
    if cached and (now - cached[0]) < _FUND_TTL_SEC:
        return cached[1]

    if instrument.asset_class not in (AssetClass.EQUITY, AssetClass.ETF):
        res = {
            "canonical_symbol": instrument.canonical_symbol,
            "asset_class": instrument.asset_class.value,
            "status": DataStatus.OK.value,
            "source": "canonical_metadata",
            "note": f"Traditional equity fundamentals not applicable to {instrument.asset_class.value}; showing instrument specifications.",
            "metrics": dict(instrument.metadata),
            "as_of": datetime.now(timezone.utc).isoformat(),
        }
        _FUND_CACHE[canon] = (now, res)
        return res

    yahoo_sym = instrument.provider_symbols.get("yahoo")
    if not yahoo_sym:
        return {
            "canonical_symbol": instrument.canonical_symbol,
            "status": DataStatus.UNSUPPORTED.value,
            "metrics": {},
            "error_detail": "No Yahoo symbol configured for fundamental lookup",
        }

    screener_hint = get_cached_screener_stats(canon) or {}
    metrics: dict = {k: v for k, v in screener_hint.items() if v is not None}
    if not metrics.get("sector") and instrument.metadata.get("sector"):
        metrics["sector"] = instrument.metadata.get("sector")

    source_used = "yahoo_finance"
    finnhub_token = get_settings().finnhub_api_key.strip()
    finnhub_sym = resolve_finnhub_symbol(instrument) if finnhub_token else None
    if finnhub_token and finnhub_sym:
        fh_metrics = _fetch_finnhub_metrics_sync(finnhub_sym, finnhub_token)
        if fh_metrics:
            metrics.update({k: v for k, v in fh_metrics.items() if v is not None})
            source_used = "finnhub"

    ticker = yf.Ticker(yahoo_sym)

    # Fast-info & full Yahoo info fallback when not already filled by Finnhub
    needs_yahoo_info = not (metrics.get("market_cap") and metrics.get("pe_trailing") and metrics.get("fifty_two_week_high"))
    if needs_yahoo_info:
        try:
            fi = getattr(ticker, "fast_info", None)
            if fi is not None:
                if not metrics.get("market_cap") and fi.get("marketCap"):
                    metrics["market_cap"] = float(fi["marketCap"])
                if not metrics.get("fifty_two_week_high") and fi.get("yearHigh"):
                    metrics["fifty_two_week_high"] = float(fi["yearHigh"])
                if not metrics.get("fifty_two_week_low") and fi.get("yearLow"):
                    metrics["fifty_two_week_low"] = float(fi["yearLow"])
                if fi.get("fiftyDayAverage"):
                    metrics["fifty_day_avg"] = round(float(fi["fiftyDayAverage"]), 2)
                if fi.get("twoHundredDayAverage"):
                    metrics["two_hundred_day_avg"] = round(float(fi["twoHundredDayAverage"]), 2)
        except Exception:
            pass

        try:
            info = ticker.info or {}
            if info:
                raw = {
                    "sector": info.get("sector") or metrics.get("sector"),
                    "industry": info.get("industry") or metrics.get("industry"),
                    "market_cap": info.get("marketCap") or metrics.get("market_cap"),
                    "pe_trailing": info.get("trailingPE") or metrics.get("pe_trailing"),
                    "pe_forward": info.get("forwardPE") or metrics.get("pe_forward"),
                    "price_to_book": info.get("priceToBook") or metrics.get("price_to_book"),
                    "eps_trailing": info.get("trailingEps") or metrics.get("eps_trailing"),
                    "dividend_yield": info.get("dividendYield") if info.get("dividendYield") is not None else metrics.get("dividend_yield"),
                    "beta": info.get("beta") or metrics.get("beta"),
                    "fifty_two_week_high": info.get("fiftyTwoWeekHigh") or metrics.get("fifty_two_week_high"),
                    "fifty_two_week_low": info.get("fiftyTwoWeekLow") or metrics.get("fifty_two_week_low"),
                    "profit_margins": info.get("profitMargins") or metrics.get("profit_margins"),
                    "operating_margins": info.get("operatingMargins") or metrics.get("operating_margins"),
                    "return_on_equity": info.get("returnOnEquity") or metrics.get("return_on_equity"),
                    "revenue_growth": info.get("revenueGrowth"),
                    "debt_to_equity": info.get("debtToEquity") or metrics.get("debt_to_equity"),
                    "current_ratio": info.get("currentRatio") or metrics.get("current_ratio"),
                    "target_mean_price": info.get("targetMeanPrice"),
                    "recommendation_key": info.get("recommendationKey"),
                }
                for k, v in raw.items():
                    if v is not None:
                        metrics[k] = v
                if source_used == "finnhub":
                    source_used = "finnhub+yahoo"
        except Exception:
            pass

    # Real 1Y OHLCV stats guarantee (52W High/Low, 20D Avg Vol, Annualized Volatility %) even when .info throttles
    if not metrics.get("fifty_two_week_high") or not metrics.get("fifty_two_week_low") or not metrics.get("volatility_30d_pct"):
        try:
            hist = ticker.history(period="1y", interval="1d")
            if hist is not None and not hist.empty:
                metrics.setdefault("fifty_two_week_high", round(float(hist["High"].max()), 2))
                metrics.setdefault("fifty_two_week_low", round(float(hist["Low"].min()), 2))
                if "Volume" in hist.columns and len(hist) >= 5:
                    metrics.setdefault("avg_volume_20d", int(float(hist["Volume"].tail(20).mean())))
                rets = hist["Close"].pct_change().dropna().tail(30)
                if len(rets) >= 5:
                    vol_ann = float(rets.std(ddof=0) * math.sqrt(252.0) * 100.0)
                    metrics.setdefault("volatility_30d_pct", round(vol_ann, 2))
        except Exception:
            pass

    if not metrics:
        return {
            "canonical_symbol": instrument.canonical_symbol,
            "status": DataStatus.UNAVAILABLE.value,
            "source": "yahoo_finance",
            "metrics": {},
            "error_detail": "No real market stats available for this symbol yet",
        }

    res = {
        "canonical_symbol": instrument.canonical_symbol,
        "asset_class": instrument.asset_class.value,
        "status": DataStatus.OK.value if source_used.startswith("finnhub") else DataStatus.DELAYED.value,
        "source": source_used,
        "metrics": metrics,
        "as_of": datetime.now(timezone.utc).isoformat(),
    }
    _FUND_CACHE[canon] = (now, res)
    return res


async def get_fundamentals(instrument: Instrument) -> dict:
    return await asyncio.to_thread(_fetch_fundamentals_sync, instrument)
