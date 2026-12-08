# Pretell — Global AI Trading Terminal Architecture

## Core Principles
1. **₹0 Initial Infrastructure & Software Budget**: Open-source stack (Next.js, Tailwind CSS, shadcn/ui, TradingView Lightweight Charts, FastAPI, Python quant libraries, Supabase Free).
2. **Paper Trading by Default**: `DEFAULT_EXECUTION_MODE=paper`, `LIVE_TRADING_ENABLED=false` at server config level, and `paper_mode_only=true`, `live_trading_unlocked=false` in database `trading_controls`.
3. **AI Is Strictly Advisory**: AI generates `ai_analyses` and `trade_proposals` (`BUY` / `SELL` / `HOLD`). AI can never dispatch orders directly.
4. **Mandatory Risk Engine & Kill Switch**: Every order (paper or live) passes deterministic pre-trade checks (`RiskEngine`) and checks `kill_switch_active`.
5. **No Invented Market Data**: Adapters return explicit `is_delayed`, `source`, `as_of`, and `status` (`ok` | `delayed` | `rate_limited` | `unavailable`). Never fabricate live prices.
6. **Secret Isolation**: API keys, AI keys, Supabase service role keys, and broker credentials stay strictly in `services/engine` and are never exposed to `apps/web` client bundles.

## Supported Extensible Asset Classes
- `equity` (Indian NSE/BSE & International equities)
- `etf`
- `forex`
- `crypto`
- `future`
- `option`
- `bond`
