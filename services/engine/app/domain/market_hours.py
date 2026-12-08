"""Real-time timezone-aware exchange session & verified network clock calculator."""

from __future__ import annotations

from datetime import date, datetime, time, timezone
from email.utils import parsedate_to_datetime
import threading
import time as _time
from zoneinfo import ZoneInfo

import httpx

from app.domain.models import AssetClass, Instrument

# Verified network UTC offset (network_utc_epoch - time.monotonic())
_CLOCK_LOCK = threading.Lock()
_CLOCK_ANCHOR: dict = {
    "synced": False,
    "last_sync_mono": 0.0,
    "utc_at_sync": 0.0,
    "source": "system_utc",
}
_CLOCK_RESYNC_SEC = 120.0

# Major public market holidays (YYYY-MM-DD in exchange local calendar)
_MARKET_HOLIDAYS: dict[str, set[str]] = {
    "NSE": {
        "2026-01-26", "2026-03-03", "2026-03-26", "2026-03-31", "2026-04-03",
        "2026-04-14", "2026-05-01", "2026-05-28", "2026-06-26", "2026-09-14",
        "2026-10-02", "2026-10-20", "2026-11-10", "2026-11-24", "2026-12-25",
    },
    "BSE": {
        "2026-01-26", "2026-03-03", "2026-03-26", "2026-03-31", "2026-04-03",
        "2026-04-14", "2026-05-01", "2026-05-28", "2026-06-26", "2026-09-14",
        "2026-10-02", "2026-10-20", "2026-11-10", "2026-11-24", "2026-12-25",
    },
    "NYSE": {
        "2026-01-01", "2026-01-19", "2026-02-16", "2026-04-03", "2026-05-25",
        "2026-06-19", "2026-07-03", "2026-09-07", "2026-11-26", "2026-12-25",
    },
    "NASDAQ": {
        "2026-01-01", "2026-01-19", "2026-02-16", "2026-04-03", "2026-05-25",
        "2026-06-19", "2026-07-03", "2026-09-07", "2026-11-26", "2026-12-25",
    },
}

_EXCHANGE_SCHEDULES: dict[str, dict] = {
    "NSE": {
        "tz": "Asia/Kolkata",
        "tz_abbr": "IST",
        "pre_open": time(9, 0),
        "open": time(9, 15),
        "close": time(15, 30),
        "after_close": None,
        "hours_label": "09:15 – 15:30 IST (Mon–Fri)",
    },
    "BSE": {
        "tz": "Asia/Kolkata",
        "tz_abbr": "IST",
        "pre_open": time(9, 0),
        "open": time(9, 15),
        "close": time(15, 30),
        "after_close": None,
        "hours_label": "09:15 – 15:30 IST (Mon–Fri)",
    },
    "NASDAQ": {
        "tz": "America/New_York",
        "tz_abbr": "ET",
        "pre_open": time(4, 0),
        "open": time(9, 30),
        "close": time(16, 0),
        "after_close": time(20, 0),
        "hours_label": "09:30 – 16:00 ET (Mon–Fri)",
    },
    "NYSE": {
        "tz": "America/New_York",
        "tz_abbr": "ET",
        "pre_open": time(4, 0),
        "open": time(9, 30),
        "close": time(16, 0),
        "after_close": time(20, 0),
        "hours_label": "09:30 – 16:00 ET (Mon–Fri)",
    },
    "OPRA": {
        "tz": "America/New_York",
        "tz_abbr": "ET",
        "pre_open": None,
        "open": time(9, 30),
        "close": time(16, 0),
        "after_close": None,
        "hours_label": "09:30 – 16:00 ET (Mon–Fri)",
    },
    "LSE": {
        "tz": "Europe/London",
        "tz_abbr": "UK",
        "pre_open": time(7, 50),
        "open": time(8, 0),
        "close": time(16, 30),
        "after_close": None,
        "hours_label": "08:00 – 16:30 UK (Mon–Fri)",
    },
    "XETRA": {
        "tz": "Europe/Berlin",
        "tz_abbr": "CET",
        "pre_open": None,
        "open": time(9, 0),
        "close": time(17, 30),
        "after_close": None,
        "hours_label": "09:00 – 17:30 CET (Mon–Fri)",
    },
    "EPA": {
        "tz": "Europe/Paris",
        "tz_abbr": "CET",
        "pre_open": None,
        "open": time(9, 0),
        "close": time(17, 30),
        "after_close": None,
        "hours_label": "09:00 – 17:30 CET (Mon–Fri)",
    },
    "SIX": {
        "tz": "Europe/Zurich",
        "tz_abbr": "CET",
        "pre_open": None,
        "open": time(9, 0),
        "close": time(17, 30),
        "after_close": None,
        "hours_label": "09:00 – 17:30 CET (Mon–Fri)",
    },
    "TSE": {
        "tz": "Asia/Tokyo",
        "tz_abbr": "JST",
        "pre_open": None,
        "open": time(9, 0),
        "close": time(15, 30),
        "after_close": None,
        "hours_label": "09:00 – 15:30 JST (Mon–Fri)",
    },
    "HKEX": {
        "tz": "Asia/Hong_Kong",
        "tz_abbr": "HKT",
        "pre_open": None,
        "open": time(9, 30),
        "close": time(16, 0),
        "after_close": None,
        "hours_label": "09:30 – 16:00 HKT (Mon–Fri)",
    },
    "ASX": {
        "tz": "Australia/Sydney",
        "tz_abbr": "AEST",
        "pre_open": None,
        "open": time(10, 0),
        "close": time(16, 0),
        "after_close": None,
        "hours_label": "10:00 – 16:00 AEST (Mon–Fri)",
    },
    "SGX": {
        "tz": "Asia/Singapore",
        "tz_abbr": "SGT",
        "pre_open": None,
        "open": time(9, 0),
        "close": time(17, 0),
        "after_close": None,
        "hours_label": "09:00 – 17:00 SGT (Mon–Fri)",
    },
    "KRX": {
        "tz": "Asia/Seoul",
        "tz_abbr": "KST",
        "pre_open": None,
        "open": time(9, 0),
        "close": time(15, 30),
        "after_close": None,
        "hours_label": "09:00 – 15:30 KST (Mon–Fri)",
    },
    "TSX": {
        "tz": "America/Toronto",
        "tz_abbr": "ET",
        "pre_open": None,
        "open": time(9, 30),
        "close": time(16, 0),
        "after_close": None,
        "hours_label": "09:30 – 16:00 ET (Mon–Fri)",
    },
}


