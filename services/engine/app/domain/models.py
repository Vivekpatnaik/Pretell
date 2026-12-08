"""Canonical multi-asset, market data, AI proposal, risk, and execution models."""

from datetime import datetime, timezone
from enum import Enum
from typing import Any, Literal
from uuid import uuid4

from pydantic import BaseModel, Field


class AssetClass(str, Enum):
    EQUITY = "equity"
    ETF = "etf"
    FOREX = "forex"
    CRYPTO = "crypto"
    FUTURE = "future"
    OPTION = "option"
    BOND = "bond"


class DataStatus(str, Enum):
    OK = "ok"
    DELAYED = "delayed"
    RATE_LIMITED = "rate_limited"
    UNAVAILABLE = "unavailable"
    UNSUPPORTED = "unsupported"


class ExecutionMode(str, Enum):
    PAPER = "paper"
    LIVE = "live"


class AnalysisHorizon(str, Enum):
    INTRADAY = "intraday"
    SWING = "swing"
    LONG_TERM = "long_term"


class TradeStance(str, Enum):
    BUY = "BUY"
    SELL = "SELL"
    HOLD = "HOLD"


class OrderSide(str, Enum):
    BUY = "BUY"
    SELL = "SELL"


class OrderType(str, Enum):
    MARKET = "MARKET"
    LIMIT = "LIMIT"
    STOP = "STOP"
    STOP_LIMIT = "STOP_LIMIT"


class Instrument(BaseModel):
    canonical_symbol: str
    name: str
    asset_class: AssetClass
    exchange: str
    currency: str = "USD"
    lot_size: float = Field(default=1.0, gt=0)
    tick_size: float = Field(default=0.01, gt=0)
    provider_symbols: dict[str, str] = Field(default_factory=dict)
    metadata: dict[str, Any] = Field(default_factory=dict)


class OHLCVBar(BaseModel):
    time: int  # Unix timestamp in seconds (TradingView Lightweight Charts format)
    open: float
    high: float
    low: float
    close: float
    volume: float = 0.0


class MarketSeriesResponse(BaseModel):
    canonical_symbol: str
    timeframe: str
    source: str
    status: DataStatus
    is_delayed: bool = True
    delay_note: str = ""
    as_of: datetime = Field(default_factory=lambda: datetime.now(timezone.utc))
    bars: list[OHLCVBar] = Field(default_factory=list)
    error_detail: str | None = None


class QuoteResponse(BaseModel):
    canonical_symbol: str
    asset_class: AssetClass
    currency: str
    source: str
    status: DataStatus
    is_delayed: bool = True
    price: float | None = None
    open_price: float | None = None
    day_high: float | None = None
    day_low: float | None = None
    prev_close: float | None = None
    change_pct: float | None = None
    volume: float | None = None
    as_of: datetime | None = None
    error_detail: str | None = None


class TradingControls(BaseModel):
    user_id: str
    paper_mode_only: bool = True
    live_trading_unlocked: bool = False
    kill_switch_active: bool = False
    kill_switch_reason: str | None = None
    max_position_pct: float = Field(default=10.0, gt=0, le=100)
    max_daily_loss_pct: float = Field(default=3.0, gt=0, le=100)
    max_open_orders: int = Field(default=20, gt=0, le=500)
    max_order_notional: float = Field(default=100_000.0, gt=0)


class TradeProposal(BaseModel):
    id: str = Field(default_factory=lambda: str(uuid4()))
    user_id: str
    canonical_symbol: str
    horizon: AnalysisHorizon
    stance: TradeStance
    confidence: float = Field(ge=0.0, le=1.0)
    suggested_side: OrderSide | None = None
    suggested_order_type: OrderType = OrderType.LIMIT
    suggested_quantity: float | None = Field(default=None, gt=0)
    suggested_limit_price: float | None = Field(default=None, gt=0)
    stop_loss: float | None = Field(default=None, gt=0)
    take_profit: float | None = Field(default=None, gt=0)
    rationale_md: str
    advisory_only: Literal[True] = True
    created_at: datetime = Field(default_factory=lambda: datetime.now(timezone.utc))


class OrderRequest(BaseModel):
    canonical_symbol: str
    mode: ExecutionMode = ExecutionMode.PAPER
    side: OrderSide
    order_type: OrderType = OrderType.MARKET
    quantity: float = Field(gt=0)
    limit_price: float | None = Field(default=None, gt=0)
    reference_price: float | None = Field(default=None, gt=0)
    stop_loss: float | None = Field(default=None, gt=0)
    take_profit: float | None = Field(default=None, gt=0)
    idempotency_key: str = Field(min_length=8, max_length=128)
    proposal_id: str | None = None
    approval_token: str | None = None


class RiskCheckResult(BaseModel):
    passed: bool
    reasons: list[str] = Field(default_factory=list)
    checked_at: datetime = Field(default_factory=lambda: datetime.now(timezone.utc))


class AuditEvent(BaseModel):
    id: str = Field(default_factory=lambda: str(uuid4()))
    user_id: str
    event_type: str
    severity: Literal["info", "warning", "critical"] = "info"
    entity_type: str
    entity_id: str | None = None
    payload: dict[str, Any] = Field(default_factory=dict)
    created_at: datetime = Field(default_factory=lambda: datetime.now(timezone.utc))
