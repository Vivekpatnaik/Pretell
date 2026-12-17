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
_YAHOO_INFO_COOLDOWN_UNTIL: float = 0.0
_CHART_HEADERS = {
    "User-Agent": "Mozilla/5.0 (Windows NT 10.0; Win64; x64) AppleWebKit/537.36 (KHTML, like Gecko) Chrome/131.0.0.0 Safari/537.36"
}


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

    global _YAHOO_INFO_COOLDOWN_UNTIL

    # Fast crumb-free Yahoo v8/chart 1Y stats (52W High/Low, Avg Vol, 30D Volatility) — ~150ms, never hits 401 Invalid Crumb
    if not metrics.get("fifty_two_week_high") or not metrics.get("fifty_two_week_low") or not metrics.get("volatility_30d_pct"):
        try:
            chart_resp = httpx.get(
                f"https://query1.finance.yahoo.com/v8/finance/chart/{yahoo_sym}",
                params={"range": "1y", "interval": "1d"},
                headers=_CHART_HEADERS,
                timeout=4.0,
            )
            if chart_resp.status_code == 200:
                res_list = (chart_resp.json().get("chart") or {}).get("result") or []
                if res_list:
                    r0 = res_list[0]
                    meta = r0.get("meta") or {}
                    if meta.get("fiftyTwoWeekHigh"):
                        metrics.setdefault("fifty_two_week_high", round(float(meta["fiftyTwoWeekHigh"]), 2))
                    if meta.get("fiftyTwoWeekLow"):
                        metrics.setdefault("fifty_two_week_low", round(float(meta["fiftyTwoWeekLow"]), 2))
                    q_ind = ((r0.get("indicators") or {}).get("quote") or [{}])[0]
                    highs = [float(x) for x in (q_ind.get("high") or []) if x is not None]
                    lows = [float(x) for x in (q_ind.get("low") or []) if x is not None]
                    closes = [float(x) for x in (q_ind.get("close") or []) if x is not None]
                    vols = [float(x) for x in (q_ind.get("volume") or []) if x is not None]
                    if highs:
                        metrics.setdefault("fifty_two_week_high", round(max(highs), 2))
                    if lows:
                        metrics.setdefault("fifty_two_week_low", round(min(lows), 2))
                    if len(vols) >= 5:
                        metrics.setdefault("avg_volume_20d", int(sum(vols[-20:]) / min(20, len(vols))))
                    if len(closes) >= 35:
                        metrics.setdefault("fifty_day_avg", round(sum(closes[-50:]) / min(50, len(closes)), 2))
                    if len(closes) >= 200:
                        metrics.setdefault("two_hundred_day_avg", round(sum(closes[-200:]) / 200.0, 2))
                    if len(closes) >= 6:
                        rets = [
                            (closes[i] - closes[i - 1]) / closes[i - 1]
                            for i in range(max(1, len(closes) - 30), len(closes))
                            if closes[i - 1] > 0
                        ]
                        if len(rets) >= 5:
                            mean_r = sum(rets) / len(rets)
                            var_r = sum((r - mean_r) ** 2 for r in rets) / len(rets)
                            metrics.setdefault("volatility_30d_pct", round(math.sqrt(var_r) * math.sqrt(252.0) * 100.0, 2))
        except Exception:
            pass

    # Only attempt Yahoo .info locally (cloud datacenter IPs always get 401 Unauthorized) and when not in cooldown
    is_prod = get_settings().engine_env.lower() == "production"
    needs_yahoo_info = (
        not is_prod
        and time.monotonic() >= _YAHOO_INFO_COOLDOWN_UNTIL
        and not (metrics.get("market_cap") and metrics.get("pe_trailing") and metrics.get("fifty_two_week_high"))
    )
    if needs_yahoo_info:
        ticker = yf.Ticker(yahoo_sym)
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
            else:
                _YAHOO_INFO_COOLDOWN_UNTIL = time.monotonic() + 300.0
        except Exception as exc:
            msg = str(exc)
            if "401" in msg or "Crumb" in msg or "Unauthorized" in msg or "429" in msg:
                _YAHOO_INFO_COOLDOWN_UNTIL = time.monotonic() + 300.0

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
