"""Real-time Multi-Currency Registry & Live FX Exchange Rate Engine (Zero-Fabrication)."""

from __future__ import annotations

import asyncio
from datetime import datetime, timezone
import time

import httpx
import yfinance as yf

CURRENCY_INFO: dict[str, dict] = {
    "INR": {"symbol": "₹", "name": "Indian Rupee", "decimals": 2},
    "USD": {"symbol": "$", "name": "US Dollar", "decimals": 2},
    "USDT": {"symbol": "₮", "name": "Tether USD", "decimals": 2},
    "EUR": {"symbol": "€", "name": "Euro", "decimals": 2},
    "GBP": {"symbol": "£", "name": "British Pound", "decimals": 2},
    "GBX": {"symbol": "p", "name": "British Pence (0.01 GBP)", "decimals": 2},
    "JPY": {"symbol": "¥", "name": "Japanese Yen", "decimals": 0},
    "KRW": {"symbol": "₩", "name": "South Korean Won", "decimals": 0},
    "HKD": {"symbol": "HK$", "name": "Hong Kong Dollar", "decimals": 2},
    "CAD": {"symbol": "C$", "name": "Canadian Dollar", "decimals": 2},
    "AUD": {"symbol": "A$", "name": "Australian Dollar", "decimals": 2},
    "SGD": {"symbol": "S$", "name": "Singapore Dollar", "decimals": 2},
    "CHF": {"symbol": "CHF ", "name": "Swiss Franc", "decimals": 2},
    "CNY": {"symbol": "¥", "name": "Chinese Yuan", "decimals": 2},
    "AED": {"symbol": "AED ", "name": "UAE Dirham", "decimals": 2},
}

_YAHOO_USD_PAIRS: dict[str, tuple[str, bool]] = {
    "INR": ("USDINR=X", False),
    "EUR": ("EURUSD=X", True),  # inverted: EURUSD = USD per 1 EUR -> 1/rate = EUR per 1 USD
    "GBP": ("GBPUSD=X", True),
    "JPY": ("USDJPY=X", False),
    "CAD": ("USDCAD=X", False),
    "HKD": ("USDHKD=X", False),
    "AUD": ("AUDUSD=X", True),
    "SGD": ("USDSGD=X", False),
    "KRW": ("USDKRW=X", False),
    "CHF": ("USDCHF=X", False),
    "CNY": ("USDCNY=X", False),
    "AED": ("USDAED=X", False),
}

_FX_CACHE: dict[str, object] = {"expires": 0.0, "snapshot": None}
_FX_TTL_SEC = 300.0


def get_currency_meta(code: str | None) -> dict:
    c = (code or "USD").strip().upper()
    info = CURRENCY_INFO.get(c, {"symbol": f"{c} ", "name": c, "decimals": 2})
    return {"code": c, **info}


def _fetch_yahoo_pair_sync(ticker: str, invert: bool) -> float | None:
    try:
        resp = httpx.get(
            f"https://query1.finance.yahoo.com/v8/finance/chart/{ticker}",
            params={"range": "1d", "interval": "5m"},
            headers={"User-Agent": "Mozilla/5.0 (Windows NT 10.0; Win64; x64)"},
            timeout=4.0,
        )
        if resp.status_code == 200:
            res_list = (resp.json().get("chart") or {}).get("result") or []
            if res_list:
                px = (res_list[0].get("meta") or {}).get("regularMarketPrice")
                if px and float(px) > 0:
                    val = float(px)
                    return round((1.0 / val) if invert else val, 6)
    except Exception:
        pass
    return None


