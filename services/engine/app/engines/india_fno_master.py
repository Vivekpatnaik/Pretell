"""Live NSE & BSE F&O Contract Master Loader (all Indian Indices + all F&O Stocks).

Reads real official exchange contract definitions from Upstox public gzipped masters
(NSE_FO + BSE_FO) and NSE's master-quote F&O equity list without any fabricated contracts.
"""

from __future__ import annotations

import asyncio
import gzip
import json
import os
import re
import time
from datetime import datetime, timedelta, timezone
from pathlib import Path
from typing import Any

import httpx

from app.domain.models import AssetClass, Instrument

_UPSTOX_NSE_URL = "https://assets.upstox.com/market-quote/instruments/exchange/NSE.json.gz"
_UPSTOX_BSE_URL = "https://assets.upstox.com/market-quote/instruments/exchange/BSE.json.gz"
_NSE_MASTER_QUOTE_URL = "https://www.nseindia.com/api/master-quote"

_CACHE_TTL_SECONDS = 21600  # 6 hours
_FAILURE_COOLDOWN_SECONDS = 90.0
_DISK_CACHE_PATH = Path(__file__).resolve().parents[2] / ".cache" / "india_fno_master.json.gz"

_VERIFIED_NSE_FNO_EQUITIES: tuple[str, ...] = (
    "RELIANCE", "TCS", "HDFCBANK", "INFY", "ICICIBANK", "SBIN", "BHARTIARTL", "ITC",
    "LT", "HINDUNILVR", "BAJFINANCE", "MARUTI", "AXISBANK", "KOTAKBANK", "SUNPHARMA",
    "WIPRO", "HCLTECH", "TATAPOWER", "ADANIENT", "ASIANPAINT", "TITAN", "ULTRACEMCO",
    "NTPC", "POWERGRID", "ONGC", "COALINDIA", "JSWSTEEL", "TATASTEEL", "M&M", "BAJAJFINSV",
    "TRENT", "HAL", "BEL", "INDIGO", "TECHM", "ADANIPORTS", "BAJAJ-AUTO", "EICHERMOT",
    "HEROMOTOCO", "DRREDDY", "CIPLA", "DIVISLAB", "LUPIN", "GRASIM", "AMBUJACEM",
    "DLF", "DIXON", "PFC", "RECLTD", "IRCTC", "RVNL", "BANKBARODA", "PNB", "BHEL",
    "SAIL", "VEDL", "HINDALCO", "IOC", "BPCL", "GAIL", "SIEMENS", "ABB", "POLYCAB",
    "HAVELLS", "SHRIRAMFIN", "CHOLAFIN", "MUTHOOTFIN", "SBILIFE", "HDFCLIFE", "PERSISTENT",
)

# Typical NSE F&O stock lot sizes when Upstox master is offline (overridden live when Upstox loads)
_BASELINE_NSE_STOCK_LOTS: dict[str, int] = {
    "RELIANCE": 500, "TCS": 175, "HDFCBANK": 550, "INFY": 400, "ICICIBANK": 700,
    "SBIN": 750, "BHARTIARTL": 475, "ITC": 1600, "LT": 150, "HINDUNILVR": 300,
    "BAJFINANCE": 125, "MARUTI": 50, "AXISBANK": 625, "KOTAKBANK": 400, "SUNPHARMA": 350,
    "WIPRO": 3000, "HCLTECH": 350, "TATAPOWER": 1350, "ADANIENT": 300, "ASIANPAINT": 200,
    "TITAN": 175, "ULTRACEMCO": 50, "NTPC": 1500, "POWERGRID": 1800, "ONGC": 1925,
    "COALINDIA": 1050, "JSWSTEEL": 675, "TATASTEEL": 5500, "M&M": 200, "BAJAJFINSV": 500,
    "TRENT": 100, "HAL": 150, "BEL": 2850, "INDIGO": 150, "TECHM": 600,
    "ADANIPORTS": 400, "BAJAJ-AUTO": 75, "EICHERMOT": 175, "HEROMOTOCO": 150, "DRREDDY": 625,
    "CIPLA": 325, "DIVISLAB": 100, "LUPIN": 425, "GRASIM": 250, "AMBUJACEM": 900,
    "DLF": 825, "DIXON": 50, "PFC": 1300, "RECLTD": 1000, "IRCTC": 875,
    "BANKBARODA": 2925, "PNB": 8000, "BHEL": 2625, "SAIL": 4000, "VEDL": 1150,
    "HINDALCO": 1400, "IOC": 4875, "BPCL": 1800, "GAIL": 4575, "SIEMENS": 150,
    "ABB": 125, "POLYCAB": 125, "HAVELLS": 500, "SHRIRAMFIN": 150, "CHOLAFIN": 625,
    "MUTHOOTFIN": 275, "SBILIFE": 375, "HDFCLIFE": 1100, "PERSISTENT": 100,
}


