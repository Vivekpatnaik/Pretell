"""Mandatory deterministic pre-trade Risk Engine."""

from app.core.config import Settings
from app.domain.models import (
    ExecutionMode,
    Instrument,
    OrderRequest,
    OrderSide,
    OrderType,
    RiskCheckResult,
    TradingControls,
)


class RiskEngine:
    """Validates every order prior to Paper or Live broker dispatch."""

    @staticmethod
    def validate_order(
        *,
        order: OrderRequest,
        instrument: Instrument,
        controls: TradingControls,
        settings: Settings,
        account_equity: float,
        cash_balance: float,
        current_position_qty: float,
        daily_realized_pnl: float,
        open_orders_count: int,
        approval_valid: bool,
    ) -> RiskCheckResult:
        reasons: list[str] = []

        # 1. Kill switch always wins
        if controls.kill_switch_active:
            reasons.append(
                f"Kill switch is ACTIVE ({controls.kill_switch_reason or 'no reason provided'})."
            )

        # 2. Live execution hard locks + explicit human approval
        if order.mode == ExecutionMode.LIVE:
            if not settings.live_trading_enabled:
                reasons.append("Server LIVE_TRADING_ENABLED is false.")
            if controls.paper_mode_only:
                reasons.append("Account is locked to paper_mode_only=true.")
            if not controls.live_trading_unlocked:
                reasons.append("Account live_trading_unlocked is false.")
            if not order.approval_token or not approval_valid:
                reasons.append("Live orders require a valid explicit user approval_token.")

        # 3. Order price integrity
        if order.order_type in (OrderType.LIMIT, OrderType.STOP_LIMIT) and order.limit_price is None:
            reasons.append(f"{order.order_type.value} orders require limit_price.")

        effective_price = order.limit_price or order.reference_price
        if effective_price is None or effective_price <= 0:
            reasons.append("Missing valid market reference_price or limit_price (> 0).")
            return RiskCheckResult(passed=False, reasons=reasons)

        # 4. Lot size alignment check (with floating tolerance)
        lot_remainder = (order.quantity / instrument.lot_size) % 1.0
        if lot_remainder > 1e-6 and abs(lot_remainder - 1.0) > 1e-6:
            reasons.append(
                f"Quantity {order.quantity} must be a multiple of lot_size {instrument.lot_size}."
            )

        notional = order.quantity * effective_price

        # 5. Max order notional
        if notional > controls.max_order_notional:
            reasons.append(
                f"Order notional {notional:.2f} exceeds max_order_notional {controls.max_order_notional:.2f}."
            )

        # 6. Cash / Position sufficiency & concentration
        if order.side == OrderSide.BUY:
            if notional > cash_balance:
                reasons.append(
                    f"Insufficient cash balance ({cash_balance:.2f}) for notional {notional:.2f}."
                )
            if account_equity > 0:
                projected_qty = max(0.0, current_position_qty) + order.quantity
                projected_pct = (projected_qty * effective_price) / account_equity * 100.0
                if projected_pct > controls.max_position_pct:
                    reasons.append(
                        f"Projected position exposure {projected_pct:.2f}% exceeds max_position_pct {controls.max_position_pct:.2f}%."
                    )
        else:
            if order.quantity > current_position_qty:
                reasons.append(
                    f"Sell quantity {order.quantity} exceeds held position {current_position_qty}."
                )

        # 7. Max daily loss check
        if account_equity > 0 and daily_realized_pnl < 0:
            loss_pct = abs(daily_realized_pnl) / account_equity * 100.0
            if loss_pct >= controls.max_daily_loss_pct:
                reasons.append(
                    f"Daily realized loss {loss_pct:.2f}% hit max_daily_loss_pct {controls.max_daily_loss_pct:.2f}%."
                )

        # 8. Open order cap
        if open_orders_count >= controls.max_open_orders:
            reasons.append(
                f"Open orders ({open_orders_count}) reached max_open_orders ({controls.max_open_orders})."
            )

        return RiskCheckResult(passed=len(reasons) == 0, reasons=reasons)
