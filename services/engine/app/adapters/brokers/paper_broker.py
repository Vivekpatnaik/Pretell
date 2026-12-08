"""Paper trading broker simulator with live limit-order & SL/TP bracket execution."""

from datetime import datetime, timezone
from threading import Lock
from uuid import uuid4

from pydantic import BaseModel, Field

from app.adapters.brokers.base import BrokerAdapter
from app.domain.models import ExecutionMode, Instrument, OrderRequest, OrderSide, OrderType


class PaperPosition(BaseModel):
    canonical_symbol: str
    quantity: float = 0.0
    avg_entry_price: float = 0.0
    realized_pnl: float = 0.0
    stop_loss: float | None = None
    take_profit: float | None = None


class PaperAccountState(BaseModel):
    user_id: str
    currency: str = "INR"
    initial_cash: float = 1_000_000.0
    cash_balance: float = 1_000_000.0
    realized_pnl: float = 0.0
    positions: dict[str, PaperPosition] = Field(default_factory=dict)


class PaperBrokerAdapter(BrokerAdapter):
    adapter_name = "paper_simulator"
    mode = ExecutionMode.PAPER

    def __init__(self) -> None:
        self._accounts: dict[str, PaperAccountState] = {}
        self._open_orders: dict[str, list[dict]] = {}
        self._lock = Lock()

    def get_account(self, user_id: str) -> PaperAccountState:
        with self._lock:
            if user_id not in self._accounts:
                self._accounts[user_id] = PaperAccountState(user_id=user_id)
            return self._accounts[user_id].model_copy(deep=True)

    def load_accounts(self, accounts_dict: dict[str, dict]) -> None:
        with self._lock:
            for uid, raw in accounts_dict.items():
                self._accounts[uid] = PaperAccountState.model_validate(raw)

    def dump_accounts(self) -> dict[str, dict]:
        with self._lock:
            return {uid: acct.model_dump(mode="json") for uid, acct in self._accounts.items()}

    def reset_account(self, user_id: str) -> PaperAccountState:
        with self._lock:
            self._accounts[user_id] = PaperAccountState(user_id=user_id)
            self._open_orders[user_id] = []
            return self._accounts[user_id].model_copy(deep=True)

    def _apply_fill_locked(
        self,
        acct: PaperAccountState,
        symbol: str,
        side: OrderSide,
        quantity: float,
        fill_price: float,
        stop_loss: float | None = None,
        take_profit: float | None = None,
    ) -> float:
        pos = acct.positions.setdefault(symbol, PaperPosition(canonical_symbol=symbol))
        notional = quantity * fill_price
        trade_pnl = 0.0
        if side == OrderSide.BUY:
            acct.cash_balance = round(acct.cash_balance - notional, 4)
            new_qty = pos.quantity + quantity
            if new_qty > 0:
                pos.avg_entry_price = round(
                    ((pos.quantity * pos.avg_entry_price) + notional) / new_qty, 6
                )
            pos.quantity = round(new_qty, 6)
            if stop_loss is not None:
                pos.stop_loss = stop_loss
            if take_profit is not None:
                pos.take_profit = take_profit
        else:
            sell_qty = min(quantity, pos.quantity) if pos.quantity > 0 else quantity
            trade_pnl = (fill_price - pos.avg_entry_price) * sell_qty
            acct.cash_balance = round(acct.cash_balance + sell_qty * fill_price, 4)
            pos.realized_pnl = round(pos.realized_pnl + trade_pnl, 4)
            acct.realized_pnl = round(acct.realized_pnl + trade_pnl, 4)
            pos.quantity = round(max(0.0, pos.quantity - sell_qty), 6)
            if pos.quantity == 0.0:
                pos.avg_entry_price = 0.0
                pos.stop_loss = None
                pos.take_profit = None
        return round(trade_pnl, 4)

    async def place_order(
        self, *, user_id: str, order: OrderRequest, instrument: Instrument, fill_price: float
    ) -> dict:
        with self._lock:
            acct = self._accounts.setdefault(user_id, PaperAccountState(user_id=user_id))
            ext_id = f"PAPER-{uuid4().hex[:12].upper()}"
            now_iso = datetime.now(timezone.utc).isoformat()

            # Check whether a LIMIT order is immediately marketable vs resting open
            if order.order_type == OrderType.LIMIT and order.limit_price is not None:
                marketable = (
                    (order.side == OrderSide.BUY and order.limit_price >= fill_price)
                    or (order.side == OrderSide.SELL and order.limit_price <= fill_price)
                )
                if not marketable:
                    pending = {
                        "external_order_id": ext_id,
                        "canonical_symbol": instrument.canonical_symbol,
                        "side": order.side.value,
                        "order_type": order.order_type.value,
                        "quantity": order.quantity,
                        "limit_price": order.limit_price,
                        "stop_loss": order.stop_loss,
                        "take_profit": order.take_profit,
                        "status": "open",
                        "created_at": now_iso,
                    }
                    self._open_orders.setdefault(user_id, []).append(pending)
                    return {
                        "external_order_id": ext_id,
                        "status": "open",
                        "filled_quantity": 0.0,
                        "avg_fill_price": None,
                        "filled_at": None,
                    }
                # Price-improved immediate fill at live market price
                exec_price = fill_price
            else:
                exec_price = fill_price

            self._apply_fill_locked(
                acct=acct,
                symbol=instrument.canonical_symbol,
                side=order.side,
                quantity=order.quantity,
                fill_price=exec_price,
                stop_loss=order.stop_loss,
                take_profit=order.take_profit,
            )
            return {
                "external_order_id": ext_id,
                "status": "filled",
                "filled_quantity": order.quantity,
                "avg_fill_price": exec_price,
                "filled_at": now_iso,
            }

    def evaluate_live_price(self, *, user_id: str, symbol: str, live_price: float) -> list[dict]:
        """Trigger resting Limit orders and position SL/TP brackets if real live price reaches level."""
        if live_price <= 0:
            return []
        events: list[dict] = []
        now_iso = datetime.now(timezone.utc).isoformat()
        with self._lock:
            acct = self._accounts.get(user_id)
            if acct is None:
                return []

            # 1. Check resting open limit orders
            remaining: list[dict] = []
            for o in self._open_orders.get(user_id, []):
                if o["canonical_symbol"] != symbol or o["status"] != "open":
                    remaining.append(o)
                    continue
                side = OrderSide(o["side"])
                lim = float(o["limit_price"])
                triggered = (
                    (side == OrderSide.BUY and live_price <= lim)
                    or (side == OrderSide.SELL and live_price >= lim)
                )
                if triggered:
                    qty = float(o["quantity"])
                    if side == OrderSide.BUY and qty * live_price > acct.cash_balance:
                        remaining.append(o)
                        continue
                    pos = acct.positions.get(symbol)
                    if side == OrderSide.SELL and (not pos or qty > pos.quantity):
                        remaining.append(o)
                        continue
                    self._apply_fill_locked(
                        acct=acct,
                        symbol=symbol,
                        side=side,
                        quantity=qty,
                        fill_price=live_price,
                        stop_loss=o.get("stop_loss"),
                        take_profit=o.get("take_profit"),
                    )
                    events.append(
                        {
                            "event": "limit_filled",
                            "external_order_id": o["external_order_id"],
                            "canonical_symbol": symbol,
                            "side": side.value,
                            "quantity": qty,
                            "fill_price": live_price,
                            "filled_at": now_iso,
                        }
                    )
                else:
                    remaining.append(o)
            self._open_orders[user_id] = remaining

            # 2. Check open position Stop Loss / Take Profit brackets
            pos = acct.positions.get(symbol)
            if pos and pos.quantity > 0:
                hit_sl = pos.stop_loss is not None and live_price <= pos.stop_loss
                hit_tp = pos.take_profit is not None and live_price >= pos.take_profit
                if hit_sl or hit_tp:
                    qty = pos.quantity
                    pnl = self._apply_fill_locked(
                        acct=acct,
                        symbol=symbol,
                        side=OrderSide.SELL,
                        quantity=qty,
                        fill_price=live_price,
                    )
                    events.append(
                        {
                            "event": "stop_loss_triggered" if hit_sl else "take_profit_triggered",
                            "external_order_id": f"BRACKET-{uuid4().hex[:10].upper()}",
                            "canonical_symbol": symbol,
                            "side": "SELL",
                            "quantity": qty,
                            "fill_price": live_price,
                            "realized_pnl": pnl,
                            "filled_at": now_iso,
                        }
                    )
        return events

    def cancel_open_order(self, *, user_id: str, external_order_id: str) -> bool:
        with self._lock:
            orders = self._open_orders.get(user_id, [])
            for i, o in enumerate(orders):
                if o["external_order_id"] == external_order_id and o["status"] == "open":
                    orders.pop(i)
                    return True
            return False

    async def cancel_all_open_orders(self, *, user_id: str) -> int:
        with self._lock:
            orders = self._open_orders.get(user_id, [])
            count = len(orders)
            self._open_orders[user_id] = []
            return count