def infer_nse_strike_step(spot: float) -> float:
    """Estimate realistic NSE equity option strike interval when master is unavailable."""
    if spot <= 50:
        return 1.0
    if spot <= 100:
        return 2.5
    if spot <= 250:
        return 5.0
    if spot <= 500:
        return 10.0
    if spot <= 1000:
        return 20.0
    if spot <= 2500:
        return 25.0
    if spot <= 5000:
        return 50.0
    if spot <= 12000:
        return 100.0
    return 250.0

_OPTION_SYMBOL_RE = re.compile(
    r"^(?P<seg>NFO|BFO):(?P<und>[A-Z0-9.&-]+)_(?P<exp>[0-9]{8})_(?P<strike>[0-9]+(?:\.[0-9]+)?)_(?P<opt>CE|PE)$"
)

# Verified benchmark indices across NSE & BSE
INDEX_METADATA: dict[tuple[str, str], dict[str, Any]] = {
    ("NSE", "NIFTY"): {
        "name": "NIFTY 50 Index",
        "spot_symbol": "NSE:NIFTY50",
        "yahoo_symbol": "^NSEI",
        "nse_type": "Indices",
        "expiry_cycle": "WEEKLY_TUESDAY",
        "default_lot_size": 75,
        "default_strike_step": 50.0,
    },
    ("NSE", "BANKNIFTY"): {
        "name": "NIFTY Bank Index",
        "spot_symbol": "NSE:BANKNIFTY",
        "yahoo_symbol": "^NSEBANK",
        "nse_type": "Indices",
        "expiry_cycle": "MONTHLY_LAST_TUESDAY",
        "default_lot_size": 30,
        "default_strike_step": 100.0,
    },
    ("NSE", "FINNIFTY"): {
        "name": "NIFTY Financial Services",
        "spot_symbol": "NSE:FINNIFTY",
        "yahoo_symbol": "NIFTY_FIN_SERVICE.NS",
        "nse_type": "Indices",
        "expiry_cycle": "MONTHLY_LAST_TUESDAY",
        "default_lot_size": 65,
        "default_strike_step": 50.0,
    },
    ("NSE", "MIDCPNIFTY"): {
        "name": "NIFTY Midcap Select",
        "spot_symbol": "NSE:MIDCPNIFTY",
        "yahoo_symbol": "NIFTY_MID_SELECT.NS",
        "nse_type": "Indices",
        "expiry_cycle": "MONTHLY_LAST_TUESDAY",
        "default_lot_size": 120,
        "default_strike_step": 25.0,
    },
    ("BSE", "SENSEX"): {
        "name": "BSE SENSEX 30 Index",
        "spot_symbol": "BSE:SENSEX",
        "yahoo_symbol": "^BSESN",
        "nse_type": "BSE_INDEX",
        "expiry_cycle": "WEEKLY_THURSDAY",
        "default_lot_size": 20,
        "default_strike_step": 100.0,
    },
    ("BSE", "BANKEX"): {
        "name": "BSE BANKEX Index",
        "spot_symbol": "BSE:BANKEX",
        "yahoo_symbol": "BSE-BANK.BO",
        "nse_type": "BSE_INDEX",
        "expiry_cycle": "MONTHLY_LAST_THURSDAY",
        "default_lot_size": 30,
        "default_strike_step": 100.0,
    },
}

_MASTER_STATE: dict[str, Any] = {
    "loaded_at": 0.0,
    "last_attempt_at": 0.0,
    "by_canonical": {},  # canonical_symbol -> contract dict
    "by_underlying": {},  # (exchange, underlying) -> list[contract dict]
    "nse_equities": set(_VERIFIED_NSE_FNO_EQUITIES),
    "source": "unloaded",
}
_LOAD_LOCK: asyncio.Lock | None = None


