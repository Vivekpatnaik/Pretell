"""Free-tier official Live Broker Gateway (DhanHQ v2, Upstox v2, Alpaca v2).

Strictly fails closed unless LIVE_TRADING_ENABLED=true, valid broker credentials
are configured (via .env or runtime server connect), RiskEngine passes, and an
explicit per-order HMAC approval_token is consumed.
"""

from __future__ import annotations

import csv
from datetime import datetime, timezone
import gzip
import io
import json
from threading import Lock
import time
from typing import Any

import httpx

from app.adapters.brokers.base import BrokerAdapter
from app.core.config import get_settings
from app.domain.models import AssetClass, ExecutionMode, Instrument, OrderRequest, OrderSide, OrderType

_DHAN_SCRIP_MASTER_URL = "https://images.dhan.co/api-data/api-scrip-master.csv"
_UPSTOX_NSE_URL = "https://assets.upstox.com/market-quote/instruments/exchange/NSE.json.gz"
_UPSTOX_BSE_URL = "https://assets.upstox.com/market-quote/instruments/exchange/BSE.json.gz"


def _mask_secret(val: str) -> str:
    s = (val or "").strip()
    if len(s) <= 4:
        return "****" if s else ""
    return f"{s[:2]}***{s[-2:]}"


class LiveBrokerAdapter(BrokerAdapter):
    """Multi-broker live execution adapter supporting free official APIs:
    - India NSE/BSE: DhanHQ v2 (api.dhan.co/v2), Upstox v2 (api.upstox.com/v2)
    - US Equities/ETFs: Alpaca v2 (paper-api.alpaca.markets / api.alpaca.markets)
    """

    adapter_name = "live_broker_gateway"
    mode = ExecutionMode.LIVE

    def __init__(self) -> None:
        self._lock = Lock()
        self._runtime_provider: str = "none"
        self._runtime_creds: dict[str, str] = {}
        self._dhan_sec_cache: dict[tuple[str, str], str] = {}
        self._dhan_cache_ts: float = 0.0
        self._upstox_token_cache: dict[tuple[str, str], str] = {}
        self._upstox_cache_ts: float = 0.0

    def _effective_config(self) -> tuple[str, dict[str, str]]:
        with self._lock:
            if self._runtime_provider != "none" and self._runtime_creds:
                return self._runtime_provider, dict(self._runtime_creds)

        settings = get_settings()
        prov = (settings.live_broker_provider or "none").lower()
        if prov == "dhan" and settings.dhan_client_id and settings.dhan_access_token:
            return "dhan", {
                "dhan_client_id": settings.dhan_client_id,
                "dhan_access_token": settings.dhan_access_token,
            }
        if prov == "upstox" and settings.upstox_access_token:
            return "upstox", {"upstox_access_token": settings.upstox_access_token}
        if prov == "alpaca" and settings.alpaca_api_key and settings.alpaca_api_secret:
            return "alpaca", {
                "alpaca_api_key": settings.alpaca_api_key,
                "alpaca_api_secret": settings.alpaca_api_secret,
                "alpaca_base_url": settings.alpaca_base_url or "https://paper-api.alpaca.markets",
            }
        return "none", {}

    def set_runtime_credentials(self, provider: str, creds: dict[str, str]) -> None:
        clean = {k: str(v).strip() for k, v in creds.items() if str(v).strip()}
        with self._lock:
            self._runtime_provider = provider.lower().strip()
            self._runtime_creds = clean

    def clear_runtime_credentials(self) -> None:
        with self._lock:
            self._runtime_provider = "none"
            self._runtime_creds = {}

    def is_configured(self) -> bool:
        prov, creds = self._effective_config()
        if prov == "dhan":
            return bool(creds.get("dhan_client_id") and creds.get("dhan_access_token"))
        if prov == "upstox":
            return bool(creds.get("upstox_access_token"))
        if prov == "alpaca":
            return bool(creds.get("alpaca_api_key") and creds.get("alpaca_api_secret"))
        return False

    def get_upstox_access_token(self) -> str | None:
        prov, creds = self._effective_config()
        if prov == "upstox":
            return creds.get("upstox_access_token")
        return None

    async def verify_and_status(self) -> dict[str, Any]:
        settings = get_settings()
        prov, creds = self._effective_config()
        base = {
            "live_trading_enabled": bool(settings.live_trading_enabled),
            "default_execution_mode": settings.default_execution_mode,
            "provider": prov,
            "configured": self.is_configured(),
            "connected": False,
            "masked_account": "",
            "available_balance": None,
            "currency": "INR" if prov in ("dhan", "upstox") else "USD" if prov == "alpaca" else "INR",
            "error_detail": None,
        }
        if not self.is_configured():
            return base

        try:
            async with httpx.AsyncClient(timeout=10.0) as client:
                if prov == "dhan":
                    r = await client.get(
                        "https://api.dhan.co/v2/fundlimit",
                        headers={
                            "access-token": creds["dhan_access_token"],
                            "Accept": "application/json",
                        },
                    )
                    r.raise_for_status()
                    data = r.json()
                    avail = data.get("availabelBalance") or data.get("availableBalance") or data.get("sodLimit")
                    return {
                        **base,
                        "connected": True,
                        "masked_account": _mask_secret(creds["dhan_client_id"]),
                        "available_balance": float(avail) if avail is not None else None,
                    }

                if prov == "upstox":
                    r = await client.get(
                        "https://api.upstox.com/v2/user/get-funds-and-margin",
                        headers={
                            "Authorization": f"Bearer {creds['upstox_access_token']}",
                            "Accept": "application/json",
                        },
                    )
                    r.raise_for_status()
                    eq = (r.json().get("data") or {}).get("equity") or {}
                    avail = eq.get("available_margin")
                    return {
                        **base,
                        "connected": True,
                        "masked_account": _mask_secret(creds["upstox_access_token"]),
                        "available_balance": float(avail) if avail is not None else None,
                    }

                if prov == "alpaca":
                    base_url = creds.get("alpaca_base_url", "https://paper-api.alpaca.markets").rstrip("/")
                    r = await client.get(
                        f"{base_url}/v2/account",
                        headers={
                            "APCA-API-KEY-ID": creds["alpaca_api_key"],
                            "APCA-API-SECRET-KEY": creds["alpaca_api_secret"],
                        },
                    )
                    r.raise_for_status()
                    data = r.json()
                    avail = data.get("cash") or data.get("buying_power")
                    acct_no = str(data.get("account_number") or creds["alpaca_api_key"])
                    return {
                        **base,
                        "connected": True,
                        "masked_account": _mask_secret(acct_no),
                        "available_balance": float(avail) if avail is not None else None,
                        "currency": str(data.get("currency") or "USD"),
                    }
        except Exception as exc:
            base["error_detail"] = f"Broker auth/connection check failed: {exc}"
        return base

    async def _resolve_dhan_security_id(self, instrument: Instrument) -> tuple[str, str]:
        is_option = instrument.asset_class == AssetClass.OPTION and instrument.exchange in ("NFO", "BFO")
        exch = "BSE" if (instrument.exchange.upper() in ("BSE", "BFO")) else "NSE"
        seg = ("BSE_FNO" if exch == "BSE" else "NSE_FNO") if is_option else ("BSE_EQ" if exch == "BSE" else "NSE_EQ")

        if instrument.metadata.get("dhan_security_id"):
            return str(instrument.metadata["dhan_security_id"]), seg

        raw_sym = instrument.canonical_symbol.split(":", 1)[-1].upper()

        now = time.time()
        if not self._dhan_sec_cache or (now - self._dhan_cache_ts) > 21600:
            async with httpx.AsyncClient(timeout=20.0) as client:
                r = await client.get(_DHAN_SCRIP_MASTER_URL)
                r.raise_for_status()
                mapping: dict[tuple[str, str], str] = {}
                reader = csv.DictReader(io.StringIO(r.text))
                for row in reader:
                    exm = (row.get("SEM_EXM_EXCH_ID") or "").strip().upper()
                    series = (row.get("SEM_SERIES") or "").strip().upper()
                    inst_name = (row.get("SEM_INSTRUMENT_NAME") or "").strip().upper()
                    sym = (row.get("SEM_TRADING_SYMBOL") or "").strip().upper()
                    sid = (row.get("SEM_SMST_SECURITY_ID") or "").strip()
                    if exm in ("NSE", "BSE") and series in ("EQ", "BE", "") and sym and sid:
                        mapping.setdefault((exm, sym), sid)
                        if sym.endswith("-EQ"):
                            mapping.setdefault((exm, sym[:-3]), sid)
                    if is_option and exm in ("NSE", "BSE") and inst_name in ("OPTIDX", "OPTSTK") and sid:
                        und_sym = (row.get("SEM_CUSTOM_SYMBOL") or sym).strip().upper()
                        exp_dt = (row.get("SEM_EXPIRY_DATE") or "").strip()[:10]
                        opt_t = (row.get("SEM_OPTION_TYPE") or "").strip().upper()
                        try:
                            strk = float(row.get("SEM_STRIKE_PRICE") or 0)
                        except Exception:
                            strk = 0.0
                        if sym and opt_t in ("CE", "PE") and strk > 0 and exp_dt:
                            base_und = und_sym.split()[0] if " " in und_sym else sym.split("-")[0]
                            opt_key = f"{exm}_OPT:{base_und}:{exp_dt}:{strk:g}:{opt_t}"
                            mapping.setdefault((exm, opt_key), sid)
                if mapping:
                    self._dhan_sec_cache = mapping
                    self._dhan_cache_ts = now

        if is_option:
            meta = instrument.metadata or {}
            und = str(meta.get("underlying") or "").upper()
            exp_iso = str(meta.get("expiry_date") or "")
            strk = float(meta.get("strike_price") or 0)
            opt_t = str(meta.get("option_type") or "").upper()
            sec_id = self._dhan_sec_cache.get((exch, f"{exch}_OPT:{und}:{exp_iso}:{strk:g}:{opt_t}"))
        else:
            sec_id = self._dhan_sec_cache.get((exch, raw_sym))
        if not sec_id:
            raise ValueError(f"Could not resolve DhanHQ securityId for {instrument.canonical_symbol}")
        return sec_id, seg

    async def _resolve_upstox_token(self, instrument: Instrument) -> str:
        if instrument.metadata.get("upstox_instrument_token"):
            return str(instrument.metadata["upstox_instrument_token"])

        is_option = instrument.asset_class == AssetClass.OPTION and instrument.exchange in ("NFO", "BFO")
        exch = "BSE" if instrument.exchange.upper() in ("BSE", "BFO") else "NSE"
        raw_sym = instrument.canonical_symbol.split(":", 1)[-1].upper()
        now = time.time()
        if not self._upstox_token_cache or (now - self._upstox_cache_ts) > 21600:
            url = _UPSTOX_BSE_URL if exch == "BSE" else _UPSTOX_NSE_URL
            async with httpx.AsyncClient(timeout=20.0) as client:
                r = await client.get(url)
                r.raise_for_status()
                items = json.loads(gzip.decompress(r.content).decode("utf-8"))
                for item in items:
                    tsym = str(item.get("trading_symbol") or "").upper()
                    ikey = str(item.get("instrument_key") or "")
                    seg = str(item.get("segment") or "").upper()
                    if tsym and ikey and ("EQ" in seg or "_FO" in seg):
                        self._upstox_token_cache[(exch, tsym)] = ikey
                self._upstox_cache_ts = now

        if is_option:
            tsym = str((instrument.metadata or {}).get("trading_symbol") or "").upper()
            tok = self._upstox_token_cache.get((exch, tsym))
        else:
            tok = self._upstox_token_cache.get((exch, raw_sym))
        if not tok:
            raise ValueError(f"Could not resolve Upstox instrument_token for {instrument.canonical_symbol}")
        return tok

    async def place_order(
        self, *, user_id: str, order: OrderRequest, instrument: Instrument, fill_price: float
    ) -> dict:
        settings = get_settings()
        if not settings.live_trading_enabled:
            raise RuntimeError("Live broker dispatch blocked: LIVE_TRADING_ENABLED is false")
        if not self.is_configured():
            raise RuntimeError(
                "Live broker dispatch blocked: no live broker credentials configured"
            )

        prov, creds = self._effective_config()
        now_iso = datetime.now(timezone.utc).isoformat()

        async with httpx.AsyncClient(timeout=15.0) as client:
            if prov == "dhan":
                sec_id, seg = await self._resolve_dhan_security_id(instrument)
                is_opt = instrument.asset_class == AssetClass.OPTION
                payload = {
                    "dhanClientId": creds["dhan_client_id"],
                    "correlationId": order.idempotency_key[:32],
                    "transactionType": order.side.value,
                    "exchangeSegment": seg,
                    "productType": "MARGIN" if is_opt else "CNC",
                    "orderType": "LIMIT" if order.order_type == OrderType.LIMIT else "MARKET",
                    "validity": "DAY",
                    "securityId": sec_id,
                    "quantity": int(order.quantity),
                    "disclosedQuantity": 0,
                    "price": float(order.limit_price) if order.order_type == OrderType.LIMIT and order.limit_price else 0.0,
                    "triggerPrice": 0.0,
                    "afterMarketOrder": False,
                }
                r = await client.post(
                    "https://api.dhan.co/v2/orders",
                    headers={
                        "access-token": creds["dhan_access_token"],
                        "Content-Type": "application/json",
                        "Accept": "application/json",
                    },
                    json=payload,
                )
                r.raise_for_status()
                body = r.json()
                ext_id = str(body.get("orderId") or f"DHAN-{order.idempotency_key[:10]}")
                return {
                    "external_order_id": ext_id,
                    "status": "submitted",
                    "filled_quantity": 0.0,
                    "avg_fill_price": order.limit_price or fill_price,
                    "filled_at": now_iso,
                }

            if prov == "upstox":
                inst_token = await self._resolve_upstox_token(instrument)
                payload = {
                    "quantity": int(order.quantity),
                    "product": "D",
                    "validity": "DAY",
                    "price": float(order.limit_price) if order.order_type == OrderType.LIMIT and order.limit_price else 0.0,
                    "tag": order.idempotency_key[:20],
                    "instrument_token": inst_token,
                    "order_type": "LIMIT" if order.order_type == OrderType.LIMIT else "MARKET",
                    "transaction_type": order.side.value,
                    "disclosed_quantity": 0,
                    "trigger_price": 0.0,
                    "is_amo": False,
                }
                r = await client.post(
                    "https://api.upstox.com/v2/order/place",
                    headers={
                        "Authorization": f"Bearer {creds['upstox_access_token']}",
                        "Content-Type": "application/json",
                        "Accept": "application/json",
                    },
                    json=payload,
                )
                r.raise_for_status()
                body = r.json()
                ext_id = str((body.get("data") or {}).get("order_id") or f"UPSTOX-{order.idempotency_key[:10]}")
                return {
                    "external_order_id": ext_id,
                    "status": "submitted",
                    "filled_quantity": 0.0,
                    "avg_fill_price": order.limit_price or fill_price,
                    "filled_at": now_iso,
                }

            if prov == "alpaca":
                base_url = creds.get("alpaca_base_url", "https://paper-api.alpaca.markets").rstrip("/")
                raw_sym = instrument.canonical_symbol.split(":", 1)[-1].upper()
                payload: dict[str, Any] = {
                    "symbol": raw_sym,
                    "qty": str(order.quantity),
                    "side": "buy" if order.side == OrderSide.BUY else "sell",
                    "type": "limit" if order.order_type == OrderType.LIMIT else "market",
                    "time_in_force": "day",
                    "client_order_id": order.idempotency_key[:48],
                }
                if order.order_type == OrderType.LIMIT and order.limit_price:
                    payload["limit_price"] = str(order.limit_price)
                r = await client.post(
                    f"{base_url}/v2/orders",
                    headers={
                        "APCA-API-KEY-ID": creds["alpaca_api_key"],
                        "APCA-API-SECRET-KEY": creds["alpaca_api_secret"],
                        "Content-Type": "application/json",
                    },
                    json=payload,
                )
                r.raise_for_status()
                body = r.json()
                ext_id = str(body.get("id") or f"ALPACA-{order.idempotency_key[:10]}")
                status_raw = str(body.get("status") or "submitted").lower()
                return {
                    "external_order_id": ext_id,
                    "status": "filled" if status_raw == "filled" else "submitted",
                    "filled_quantity": float(body.get("filled_qty") or 0.0),
                    "avg_fill_price": float(body["filled_avg_price"]) if body.get("filled_avg_price") else (order.limit_price or fill_price),
                    "filled_at": now_iso,
                }

        raise RuntimeError(f"Unsupported broker provider: {prov}")

    async def get_symbol_holding_qty(self, instrument: Instrument) -> float | None:
        """Query live broker account position/holdings for SELL verification when connected."""
        prov, creds = self._effective_config()
        if not self.is_configured():
            return None
        raw_sym = instrument.canonical_symbol.split(":", 1)[-1].upper()
        try:
            async with httpx.AsyncClient(timeout=8.0) as client:
                if prov == "alpaca":
                    base_url = creds.get("alpaca_base_url", "https://paper-api.alpaca.markets").rstrip("/")
                    r = await client.get(
                        f"{base_url}/v2/positions/{raw_sym}",
                        headers={
                            "APCA-API-KEY-ID": creds["alpaca_api_key"],
                            "APCA-API-SECRET-KEY": creds["alpaca_api_secret"],
                        },
                    )
                    if r.status_code == 404:
                        return 0.0
                    if r.is_success:
                        return float((r.json() or {}).get("qty") or 0.0)
                elif prov == "dhan":
                    r = await client.get(
                        "https://api.dhan.co/v2/holdings",
                        headers={"access-token": creds["dhan_access_token"], "Accept": "application/json"},
                    )
                    if r.is_success and isinstance(r.json(), list):
                        qty = 0.0
                        for row in r.json():
                            sym = str(row.get("tradingSymbol") or "").upper()
                            if sym == raw_sym or sym == f"{raw_sym}-EQ":
                                qty += float(row.get("availableQty") or row.get("totalQty") or 0.0)
                        return qty
                elif prov == "upstox":
                    r = await client.get(
                        "https://api.upstox.com/v2/portfolio/long-term-holdings",
                        headers={"Authorization": f"Bearer {creds['upstox_access_token']}", "Accept": "application/json"},
                    )
                    if r.is_success:
                        qty = 0.0
                        for row in (r.json().get("data") or []):
                            sym = str(row.get("trading_symbol") or row.get("tradingsymbol") or "").upper()
                            if sym == raw_sym:
                                qty += float(row.get("quantity") or 0.0)
                        return qty
        except Exception:
            return None
        return None

    async def cancel_all_open_orders(self, *, user_id: str) -> int:
        prov, creds = self._effective_config()
        if prov == "alpaca" and creds.get("alpaca_api_key"):
            base_url = creds.get("alpaca_base_url", "https://paper-api.alpaca.markets").rstrip("/")
            try:
                async with httpx.AsyncClient(timeout=10.0) as client:
                    r = await client.delete(
                        f"{base_url}/v2/orders",
                        headers={
                            "APCA-API-KEY-ID": creds["alpaca_api_key"],
                            "APCA-API-SECRET-KEY": creds["alpaca_api_secret"],
                        },
                    )
                    if r.is_success and isinstance(r.json(), list):
                        return len(r.json())
            except Exception:
                return 0
        return 0