async def get_live_fx_rates(force_refresh: bool = False) -> dict:
    """Fetch real live exchange rates per 1 USD from Frankfurter ECB + Yahoo fallback."""
    now = time.monotonic()
    cached = _FX_CACHE.get("snapshot")
    if not force_refresh and cached is not None and now < float(_FX_CACHE.get("expires", 0.0)):
        return cached  # type: ignore[return-value]

    rates: dict[str, float] = {"USD": 1.0, "USDT": 1.0}
    sources_used: list[str] = []

    # 1. Official ECB Reference Rates via Frankfurter
    try:
        symbols = "INR,EUR,GBP,JPY,CAD,HKD,AUD,SGD,KRW,CHF,CNY"
        async with httpx.AsyncClient(timeout=6.0) as client:
            resp = await client.get(
                "https://api.frankfurter.dev/v1/latest",
                params={"base": "USD", "symbols": symbols},
            )
            resp.raise_for_status()
            data = resp.json()
            for k, v in (data.get("rates") or {}).items():
                if v and float(v) > 0:
                    rates[str(k).upper()] = round(float(v), 6)
            if len(rates) > 2:
                sources_used.append("frankfurter_ecb")
    except Exception:
        pass

    # 2. Fill any missing currencies (like AED or if Frankfurter failed) via Yahoo FX pairs
    missing = [c for c in _YAHOO_USD_PAIRS if c not in rates]
    if missing:
        vals = await asyncio.gather(
            *(
                asyncio.to_thread(
                    _fetch_yahoo_pair_sync, _YAHOO_USD_PAIRS[c][0], _YAHOO_USD_PAIRS[c][1]
                )
                for c in missing
            ),
            return_exceptions=True,
        )
        yahoo_added = False
        for code, val in zip(missing, vals):
            if isinstance(val, (int, float)) and val > 0:
                rates[code] = round(float(val), 6)
                yahoo_added = True
        if yahoo_added:
            sources_used.append("yahoo_fx")

    if "GBP" in rates:
        rates["GBX"] = round(rates["GBP"] * 100.0, 6)

    available = len(rates) > 2 and ("INR" in rates or len(sources_used) > 0)
    snapshot = {
        "available": available,
        "base": "USD",
        "source": "+".join(sources_used) if sources_used else "unavailable",
        "as_of": datetime.now(timezone.utc).isoformat(),
        "rates_per_usd": rates if available else {},
        "inr_per_usd": rates.get("INR") if available else None,
        "currencies": {code: get_currency_meta(code) for code in CURRENCY_INFO},
    }
    if available:
        _FX_CACHE["snapshot"] = snapshot
        _FX_CACHE["expires"] = now + _FX_TTL_SEC
    return snapshot


def get_exchange_rate(
    from_currency: str, to_currency: str, fx_snapshot: dict | None
) -> float | None:
    """Compute cross FX rate: 1 unit of from_currency = ? units of to_currency."""
    f_code = (from_currency or "").strip().upper()
    t_code = (to_currency or "").strip().upper()
    if not f_code or not t_code:
        return None
    if f_code == t_code:
        return 1.0
    if {f_code, t_code} == {"USD", "USDT"}:
        return 1.0
    if f_code == "GBX" and t_code == "GBP":
        return 0.01
    if f_code == "GBP" and t_code == "GBX":
        return 100.0

    if not fx_snapshot or not fx_snapshot.get("available"):
        return None
    rates = fx_snapshot.get("rates_per_usd") or {}
    r_from = rates.get(f_code)
    r_to = rates.get(t_code)
    if not r_from or not r_to or r_from <= 0 or r_to <= 0:
        return None
    return round(float(r_to) / float(r_from), 6)


def convert_currency(
    amount: float | None,
    from_currency: str,
    to_currency: str,
    fx_snapshot: dict | None,
) -> float | None:
    if amount is None:
        return None
    rate = get_exchange_rate(from_currency, to_currency, fx_snapshot)
    if rate is None:
        return None
    return round(float(amount) * rate, 2)


def build_currency_context(
    instrument_currency: str,
    account_currency: str,
    fx_snapshot: dict | None,
) -> dict:
    """Build structured multi-currency & live exchange rate context for AI & UI."""
    inst_meta = get_currency_meta(instrument_currency)
    acct_meta = get_currency_meta(account_currency)
    inst_c = inst_meta["code"]
    acct_c = acct_meta["code"]

    rate_inst_to_acct = get_exchange_rate(inst_c, acct_c, fx_snapshot)
    rate_acct_to_inst = get_exchange_rate(acct_c, inst_c, fx_snapshot)
    rate_inst_to_usd = get_exchange_rate(inst_c, "USD", fx_snapshot)
    rate_inst_to_inr = get_exchange_rate(inst_c, "INR", fx_snapshot)

    pair_label = (
        f"1 {inst_c} = {rate_inst_to_acct:,.4f} {acct_c}"
        if (rate_inst_to_acct is not None and inst_c != acct_c)
        else f"Native {inst_c} (Same as Account {acct_c})"
        if inst_c == acct_c
        else f"{inst_c}/{acct_c} live FX unavailable"
    )

    return {
        "instrument_currency": inst_c,
        "instrument_symbol": inst_meta["symbol"],
        "instrument_currency_name": inst_meta["name"],
        "account_currency": acct_c,
        "account_symbol": acct_meta["symbol"],
        "fx_available": bool(fx_snapshot and fx_snapshot.get("available")),
        "fx_source": (fx_snapshot or {}).get("source", "unavailable"),
        "fx_as_of": (fx_snapshot or {}).get("as_of"),
        "rate_inst_to_account": rate_inst_to_acct,
        "rate_account_to_inst": rate_acct_to_inst,
        "rate_inst_to_usd": rate_inst_to_usd,
        "rate_inst_to_inr": rate_inst_to_inr,
        "pair_label": pair_label,
    }