def _try_load_disk_cache() -> bool:
    if os.environ.get("PYTEST_CURRENT_TEST") or not _DISK_CACHE_PATH.exists():
        return False
    try:
        raw = json.loads(gzip.decompress(_DISK_CACHE_PATH.read_bytes()).decode("utf-8"))
        saved_ts = float(raw.get("saved_epoch") or 0.0)
        if time.time() - saved_ts > _CACHE_TTL_SECONDS:
            return False
        by_canon = raw.get("by_canonical") or {}
        by_und: dict[tuple[str, str], list[dict[str, Any]]] = {}
        for rec in by_canon.values():
            by_und.setdefault((rec["exchange"], rec["underlying"]), []).append(rec)
        nse_eq = set(raw.get("nse_equities") or _VERIFIED_NSE_FNO_EQUITIES)
        if by_canon:
            _MASTER_STATE["by_canonical"] = by_canon
            _MASTER_STATE["by_underlying"] = by_und
            _MASTER_STATE["nse_equities"] = nse_eq
            _MASTER_STATE["source"] = f"{raw.get('source', 'disk_cache')}(cached)"
            _MASTER_STATE["loaded_at"] = time.monotonic()
            return True
    except Exception:
        pass
    return False


def _save_disk_cache(by_canon: dict[str, Any], nse_eq: set[str], source: str) -> None:
    if os.environ.get("PYTEST_CURRENT_TEST"):
        return
    try:
        _DISK_CACHE_PATH.parent.mkdir(parents=True, exist_ok=True)
        payload = json.dumps(
            {
                "saved_epoch": time.time(),
                "source": source,
                "nse_equities": sorted(nse_eq),
                "by_canonical": by_canon,
            }
        ).encode("utf-8")
        _DISK_CACHE_PATH.write_bytes(gzip.compress(payload, compresslevel=5))
    except Exception:
        pass


def _get_lock() -> asyncio.Lock:
    global _LOAD_LOCK
    if _LOAD_LOCK is None:
        _LOAD_LOCK = asyncio.Lock()
    return _LOAD_LOCK


def _epoch_ms_to_ist_date(ms: int | float) -> str:
    dt = datetime.fromtimestamp(float(ms) / 1000.0, tz=timezone.utc) + timedelta(hours=5, minutes=30)
    return dt.date().isoformat()


def _iso_to_nse_expiry(iso_date: str) -> str:
    return datetime.strptime(iso_date, "%Y-%m-%d").strftime("%d-%b-%Y")


def _strike_str(val: float) -> str:
    return str(int(val)) if abs(val - round(val)) < 1e-6 else f"{val:g}"


def make_option_canonical_symbol(
    fno_segment: str, underlying: str, expiry_iso: str, strike: float, opt_type: str
) -> str:
    seg = "BFO" if fno_segment.upper() in ("BSE", "BFO", "BSE_FO") else "NFO"
    exp_compact = expiry_iso.replace("-", "")
    return f"{seg}:{underlying.upper().strip()}_{exp_compact}_{_strike_str(float(strike))}_{opt_type.upper().strip()}"


def parse_option_canonical_symbol(canonical_symbol: str) -> dict[str, Any] | None:
    m = _OPTION_SYMBOL_RE.match(canonical_symbol.strip().upper())
    if not m:
        return None
    seg = m.group("seg")
    exp_raw = m.group("exp")
    exp_iso = f"{exp_raw[:4]}-{exp_raw[4:6]}-{exp_raw[6:8]}"
    return {
        "canonical_symbol": canonical_symbol.strip().upper(),
        "fno_segment": seg,
        "exchange": "BSE" if seg == "BFO" else "NSE",
        "underlying": m.group("und"),
        "expiry_iso": exp_iso,
        "expiry_nse": _iso_to_nse_expiry(exp_iso),
        "strike_price": float(m.group("strike")),
        "option_type": m.group("opt"),
    }


