"""Market data provider adapter contracts and TTL cache."""

from abc import ABC, abstractmethod
from threading import Lock
import time
from typing import Generic, TypeVar

from app.domain.models import Instrument, MarketSeriesResponse, QuoteResponse

T = TypeVar("T")


class TTLCache(Generic[T]):
    """Simple thread-safe in-memory TTL cache to protect free-tier API quotas."""

    def __init__(self, ttl_seconds: int = 60, max_entries: int = 512) -> None:
        self._ttl = ttl_seconds
        self._max_entries = max_entries
        self._store: dict[str, tuple[float, T]] = {}
        self._lock = Lock()

    def get(self, key: str) -> T | None:
        now = time.monotonic()
        with self._lock:
            entry = self._store.get(key)
            if entry is None:
                return None
            expires_at, value = entry
            if now >= expires_at:
                del self._store[key]
                return None
            return value

    def set(self, key: str, value: T) -> None:
        now = time.monotonic()
        with self._lock:
            if len(self._store) >= self._max_entries:
                # Evict oldest entry
                oldest_key = min(self._store, key=lambda k: self._store[k][0])
                del self._store[oldest_key]
            self._store[key] = (now + self._ttl, value)


class MarketDataAdapter(ABC):
    """Abstract base class for market data providers."""

    provider_name: str = "base"

    @abstractmethod
    def supports(self, instrument: Instrument) -> bool:
        """Return True if this adapter can serve the given canonical instrument."""

    @abstractmethod
    async def fetch_quote(self, instrument: Instrument) -> QuoteResponse:
        """Fetch latest quote. Must never fabricate prices on failure."""

    @abstractmethod
    async def fetch_ohlcv(
        self, instrument: Instrument, timeframe: str = "1d", limit: int = 180
    ) -> MarketSeriesResponse:
        """Fetch historical OHLCV bars. Must never fabricate bars on failure."""
