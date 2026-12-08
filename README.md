# Pretell — Global AI Trading Terminal (₹0 Initial Budget)

Independent multi-asset trading intelligence terminal built with Next.js, TypeScript, Tailwind CSS, TradingView Lightweight Charts, FastAPI, Python, and Supabase Free.

## Safety Defaults
- **Paper Trading Default**: `DEFAULT_EXECUTION_MODE=paper`, `LIVE_TRADING_ENABLED=false`
- **Advisory-Only AI**: AI generates `TradeProposal` recommendations (`BUY` / `SELL` / `HOLD`) and never dispatches orders.
- **Mandatory Risk Engine**: Checks kill switch, position concentration, max order notional, daily loss, cash/position sufficiency, and explicit approval tokens for live mode.
- **Idempotency & Audit Trail**: Duplicate `idempotency_key` submissions replay safely; `audit_logs` is append-only.

## Quick Start (Local Development)

1. Copy `.env.example` to `.env` (for `services/engine`) and configure public vars in `apps/web/.env.local` if connecting Supabase Free.
2. Apply `supabase/migrations/0001_initial_schema.sql` to your Supabase Free project via the SQL Editor or `npx supabase db push`.
3. Start the FastAPI engine:
   ```powershell
   npm run dev:engine
   ```
4. Start the Next.js terminal in another shell:
   ```powershell
   npm run dev:web
   ```
5. Open `http://127.0.0.1:3000`.

## Verification
- Backend tests: `npm run test:engine`
- Frontend typecheck & build: `npm run typecheck:web` and `npm run build:web`