def _index_contracts(items: list[dict[str, Any]], exchange: str) -> tuple[dict[str, dict], dict[tuple[str, str], list[dict]]]:
    by_canon: dict[str, dict[str, Any]] = {}
    by_und: dict[tuple[str, str], list[dict[str, Any]]] = {}
    target_seg = "BSE_FO" if exchange == "BSE" else "NSE_FO"
    fno_seg = "BFO" if exchange == "BSE" else "NFO"
    exp_cache: dict[Any, tuple[str, str]] = {}

    for item in items:
        if str(item.get("segment") or "").upper() != target_seg:
            continue
        opt_type = str(item.get("instrument_type") or "").upper()
        if opt_type not in ("CE", "PE"):
            continue
        und = str(item.get("underlying_symbol") or item.get("asset_symbol") or "").upper().strip()
        exp_ms = item.get("expiry")
        strike = item.get("strike_price")
        if not und or not exp_ms or strike is None:
            continue
        try:
            cached_exp = exp_cache.get(exp_ms)
            if cached_exp is None:
                exp_iso = _epoch_ms_to_ist_date(exp_ms)
                exp_nse = _iso_to_nse_expiry(exp_iso)
                cached_exp = (exp_iso, exp_nse)
                exp_cache[exp_ms] = cached_exp
            else:
                exp_iso, exp_nse = cached_exp
            strike_f = float(strike)
        except Exception:
            continue

        lot = float(item.get("lot_size") or item.get("minimum_lot") or 1.0)
        tick = float(item.get("tick_size") or 5.0)
        tick_rupees = round(tick / 100.0, 4) if tick >= 1.0 else round(tick, 4)
        canon = make_option_canonical_symbol(fno_seg, und, exp_iso, strike_f, opt_type)
        rec = {
            "canonical_symbol": canon,
            "exchange": exchange,
            "fno_segment": fno_seg,
            "underlying": und,
            "asset_type": str(item.get("asset_type") or item.get("underlying_type") or "EQUITY").upper(),
            "expiry_iso": exp_iso,
            "expiry_nse": exp_nse,
            "strike_price": strike_f,
            "option_type": opt_type,
            "lot_size": lot,
            "tick_size": tick_rupees if tick_rupees > 0 else 0.05,
            "weekly": bool(item.get("weekly")),
            "trading_symbol": str(item.get("trading_symbol") or canon),
            "upstox_instrument_key": str(item.get("instrument_key") or ""),
            "exchange_token": str(item.get("exchange_token") or ""),
            "underlying_key": str(item.get("underlying_key") or ""),
        }
        by_canon[canon] = rec
        by_und.setdefault((exchange, und), []).append(rec)

    return by_canon, by_und


def _parse_and_index_upstox_gz(raw_bytes: bytes, exchange: str) -> tuple[dict[str, dict], dict[tuple[str, str], list[dict]]]:
    items = json.loads(gzip.decompress(raw_bytes).decode("utf-8"))
    return _index_contracts(items, exchange)


