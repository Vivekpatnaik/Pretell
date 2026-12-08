"""News & event sentiment analyzer (Finnhub Company News for US equities + Google News RSS fallback)."""

from datetime import datetime, timedelta, timezone
from urllib.parse import quote_plus

import feedparser
import httpx

from app.adapters.market_data.finnhub_adapter import resolve_finnhub_symbol
from app.core.config import get_settings
from app.domain.models import AssetClass, DataStatus, Instrument

_POSITIVE_TERMS = {
    "beat", "beats", "surge", "surges", "rally", "rallies", "upgrade", "growth",
    "profit", "record", "bullish", "approval", "partnership", "expansion", "strong",
}
_NEGATIVE_TERMS = {
    "miss", "misses", "drop", "drops", "plunge", "downgrade", "loss", "lawsuit",
    "probe", "investigation", "bearish", "default", "cut", "cuts", "warning", "weak",
}


def score_headline_sentiment(title: str) -> tuple[str, float]:
    words = {w.strip(".,!?:;\"'()[]").lower() for w in title.split()}
    pos = len(words & _POSITIVE_TERMS)
    neg = len(words & _NEGATIVE_TERMS)
    if pos > neg:
        return "positive", round(min(1.0, 0.25 * (pos - neg)), 2)
    if neg > pos:
        return "negative", round(-min(1.0, 0.25 * (neg - pos)), 2)
    return "neutral", 0.0


async def _fetch_finnhub_news(instrument: Instrument, limit: int) -> dict | None:
    token = get_settings().finnhub_api_key.strip()
    if not token or instrument.asset_class not in (AssetClass.EQUITY, AssetClass.ETF):
        return None
    sym = resolve_finnhub_symbol(instrument)
    if not sym:
        return None

    now_utc = datetime.now(timezone.utc)
    from_date = (now_utc - timedelta(days=7)).strftime("%Y-%m-%d")
    to_date = now_utc.strftime("%Y-%m-%d")
    try:
        async with httpx.AsyncClient(timeout=8.0) as client:
            resp = await client.get(
                "https://finnhub.io/api/v1/company-news",
                params={"symbol": sym, "from": from_date, "to": to_date},
                headers={"X-Finnhub-Token": token},
            )
            if resp.status_code != 200:
                return None
            raw_items = resp.json()
        if not isinstance(raw_items, list) or not raw_items:
            return None

        items = []
        scores = []
        for entry in raw_items[:limit]:
            title = str(entry.get("headline", "")).strip()
            if not title:
                continue
            label, score = score_headline_sentiment(title)
            scores.append(score)
            dt = entry.get("datetime")
            published = (
                datetime.fromtimestamp(int(dt), tz=timezone.utc).isoformat()
                if dt and int(dt) > 0
                else ""
            )
            items.append(
                {
                    "title": title,
                    "link": str(entry.get("url", "")),
                    "published": published,
                    "sentiment": label,
                    "score": score,
                }
            )
        if not items:
            return None
        avg_score = round(sum(scores) / len(scores), 3) if scores else 0.0
        overall = "positive" if avg_score > 0.1 else "negative" if avg_score < -0.1 else "neutral"
        return {
            "canonical_symbol": instrument.canonical_symbol,
            "status": DataStatus.OK.value,
            "source": "finnhub_news",
            "overall_sentiment": overall,
            "sentiment_score": avg_score,
            "articles": items,
            "as_of": now_utc.isoformat(),
        }
    except Exception:
        return None


async def fetch_instrument_news(instrument: Instrument, limit: int = 8) -> dict:
    """Fetch Finnhub company news when available for US tickers, else public Google News RSS."""
    fh_res = await _fetch_finnhub_news(instrument, limit=limit)
    if fh_res is not None:
        return fh_res

    query = quote_plus(f"{instrument.name} OR {instrument.canonical_symbol.split(':')[-1]}")
    rss_url = f"https://news.google.com/rss/search?q={query}&hl=en-US&gl=US&ceid=US:en"

    try:
        async with httpx.AsyncClient(timeout=8.0, follow_redirects=True) as client:
            resp = await client.get(rss_url)
            resp.raise_for_status()
            parsed = feedparser.parse(resp.text)

        items = []
        scores = []
        for entry in (parsed.entries or [])[:limit]:
            title = str(entry.get("title", "")).strip()
            if not title:
                continue
            label, score = score_headline_sentiment(title)
            scores.append(score)
            items.append(
                {
                    "title": title,
                    "link": entry.get("link", ""),
                    "published": entry.get("published", ""),
                    "sentiment": label,
                    "score": score,
                }
            )

        avg_score = round(sum(scores) / len(scores), 3) if scores else 0.0
        overall = "positive" if avg_score > 0.1 else "negative" if avg_score < -0.1 else "neutral"
        return {
            "canonical_symbol": instrument.canonical_symbol,
            "status": DataStatus.OK.value if items else DataStatus.UNAVAILABLE.value,
            "source": "google_news_rss",
            "overall_sentiment": overall,
            "sentiment_score": avg_score,
            "articles": items,
            "as_of": datetime.now(timezone.utc).isoformat(),
        }
    except Exception as exc:
        return {
            "canonical_symbol": instrument.canonical_symbol,
            "status": DataStatus.UNAVAILABLE.value,
            "source": "google_news_rss",
            "overall_sentiment": "neutral",
            "sentiment_score": 0.0,
            "articles": [],
            "error_detail": f"News feed unavailable: {exc}",
        }
