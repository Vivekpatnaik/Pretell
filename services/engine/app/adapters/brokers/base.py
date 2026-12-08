"""Broker adapter interface (Paper & Live brokers implement the same contract)."""

from abc import ABC, abstractmethod

from app.domain.models import ExecutionMode, Instrument, OrderRequest


class BrokerAdapter(ABC):
    adapter_name: str = "base"
    mode: ExecutionMode = ExecutionMode.PAPER

    @abstractmethod
    async def place_order(
        self, *, user_id: str, order: OrderRequest, instrument: Instrument, fill_price: float
    ) -> dict:
        """Dispatch an approved, risk-checked order."""

    @abstractmethod
    async def cancel_all_open_orders(self, *, user_id: str) -> int:
        """Emergency kill-switch cancellation hook."""