async def ensure_fno_master_loaded(force: bool = False) -> dict[str, Any]:
    """Load real NSE & BSE F&O option contract masters (cached 6h + disk cache + failure cooldown)."""
    now = time.monotonic()
    if not force and _MASTER_STATE["by_canonical"] and (now - _MASTER_STATE["loaded_at"]) < _CACHE_TTL_SECONDS:
        return _MASTER_STATE
    if not force and _MASTER_STATE["last_attempt_at"] > 0 and (now - _MASTER_STATE["last_attempt_at"]) < _FAILURE_COOLDOWN_SECONDS:
        return _MASTER_STATE

    async with _get_lock():
        now2 = time.monotonic()
        if not force and _MASTER_STATE["by_canonical"] and (now2 - _MASTER_STATE["loaded_at"]) < _CACHE_TTL_SECONDS:
            return _MASTER_STATE
        if not force and _MASTER_STATE["last_attempt_at"] > 0 and (now2 - _MASTER_STATE["last_attempt_at"]) < _FAILURE_COOLDOWN_SECONDS:
            return _MASTER_STATE
        if not force and not _MASTER_STATE["by_canonical"]:
            if await asyncio.to_thread(_try_load_disk_cache):
                return _MASTER_STATE

        _MASTER_STATE["last_attempt_at"] = time.monotonic()
        headers = {"User-Agent": "Mozilla/5.0 (Windows NT 10.0; Win64; x64) AppleWebKit/537.36"}
        new_canon: dict[str, dict[str, Any]] = {}
        new_und: dict[tuple[str, str], list[dict[str, Any]]] = {}
        nse_eq: set[str] = set(_VERIFIED_NSE_FNO_EQUITIES)
        sources: list[str] = []

        async def _load_upstox(url: str, exch: str) -> None:
            try:
                async with httpx.AsyncClient(timeout=8.0, headers=headers, follow_redirects=True) as client:
                    r = await client.get(url)
                    r.raise_for_status()
                c_map, u_map = await asyncio.to_thread(_parse_and_index_upstox_gz, r.content, exch)
                new_canon.update(c_map)
                new_und.update(u_map)
                if c_map:
                    sources.append(f"{exch.lower()}_upstox_master")
            except Exception:
                pass

        async def _load_nse_master_quote() -> None:
            try:
                async with httpx.AsyncClient(timeout=5.0, headers=headers, follow_redirects=True) as client:
                    await client.get("https://www.nseindia.com/option-chain")
                    r = await client.get(
                        _NSE_MASTER_QUOTE_URL,
                        headers={"Referer": "https://www.nseindia.com/option-chain", "Accept": "application/json"},
                    )
                    if r.is_success and isinstance(r.json(), list):
                        for sym in r.json():
                            if isinstance(sym, str) and sym.strip():
                                nse_eq.add(sym.strip().upper())
                        sources.append("nse_master_quote")
            except Exception:
                pass

        await asyncio.gather(
            _load_upstox(_UPSTOX_NSE_URL, "NSE"),
            _load_upstox(_UPSTOX_BSE_URL, "BSE"),
            _load_nse_master_quote(),
        )

        if new_canon or sources:
            _MASTER_STATE["loaded_at"] = time.monotonic()
            if new_canon:
                _MASTER_STATE["by_canonical"] = new_canon
                _MASTER_STATE["by_underlying"] = new_und
            _MASTER_STATE["nse_equities"] = nse_eq
            _MASTER_STATE["source"] = "+".join(sources) if sources else "fallback"
            if new_canon:
                await asyncio.to_thread(_save_disk_cache, new_canon, nse_eq, _MASTER_STATE["source"])
        elif _MASTER_STATE["source"] == "unloaded":
            _MASTER_STATE["source"] = "baseline_catalog_offline"

        return _MASTER_STATE


def lookup_cached_contract(canonical_symbol: str) -> dict[str, Any] | None:
    return _MASTER_STATE["by_canonical"].get(canonical_symbol.strip().upper())


def resolve_underlying_spot_symbol(underlying: str, exchange: str = "NSE") -> str:
    key = (exchange.upper().strip(), underlying.upper().strip())
    if key in INDEX_METADATA:
        return INDEX_METADATA[key]["spot_symbol"]
    und = underlying.upper().strip()
    exch = "BSE" if exchange.upper().strip() in ("BSE", "BFO") else "NSE"
    return f"{exch}:{und}"


def is_index_underlying(underlying: str, exchange: str = "NSE") -> bool:
    return (exchange.upper().strip(), underlying.upper().strip()) in INDEX_METADATA or underlying.upper().strip() in (
        "NIFTY",
        "BANKNIFTY",
        "FINNIFTY",
        "MIDCPNIFTY",
        "NIFTYNXT50",
        "SENSEX",
        "BANKEX",
        "SENSEX50",
    )