def sync_network_clock(force: bool = False) -> tuple[datetime, str]:
    """Verify current UTC against real exchange/network time when available."""
    mono_now = _time.monotonic()
    with _CLOCK_LOCK:
        age = mono_now - _CLOCK_ANCHOR["last_sync_mono"]
        if _CLOCK_ANCHOR["synced"] and not force and age < _CLOCK_RESYNC_SEC:
            dt = datetime.fromtimestamp(_CLOCK_ANCHOR["utc_at_sync"] + age, tz=timezone.utc)
            return dt, str(_CLOCK_ANCHOR["source"])

    # Fast HTTP atomic time probes (Binance serverTime -> Cloudflare/Google Date header)
    try:
        r = httpx.get("https://api.binance.com/api/v3/time", timeout=2.5)
        if r.status_code == 200:
            srv_ms = r.json().get("serverTime")
            if srv_ms:
                utc_sec = float(srv_ms) / 1000.0
                now_m = _time.monotonic()
                with _CLOCK_LOCK:
                    _CLOCK_ANCHOR.update(
                        {"synced": True, "last_sync_mono": now_m, "utc_at_sync": utc_sec, "source": "binance_atomic"}
                    )
                return datetime.fromtimestamp(utc_sec, tz=timezone.utc), "binance_atomic"
    except Exception:
        pass

    try:
        r = httpx.head("https://www.google.com", timeout=2.5)
        date_hdr = r.headers.get("date")
        if date_hdr:
            dt = parsedate_to_datetime(date_hdr).astimezone(timezone.utc)
            utc_sec = dt.timestamp()
            now_m = _time.monotonic()
            with _CLOCK_LOCK:
                _CLOCK_ANCHOR.update(
                    {"synced": True, "last_sync_mono": now_m, "utc_at_sync": utc_sec, "source": "http_network_date"}
                )
            return dt, "http_network_date"
    except Exception:
        pass

    return datetime.now(timezone.utc), "system_utc"


def verified_now_utc() -> tuple[datetime, str]:
    mono_now = _time.monotonic()
    with _CLOCK_LOCK:
        if _CLOCK_ANCHOR["synced"]:
            age = mono_now - _CLOCK_ANCHOR["last_sync_mono"]
            if age < _CLOCK_RESYNC_SEC:
                return datetime.fromtimestamp(_CLOCK_ANCHOR["utc_at_sync"] + age, tz=timezone.utc), str(_CLOCK_ANCHOR["source"])
    return sync_network_clock(force=False)


