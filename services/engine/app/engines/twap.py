"""TWAP (Time-Weighted Average Price) Order Slicer for Market-Impact Reduction."""

from __future__ import annotations

import math
from datetime import datetime, timedelta, timezone
from typing import Any

from app.domain.models import Instrument, OrderSide, OrderType


def build_twap_schedule(
    *,
    instrument: Instrument,
    side: OrderSide,
    order_type: OrderType,
    total_quantity: float,
    slices: int,
    duration_minutes: int,
    reference_price: float,
    limit_price: float | None = None,
) -> dict[str, Any]:
    """Split a parent order into lot-aligned TWAP child slices to lower slippage / market impact."""
    lot = max(float(instrument.lot_size or 1.0), 1e-6)
    total_lots = max(1, int(round(total_quantity / lot)))
    n_slices = max(2, min(int(slices), total_lots, 20))
    base_lots, rem_lots = divmod(total_lots, n_slices)

    now = datetime.now(timezone.utc)
    interval_min = round(float(duration_minutes) / max(1, n_slices - 1), 1)
    eff_px = float(limit_price or reference_price)

    schedule: list[dict[str, Any]] = []
    for idx in range(n_slices):
        slice_lots = base_lots + (1 if idx < rem_lots else 0)
        slice_qty = slice_lots * lot
        if abs(slice_qty - round(slice_qty)) < 1e-6:
            slice_qty = float(int(round(slice_qty)))
        else:
            slice_qty = round(slice_qty, 6)
        eta = now + timedelta(minutes=idx * interval_min)
        schedule.append(
            {
                "slice_index": idx + 1,
                "quantity": slice_qty,
                "estimated_notional": round(slice_qty * eff_px, 2),
                "scheduled_utc": eta.isoformat(),
                "offset_minutes": round(idx * interval_min, 1),
            }
        )

    # Heuristic slippage reduction estimate: sqrt scaling of child slice size vs single block
    est_impact_saving_bps = round(max(1.5, 4.5 * (1.0 - 1.0 / math.sqrt(n_slices)) * 3.0), 1)
    total_qty_snapped = sum(s["quantity"] for s in schedule)

    return {
        "canonical_symbol": instrument.canonical_symbol,
        "side": side.value,
        "order_type": order_type.value,
        "total_quantity": total_qty_snapped,
        "total_notional": round(total_qty_snapped * eff_px, 2),
        "slices_count": n_slices,
        "duration_minutes": duration_minutes,
        "interval_minutes": interval_min,
        "est_slippage_reduction_bps": est_impact_saving_bps,
        "schedule": schedule,
    }