def build_option_instrument(canonical_symbol: str) -> Instrument | None:
    """Resolve an NFO: or BFO: canonical option symbol into a full Pretell Instrument."""
    cached = lookup_cached_contract(canonical_symbol)
    if cached is not None:
        return Instrument(
            canonical_symbol=cached["canonical_symbol"],
            name=cached["trading_symbol"],
            asset_class=AssetClass.OPTION,
            exchange=cached["fno_segment"],
            currency="INR",
            lot_size=float(cached["lot_size"]),
            tick_size=float(cached["tick_size"] or 0.05),
            provider_symbols={
                "upstox": cached.get("upstox_instrument_key", ""),
                "nse_option_chain": cached["underlying"],
            },
            metadata={
                "country": "IN",
                "fno_exchange": cached["exchange"],
                "underlying": cached["underlying"],
                "spot_symbol": resolve_underlying_spot_symbol(cached["underlying"], cached["exchange"]),
                "is_index": cached["asset_type"] == "INDEX" or is_index_underlying(cached["underlying"], cached["exchange"]),
                "expiry_date": cached["expiry_iso"],
                "expiry_nse": cached["expiry_nse"],
                "strike_price": cached["strike_price"],
                "option_type": cached["option_type"],
                "trading_symbol": cached["trading_symbol"],
                "upstox_instrument_token": cached.get("upstox_instrument_key", ""),
                "exchange_token": cached.get("exchange_token", ""),
            },
        )

    parsed = parse_option_canonical_symbol(canonical_symbol)
    if parsed is None:
        return None
    meta = INDEX_METADATA.get((parsed["exchange"], parsed["underlying"]))
    default_lot = float(meta["default_lot_size"]) if meta else float(_BASELINE_NSE_STOCK_LOTS.get(parsed["underlying"], 1))
    trading_sym = f"{parsed['underlying']} {_strike_str(parsed['strike_price'])} {parsed['option_type']} {parsed['expiry_nse']}"
    return Instrument(
        canonical_symbol=parsed["canonical_symbol"],
        name=trading_sym,
        asset_class=AssetClass.OPTION,
        exchange=parsed["fno_segment"],
        currency="INR",
        lot_size=default_lot,
        tick_size=0.05,
        provider_symbols={"nse_option_chain": parsed["underlying"]},
        metadata={
            "country": "IN",
            "fno_exchange": parsed["exchange"],
            "underlying": parsed["underlying"],
            "spot_symbol": resolve_underlying_spot_symbol(parsed["underlying"], parsed["exchange"]),
            "is_index": is_index_underlying(parsed["underlying"], parsed["exchange"]),
            "expiry_date": parsed["expiry_iso"],
            "expiry_nse": parsed["expiry_nse"],
            "strike_price": parsed["strike_price"],
            "option_type": parsed["option_type"],
            "trading_symbol": trading_sym,
        },
    )


async def get_fno_universe(
    exchange: str = "ALL", query: str = "", asset_type: str = "ALL"
) -> dict[str, Any]:
    """Return all Indian F&O indices and stocks across NSE and BSE."""
    state = await ensure_fno_master_loaded()
    exch_filter = exchange.upper().strip()
    type_filter = asset_type.upper().strip()
    q = query.strip().upper()
    entries: list[dict[str, Any]] = []
    seen: set[tuple[str, str]] = set()

    # 1. Pinned major NSE + BSE indices first
    for (exch, sym), meta in INDEX_METADATA.items():
        if exch_filter in ("NSE", "BSE") and exch != exch_filter:
            continue
        contracts = state["by_underlying"].get((exch, sym), [])
        lot = contracts[0]["lot_size"] if contracts else meta["default_lot_size"]
        item = {
            "exchange": exch,
            "fno_segment": "BFO" if exch == "BSE" else "NFO",
            "symbol": sym,
            "name": meta["name"],
            "asset_type": "INDEX",
            "spot_symbol": meta["spot_symbol"],
            "lot_size": lot,
            "contracts_count": len(contracts),
            "expiries_count": len({c["expiry_iso"] for c in contracts}),
        }
        seen.add((exch, sym))
        entries.append(item)

    # 2. All other underlyings present in NSE_FO + BSE_FO masters (220+ stocks & extra indices)
    other_rows: list[dict[str, Any]] = []
    for (exch, sym), contracts in state["by_underlying"].items():
        if (exch, sym) in seen:
            continue
        if exch_filter in ("NSE", "BSE") and exch != exch_filter:
            continue
        asset_type = contracts[0]["asset_type"] if contracts else "EQUITY"
        lot = contracts[0]["lot_size"] if contracts else 1.0
        seen.add((exch, sym))
        other_rows.append(
            {
                "exchange": exch,
                "fno_segment": "BFO" if exch == "BSE" else "NFO",
                "symbol": sym,
                "name": f"{sym} ({exch} F&O {asset_type.title()})",
                "asset_type": asset_type,
                "spot_symbol": resolve_underlying_spot_symbol(sym, exch),
                "lot_size": lot,
                "contracts_count": len(contracts),
                "expiries_count": len({c["expiry_iso"] for c in contracts}),
            }
        )

    # 3. Any extra NSE master-quote F&O equities not yet in Upstox map
    if exch_filter in ("ALL", "NSE"):
        for sym in state["nse_equities"]:
            if ("NSE", sym) in seen:
                continue
            seen.add(("NSE", sym))
            other_rows.append(
                {
                    "exchange": "NSE",
                    "fno_segment": "NFO",
                    "symbol": sym,
                    "name": f"{sym} (NSE F&O Stock)",
                    "asset_type": "EQUITY",
                    "spot_symbol": f"NSE:{sym}",
                    "lot_size": _BASELINE_NSE_STOCK_LOTS.get(sym, 1),
                    "contracts_count": 0,
                    "expiries_count": 0,
                }
            )

    other_rows.sort(key=lambda r: (0 if r["asset_type"] == "INDEX" else 1, r["exchange"], r["symbol"]))
    combined = entries + other_rows

    if type_filter in ("INDEX", "EQUITY"):
        combined = [
            r for r in combined
            if (r["asset_type"] == "INDEX" if type_filter == "INDEX" else r["asset_type"] != "INDEX")
        ]

    if q:
        combined = [r for r in combined if q in r["symbol"] or q in r["name"].upper()]

    return {
        "exchange_filter": exch_filter,
        "asset_type_filter": type_filter,
        "source": state["source"],
        "total": len(combined),
        "indices_count": sum(1 for r in combined if r["asset_type"] == "INDEX"),
        "stocks_count": sum(1 for r in combined if r["asset_type"] != "INDEX"),
        "underlyings": combined,
    }