def get_market_session_status(inst: Instrument, now_utc: datetime | None = None) -> dict:
    """Return real-time exchange market session state, verified local time, IST time & trading hours."""
    if now_utc is not None:
        utc_dt = now_utc.astimezone(timezone.utc)
        clock_source = "explicit"
    else:
        utc_dt, clock_source = verified_now_utc()

    ist_dt = utc_dt.astimezone(ZoneInfo("Asia/Kolkata"))
    ist_str = ist_dt.strftime("%a, %d %b %Y · %H:%M:%S IST")
    utc_epoch_ms = int(utc_dt.timestamp() * 1000)

    exch = (inst.exchange or "").upper().strip()

    # 24/7 Crypto
    if inst.asset_class == AssetClass.CRYPTO or exch == "BINANCE":
        return {
            "exchange": exch or "CRYPTO",
            "timezone": "UTC",
            "is_open": True,
            "session_state": "LIVE_24_7",
            "session_label": "24/7 LIVE MARKET",
            "trading_hours": "24/7 Continuous Spot Feed",
            "exchange_time": utc_dt.strftime("%a, %d %b %Y · %H:%M:%S UTC"),
            "ist_time": ist_str,
            "utc_time_iso": utc_dt.isoformat(),
            "utc_epoch_ms": utc_epoch_ms,
            "clock_source": clock_source,
        }

    # Global Forex & CME Futures: Open Sun 17:00 NY to Fri 17:00 NY
    if inst.asset_class in (AssetClass.FOREX, AssetClass.FUTURE) or exch in ("FX", "CME"):
        ny_dt = utc_dt.astimezone(ZoneInfo("America/New_York"))
        wd = ny_dt.weekday()  # 0=Mon .. 4=Fri, 5=Sat, 6=Sun
        t = ny_dt.time()
        is_open = (
            (wd < 4)
            or (wd == 4 and t < time(17, 0))
            or (wd == 6 and t >= time(17, 0))
        )
        return {
            "exchange": exch or "FX",
            "timezone": "America/New_York",
            "is_open": is_open,
            "session_state": "OPEN" if is_open else "CLOSED",
            "session_label": "MARKET OPEN" if is_open else "MARKET CLOSED (WEEKEND)",
            "trading_hours": "Sun 17:00 – Fri 17:00 ET",
            "exchange_time": ny_dt.strftime("%a, %d %b %Y · %H:%M:%S ET"),
            "ist_time": ist_str,
            "utc_time_iso": utc_dt.isoformat(),
            "utc_epoch_ms": utc_epoch_ms,
            "clock_source": clock_source,
        }

    sched = _EXCHANGE_SCHEDULES.get(exch, _EXCHANGE_SCHEDULES["NYSE"])
    ex_dt = utc_dt.astimezone(ZoneInfo(sched["tz"]))
    wd = ex_dt.weekday()
    t = ex_dt.time()
    ex_date_iso = ex_dt.date().isoformat()
    ex_str = f"{ex_dt.strftime('%a, %d %b %Y · %H:%M:%S')} {sched['tz_abbr']}"

    if ex_date_iso in _MARKET_HOLIDAYS.get(exch, set()):
        state = "CLOSED"
        label = "MARKET CLOSED (EXCHANGE HOLIDAY)"
        is_open = False
    elif wd >= 5:
        state = "CLOSED"
        label = "MARKET CLOSED (WEEKEND)"
        is_open = False
    elif sched["open"] <= t <= sched["close"]:
        state = "OPEN"
        label = "MARKET OPEN"
        is_open = True
    elif sched["pre_open"] and sched["pre_open"] <= t < sched["open"]:
        state = "PRE_MARKET"
        label = "PRE-MARKET SESSION"
        is_open = False
    elif sched["after_close"] and sched["close"] < t <= sched["after_close"]:
        state = "AFTER_HOURS"
        label = "AFTER-HOURS SESSION"
        is_open = False
    else:
        state = "CLOSED"
        label = "MARKET CLOSED"
        is_open = False

    return {
        "exchange": exch or "GLOBAL",
        "timezone": sched["tz"],
        "is_open": is_open,
        "session_state": state,
        "session_label": label,
        "trading_hours": sched["hours_label"],
        "exchange_time": ex_str,
        "ist_time": ist_str,
        "utc_time_iso": utc_dt.isoformat(),
        "utc_epoch_ms": utc_epoch_ms,
        "clock_source": clock_source,
    }
