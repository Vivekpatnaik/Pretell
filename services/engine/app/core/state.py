"""Trading controls, approval token verification, and idempotent order ledger."""

import hashlib
import hmac
import json
import os
import secrets
import sys
from datetime import datetime, timedelta, timezone
from pathlib import Path
from threading import Lock
from uuid import uuid4

from app.adapters.brokers.live_broker import LiveBrokerAdapter
from app.adapters.brokers.paper_broker import PaperBrokerAdapter
from app.core.audit import audit_logger
from app.core.config import get_settings
from app.domain.models import (
    ExecutionMode,
    Instrument,
    OrderRequest,
    RiskCheckResult,
    TradingControls,
)
from app.engines.risk import RiskEngine


class TradingStateManager:
    def __init__(self, persist_path: Path | None = None) -> None:
        self._controls: dict[str, TradingControls] = {}
        self._orders_by_user: dict[str, list[dict]] = {}
        self._idempotency_index: dict[tuple[str, str], dict] = {}
        self._approval_tokens: dict[str, dict] = {}
        self._hmac_secret = secrets.token_bytes(32)
        self._lock = Lock()
        self._persist_path = persist_path
        self.paper_broker = PaperBrokerAdapter()
        self.live_broker = LiveBrokerAdapter()
        if self._persist_path is not None:
            self._load_state()

    def _load_state(self) -> None:
        if not self._persist_path or not self._persist_path.exists():
            return
        try:
            raw = json.loads(self._persist_path.read_text(encoding="utf-8"))
            for uid, ctrl in (raw.get("controls") or {}).items():
                self._controls[uid] = TradingControls.model_validate(ctrl)
            self._orders_by_user = raw.get("orders_by_user") or {}
            for uid, orders in self._orders_by_user.items():
                for rec in orders:
                    idk = rec.get("idempotency_key")
                    if idk:
                        self._idempotency_index[(uid, idk)] = rec
            self.paper_broker.load_accounts(raw.get("accounts") or {})
        except Exception:
            pass

    def _save_state(self) -> None:
        if not self._persist_path:
            return
        try:
            with self._lock:
                payload = {
                    "controls": {uid: c.model_dump(mode="json") for uid, c in self._controls.items()},
                    "orders_by_user": self._orders_by_user,
                    "accounts": self.paper_broker.dump_accounts(),
                }
            self._persist_path.parent.mkdir(parents=True, exist_ok=True)
            tmp_path = self._persist_path.with_suffix(".tmp")
            tmp_path.write_text(json.dumps(payload, indent=2), encoding="utf-8")
            os.replace(tmp_path, self._persist_path)
        except Exception:
            pass

    def get_controls(self, user_id: str) -> TradingControls:
        with self._lock:
            if user_id not in self._controls:
                self._controls[user_id] = TradingControls(user_id=user_id)
            return self._controls[user_id].model_copy()

    def update_controls(self, user_id: str, **updates) -> TradingControls:
        with self._lock:
            ctrl = self._controls.setdefault(user_id, TradingControls(user_id=user_id))
            updated = ctrl.model_copy(update=updates)
            self._controls[user_id] = updated
        self._save_state()
        return updated.model_copy()

    async def set_kill_switch(self, user_id: str, active: bool, reason: str = "") -> TradingControls:
        updated = self.update_controls(
            user_id,
            kill_switch_active=active,
            kill_switch_reason=reason or ("Manual emergency stop" if active else None),
        )
        cancelled = 0
        if active:
            cancelled += await self.paper_broker.cancel_all_open_orders(user_id=user_id)
            cancelled += await self.live_broker.cancel_all_open_orders(user_id=user_id)
            with self._lock:
                for rec in self._orders_by_user.get(user_id, []):
                    if rec.get("status") == "open":
                        rec["status"] = "cancelled"
            self._save_state()

        audit_logger.log(
            user_id=user_id,
            event_type="KILL_SWITCH_ACTIVATED" if active else "KILL_SWITCH_CLEARED",
            severity="critical" if active else "warning",
            entity_type="trading_controls",
            entity_id=user_id,
            payload={"active": active, "reason": reason, "cancelled_orders": cancelled},
        )
        return updated

    def create_approval_token(self, user_id: str, order: OrderRequest) -> dict:
        nonce = uuid4().hex
        expires_at = datetime.now(timezone.utc) + timedelta(minutes=5)
        payload = f"{user_id}|{order.canonical_symbol}|{order.side.value}|{order.quantity}|{order.mode.value}|{nonce}"
        sig = hmac.new(self._hmac_secret, payload.encode(), hashlib.sha256).hexdigest()
        token = f"{nonce}.{sig}"
        with self._lock:
            self._approval_tokens[token] = {
                "user_id": user_id,
                "canonical_symbol": order.canonical_symbol,
                "side": order.side.value,
                "quantity": order.quantity,
                "mode": order.mode.value,
                "expires_at": expires_at,
                "used": False,
            }
        audit_logger.log(
            user_id=user_id,
            event_type="ORDER_APPROVAL_ISSUED",
            severity="info",
            entity_type="approval_token",
            entity_id=nonce,
            payload={"symbol": order.canonical_symbol, "mode": order.mode.value},
        )
        return {"approval_token": token, "expires_at": expires_at.isoformat()}

    def _consume_approval_token(self, user_id: str, order: OrderRequest) -> bool:
        token = order.approval_token
        if not token:
            return False
        with self._lock:
            rec = self._approval_tokens.get(token)
            if not rec or rec["used"]:
                return False
            if datetime.now(timezone.utc) > rec["expires_at"]:
                return False
            if (
                rec["user_id"] != user_id
                or rec["canonical_symbol"] != order.canonical_symbol
                or rec["side"] != order.side.value
                or abs(float(rec["quantity"]) - order.quantity) > 1e-9
                or rec["mode"] != order.mode.value
            ):
                return False
            rec["used"] = True
            return True

    async def submit_order(
        self, *, user_id: str, order: OrderRequest, instrument: Instrument
    ) -> dict:
        # 1. Idempotency check
        idem_key = (user_id, order.idempotency_key)
        with self._lock:
            existing = self._idempotency_index.get(idem_key)
            if existing is not None:
                return {**existing, "idempotent_replay": True}

        controls = self.get_controls(user_id)
        acct = self.paper_broker.get_account(user_id)
        pos = acct.positions.get(instrument.canonical_symbol)
        current_qty = pos.quantity if pos else 0.0
        eff_price = order.limit_price or order.reference_price or 0.0
        live_exec_ref = order.reference_price or eff_price

        # Estimate account equity cleanly using live/cost basis + cash
        holdings_val = sum(
            (live_exec_ref if p.canonical_symbol == instrument.canonical_symbol and live_exec_ref > 0 else p.avg_entry_price)
            * p.quantity
            for p in acct.positions.values()
        )
        account_equity = acct.cash_balance + holdings_val

        approval_ok = False
        settings = get_settings()
        effective_cash = acct.cash_balance
        effective_equity = account_equity
        effective_qty = current_qty
        effective_daily_pnl = acct.realized_pnl
        if order.mode == ExecutionMode.LIVE:
            approval_ok = self._consume_approval_token(user_id, order)
            effective_qty = 0.0
            effective_daily_pnl = 0.0
            if settings.live_trading_enabled and self.live_broker.is_configured():
                live_status = await self.live_broker.verify_and_status()
                live_held = await self.live_broker.get_symbol_holding_qty(instrument)
                if live_held is not None:
                    effective_qty = live_held
                if live_status.get("connected") and live_status.get("available_balance") is not None:
                    effective_cash = float(live_status["available_balance"])
                    effective_equity = effective_cash + max(0.0, effective_qty) * max(0.0, live_exec_ref)
                else:
                    effective_cash = 0.0
                    effective_equity = 0.0
            else:
                effective_cash = 0.0
                effective_equity = 0.0

        open_count = sum(
            1
            for o in self._orders_by_user.get(user_id, [])
            if o["status"] in ("open", "pending_risk", "submitted", "partially_filled")
        )

        risk_res: RiskCheckResult = RiskEngine.validate_order(
            order=order,
            instrument=instrument,
            controls=controls,
            settings=settings,
            account_equity=effective_equity,
            cash_balance=effective_cash,
            current_position_qty=effective_qty,
            daily_realized_pnl=effective_daily_pnl,
            open_orders_count=open_count,
            approval_valid=approval_ok,
        )

        order_id = str(uuid4())
        now_iso = datetime.now(timezone.utc).isoformat()

        if not risk_res.passed:
            rejected_record = {
                "id": order_id,
                "user_id": user_id,
                "canonical_symbol": instrument.canonical_symbol,
                "mode": order.mode.value,
                "side": order.side.value,
                "order_type": order.order_type.value,
                "quantity": order.quantity,
                "limit_price": order.limit_price,
                "status": "rejected",
                "idempotency_key": order.idempotency_key,
                "risk_check": risk_res.model_dump(mode="json"),
                "created_at": now_iso,
                "idempotent_replay": False,
            }
            with self._lock:
                self._orders_by_user.setdefault(user_id, []).append(rejected_record)
                self._idempotency_index[idem_key] = rejected_record
            audit_logger.log(
                user_id=user_id,
                event_type="ORDER_REJECTED_BY_RISK",
                severity="warning",
                entity_type="order",
                entity_id=order_id,
                payload={"symbol": instrument.canonical_symbol, "reasons": risk_res.reasons},
            )
            self._save_state()
            return rejected_record

        # 2. Dispatch to broker (Paper or Approval-Gated Live)
        adapter = self.paper_broker if order.mode == ExecutionMode.PAPER else self.live_broker
        try:
            exec_res = await adapter.place_order(
                user_id=user_id, order=order, instrument=instrument, fill_price=live_exec_ref
            )
            record = {
                "id": order_id,
                "user_id": user_id,
                "canonical_symbol": instrument.canonical_symbol,
                "mode": order.mode.value,
                "broker_adapter": adapter.adapter_name,
                "side": order.side.value,
                "order_type": order.order_type.value,
                "quantity": order.quantity,
                "limit_price": order.limit_price,
                "stop_loss": order.stop_loss,
                "take_profit": order.take_profit,
                "filled_quantity": exec_res["filled_quantity"],
                "avg_fill_price": exec_res["avg_fill_price"],
                "external_order_id": exec_res["external_order_id"],
                "status": exec_res["status"],
                "idempotency_key": order.idempotency_key,
                "risk_check": risk_res.model_dump(mode="json"),
                "created_at": now_iso,
                "idempotent_replay": False,
            }
            audit_logger.log(
                user_id=user_id,
                event_type="ORDER_EXECUTED" if exec_res["status"] == "filled" else "LIMIT_ORDER_OPEN",
                severity="info",
                entity_type="order",
                entity_id=order_id,
                payload={
                    "symbol": instrument.canonical_symbol,
                    "mode": order.mode.value,
                    "side": order.side.value,
                    "qty": order.quantity,
                    "price": exec_res["avg_fill_price"] or order.limit_price,
                },
            )
        except Exception as exc:
            record = {
                "id": order_id,
                "user_id": user_id,
                "canonical_symbol": instrument.canonical_symbol,
                "mode": order.mode.value,
                "broker_adapter": adapter.adapter_name,
                "side": order.side.value,
                "order_type": order.order_type.value,
                "quantity": order.quantity,
                "status": "failed",
                "error_detail": str(exc),
                "idempotency_key": order.idempotency_key,
                "risk_check": risk_res.model_dump(mode="json"),
                "created_at": now_iso,
                "idempotent_replay": False,
            }
            audit_logger.log(
                user_id=user_id,
                event_type="ORDER_DISPATCH_FAILED",
                severity="critical",
                entity_type="order",
                entity_id=order_id,
                payload={"error": str(exc)},
            )

        with self._lock:
            self._orders_by_user.setdefault(user_id, []).append(record)
            self._idempotency_index[idem_key] = record
        self._save_state()
        return record

    def process_live_price_tick(self, *, user_id: str, symbol: str, live_price: float) -> list[dict]:
        events = self.paper_broker.evaluate_live_price(
            user_id=user_id, symbol=symbol, live_price=live_price
        )
        if not events:
            return []
        with self._lock:
            user_orders = self._orders_by_user.get(user_id, [])
            for ev in events:
                if ev["event"] == "limit_filled":
                    for rec in user_orders:
                        if rec.get("external_order_id") == ev["external_order_id"]:
                            rec["status"] = "filled"
                            rec["filled_quantity"] = ev["quantity"]
                            rec["avg_fill_price"] = ev["fill_price"]
                            break
                elif ev["event"] in ("stop_loss_triggered", "take_profit_triggered"):
                    user_orders.append(
                        {
                            "id": str(uuid4()),
                            "user_id": user_id,
                            "canonical_symbol": symbol,
                            "mode": "paper",
                            "broker_adapter": self.paper_broker.adapter_name,
                            "side": "SELL",
                            "order_type": "MARKET",
                            "quantity": ev["quantity"],
                            "filled_quantity": ev["quantity"],
                            "avg_fill_price": ev["fill_price"],
                            "external_order_id": ev["external_order_id"],
                            "status": "filled",
                            "idempotency_key": f"bracket-{ev['external_order_id']}",
                            "risk_check": {"passed": True, "reasons": [ev["event"]]},
                            "created_at": ev["filled_at"],
                            "idempotent_replay": False,
                        }
                    )
                audit_logger.log(
                    user_id=user_id,
                    event_type=ev["event"].upper(),
                    severity="info",
                    entity_type="order",
                    entity_id=ev["external_order_id"],
                    payload=ev,
                )
        self._save_state()
        return events

    def cancel_order(self, *, user_id: str, order_id: str) -> dict | None:
        target_rec = None
        with self._lock:
            for rec in self._orders_by_user.get(user_id, []):
                if rec.get("id") == order_id and rec.get("status") == "open":
                    ext_id = rec.get("external_order_id") or ""
                    self.paper_broker.cancel_open_order(user_id=user_id, external_order_id=ext_id)
                    rec["status"] = "cancelled"
                    target_rec = dict(rec)
                    break
        if target_rec:
            audit_logger.log(
                user_id=user_id,
                event_type="ORDER_CANCELLED",
                severity="info",
                entity_type="order",
                entity_id=order_id,
                payload={"symbol": target_rec.get("canonical_symbol")},
            )
            self._save_state()
        return target_rec

    def reset_paper_account(self, user_id: str) -> dict:
        acct = self.paper_broker.reset_account(user_id)
        with self._lock:
            self._orders_by_user[user_id] = []
            keys_to_del = [k for k in self._idempotency_index if k[0] == user_id]
            for k in keys_to_del:
                del self._idempotency_index[k]
        audit_logger.log(
            user_id=user_id,
            event_type="PAPER_ACCOUNT_RESET",
            severity="info",
            entity_type="paper_account",
            entity_id=user_id,
            payload={"initial_cash": acct.initial_cash},
        )
        self._save_state()
        return acct.model_dump()

    def list_orders(self, user_id: str) -> list[dict]:
        with self._lock:
            return list(reversed(self._orders_by_user.get(user_id, [])))


_IS_TEST = "pytest" in sys.modules or bool(os.environ.get("PYTEST_CURRENT_TEST"))
_DATA_DIR = os.environ.get("PRETELL_DATA_DIR", "").strip()
_DEFAULT_STATE_PATH = (
    (Path(_DATA_DIR) / ".paper_state.json")
    if _DATA_DIR
    else (Path(__file__).resolve().parents[2] / ".paper_state.json")
)
trading_state = TradingStateManager(
    persist_path=None if _IS_TEST else _DEFAULT_STATE_PATH
)