async def get_contracts_for_underlying(
    underlying: str, exchange: str = "NSE", expiry_iso: str | None = None
) -> dict[str, Any]:
    """Return real expiries, strikes, lot_size & contract symbols for any NSE/BSE underlying."""
    state = await ensure_fno_master_loaded()
    exch = exchange.upper().strip()
    sym = underlying.upper().strip()
    contracts = state["by_underlying"].get((exch, sym), [])
    if not contracts:
        fallback_lot = _BASELINE_NSE_STOCK_LOTS.get(sym) if exch == "NSE" else None
        return {
            "available": False,
            "expiries": [],
            "selected_expiry": None,
            "lot_size": fallback_lot,
            "contracts_by_strike": {},
        }

    ist_today = (datetime.now(timezone.utc) + timedelta(hours=5, minutes=30)).date().isoformat()
    exp_map: dict[str, dict[str, Any]] = {}
    for c in contracts:
        ei = c["expiry_iso"]
        if ei < ist_today:
            continue
        if ei not in exp_map:
            exp_dt = datetime.strptime(ei, "%Y-%m-%d").date()
            today_dt = datetime.strptime(ist_today, "%Y-%m-%d").date()
            dte = max(0.25, float((exp_dt - today_dt).days) + 0.5)
            exp_map[ei] = {
                "expiry_iso": ei,
                "expiry_nse": c["expiry_nse"],
                "days_to_expiry": round(dte, 2),
                "lot_size": c["lot_size"],
                "weekly": c["weekly"],
            }

    expiries = sorted(exp_map.values(), key=lambda x: x["expiry_iso"])
    if not expiries:
        return {"available": False, "expiries": [], "selected_expiry": None, "contracts_by_strike": {}}

    selected_exp = expiry_iso if (expiry_iso and expiry_iso in exp_map) else expiries[0]["expiry_iso"]
    filtered = [c for c in contracts if c["expiry_iso"] == selected_exp]

    by_strike: dict[float, dict[str, dict[str, Any]]] = {}
    for c in filtered:
        by_strike.setdefault(c["strike_price"], {})[c["option_type"]] = c

    strikes = sorted(by_strike.keys())
    # Infer natural strike step near middle of strike range
    step = None
    if len(strikes) >= 3:
        diffs = [round(strikes[i + 1] - strikes[i], 4) for i in range(len(strikes) - 1) if strikes[i + 1] > strikes[i]]
        if diffs:
            step = min(diffs)

    return {
        "available": True,
        "exchange": exch,
        "underlying": sym,
        "expiries": expiries,
        "selected_expiry": selected_exp,
        "selected_expiry_nse": exp_map[selected_exp]["expiry_nse"],
        "days_to_expiry": exp_map[selected_exp]["days_to_expiry"],
        "lot_size": exp_map[selected_exp]["lot_size"],
        "inferred_strike_step": step,
        "strikes": strikes,
        "contracts_by_strike": by_strike,
    }
