-- ============================================================================
-- Pretell Global AI Trading Terminal - Initial Supabase / PostgreSQL Schema
-- ============================================================================
-- Safety defaults:
--   * Paper trading is enabled by default (paper_mode_only = true)
--   * Live trading is disabled by default (live_trading_unlocked = false)
--   * Row-Level Security (RLS) enforced on all user-owned tables
--   * audit_logs is append-only (no UPDATE / DELETE)
--   * orders enforces UNIQUE (user_id, idempotency_key)
-- ===========================================================================
create extension if not exists pgcrypto;

-- ----------------------------------------------------------------------------
-- Enums
-- ----------------------------------------------------------------------------
do $$ begin
    create type asset_class_enum as enum (
        'equity', 'etf', 'forex', 'crypto', 'future', 'option', 'bond'
    );
exception when duplicate_object then null; end $$;

do $$ begin
    create type analysis_horizon_enum as enum ('intraday', 'swing', 'long_term');
exception when duplicate_object then null; end $$;

do $$ begin
    create type trade_stance_enum as enum ('BUY', 'SELL', 'HOLD');
exception when duplicate_object then null; end $$;

do $$ begin
    create type order_side_enum as enum ('BUY', 'SELL');
exception when duplicate_object then null; end $$;

do $$ begin
    create type order_type_enum as enum ('MARKET', 'LIMIT', 'STOP', 'STOP_LIMIT');
exception when duplicate_object then null; end $$;

do $$ begin
    create type execution_mode_enum as enum ('paper', 'live');
exception when duplicate_object then null; end $$;

do $$ begin
    create type proposal_status_enum as enum (
        'draft', 'approved', 'rejected', 'expired', 'executed'
    );
exception when duplicate_object then null; end $$;

do $$ begin
    create type order_status_enum as enum (
        'pending_risk', 'rejected', 'submitted', 'filled', 'partially_filled', 'cancelled', 'failed'
    );
exception when duplicate_object then null; end $$;

-- ----------------------------------------------------------------------------
-- 1. Profiles
-- ----------------------------------------------------------------------------
create table if not exists public.profiles (
    id uuid primary key references auth.users(id) on delete cascade,
    display_name text,
    base_currency text not null default 'INR' check (base_currency in ('INR', 'USD', 'EUR', 'GBP')),
    created_at timestamptz not null default now(),
    updated_at timestamptz not null default now()
);

alter table public.profiles enable row level security;

drop policy if exists "profiles_select_own" on public.profiles;
create policy "profiles_select_own" on public.profiles
    for select to authenticated using ((select auth.uid()) = id);
drop policy if exists "profiles_insert_own" on public.profiles;
create policy "profiles_insert_own" on public.profiles
    for insert to authenticated with check ((select auth.uid()) = id);
drop policy if exists "profiles_update_own" on public.profiles;
create policy "profiles_update_own" on public.profiles
    for update to authenticated using ((select auth.uid()) = id) with check ((select auth.uid()) = id);

grant select, insert, update on public.profiles to authenticated;

-- ----------------------------------------------------------------------------
-- 2. Trading Controls (Kill Switch, Risk Limits, Paper/Live Mode Guard)
-- ----------------------------------------------------------------------------
create table if not exists public.trading_controls (
    user_id uuid primary key references auth.users(id) on delete cascade,
    paper_mode_only boolean not null default true,
    live_trading_unlocked boolean not null default false,
    kill_switch_active boolean not null default false,
    kill_switch_reason text,
    max_position_pct numeric(6, 2) not null default 10.00 check (max_position_pct > 0 and max_position_pct <= 100),
    max_daily_loss_pct numeric(6, 2) not null default 3.00 check (max_daily_loss_pct > 0 and max_daily_loss_pct <= 100),
    max_open_orders integer not null default 20 check (max_open_orders > 0 and max_open_orders <= 500),
    max_order_notional numeric(18, 2) not null default 100000.00 check (max_order_notional > 0),
    updated_at timestamptz not null default now()
);

alter table public.trading_controls enable row level security;

drop policy if exists "controls_select_own" on public.trading_controls;
create policy "controls_select_own" on public.trading_controls
    for select to authenticated using ((select auth.uid()) = user_id);
drop policy if exists "controls_insert_own" on public.trading_controls;
create policy "controls_insert_own" on public.trading_controls
    for insert to authenticated with check ((select auth.uid()) = user_id);
drop policy if exists "controls_update_own" on public.trading_controls;
create policy "controls_update_own" on public.trading_controls
    for update to authenticated using ((select auth.uid()) = user_id) with check ((select auth.uid()) = user_id);

-- ----------------------------------------------------------------------------
-- 3. Instruments (Global Multi-Asset Catalog - Read-Only for Authenticated Users)
-- ----------------------------------------------------------------------------
create table if not exists public.instruments (
    id uuid primary key default gen_random_uuid(),
    canonical_symbol text not null unique,
    name text not null,
    asset_class asset_class_enum not null,
    exchange text not null,
    currency text not null default 'USD',
    lot_size numeric(18, 6) not null default 1 check (lot_size > 0),
    tick_size numeric(18, 8) not null default 0.01 check (tick_size > 0),
    metadata jsonb not null default '{}'::jsonb,
    is_active boolean not null default true,
    created_at timestamptz not null default now()
);

create index if not exists idx_instruments_asset_class on public.instruments(asset_class);
create index if not exists idx_instruments_exchange on public.instruments(exchange);

alter table public.instruments enable row level security;

drop policy if exists "instruments_read_authenticated" on public.instruments;
create policy "instruments_read_authenticated" on public.instruments
    for select to authenticated using (true);

-- ----------------------------------------------------------------------------
-- 4. Watchlists
-- ----------------------------------------------------------------------------
create table if not exists public.watchlists (
    id uuid primary key default gen_random_uuid(),
    user_id uuid not null references auth.users(id) on delete cascade,
    name text not null,
    created_at timestamptz not null default now()
);

alter table public.watchlists enable row level security;
drop policy if exists "watchlists_own_all" on public.watchlists;
create policy "watchlists_own_all" on public.watchlists
    for all to authenticated using ((select auth.uid()) = user_id) with check ((select auth.uid()) = user_id);

create table if not exists public.watchlist_items (
    id uuid primary key default gen_random_uuid(),
    watchlist_id uuid not null references public.watchlists(id) on delete cascade,
    user_id uuid not null references auth.users(id) on delete cascade,
    instrument_id uuid not null references public.instruments(id) on delete cascade,
    created_at timestamptz not null default now(),
    unique (watchlist_id, instrument_id)
);

alter table public.watchlist_items enable row level security;
drop policy if exists "watchlist_items_own_all" on public.watchlist_items;
create policy "watchlist_items_own_all" on public.watchlist_items
    for all to authenticated using ((select auth.uid()) = user_id) with check ((select auth.uid()) = user_id);

-- ----------------------------------------------------------------------------
-- 5. AI Analyses (Advisory Only)
-- ----------------------------------------------------------------------------
create table if not exists public.ai_analyses (
    id uuid primary key default gen_random_uuid(),
    user_id uuid not null references auth.users(id) on delete cascade,
    instrument_id uuid not null references public.instruments(id) on delete cascade,
    horizon analysis_horizon_enum not null,
    stance trade_stance_enum not null,
    confidence numeric(4, 3) check (confidence >= 0 and confidence <= 1),
    indicators_snapshot jsonb not null default '{}'::jsonb,
    fundamentals_snapshot jsonb not null default '{}'::jsonb,
    news_summary jsonb not null default '{}'::jsonb,
    rationale_md text not null,
    model_provider text not null,
    data_as_of timestamptz,
    created_at timestamptz not null default now()
);

create index if not exists idx_ai_analyses_user_created on public.ai_analyses(user_id, created_at desc);

alter table public.ai_analyses enable row level security;
drop policy if exists "ai_analyses_own_all" on public.ai_analyses;
create policy "ai_analyses_own_all" on public.ai_analyses
    for all to authenticated using ((select auth.uid()) = user_id) with check ((select auth.uid()) = user_id);

-- ----------------------------------------------------------------------------
-- 6. Trade Proposals (Approval-Gated)
-- ----------------------------------------------------------------------------
create table if not exists public.trade_proposals (
    id uuid primary key default gen_random_uuid(),
    user_id uuid not null references auth.users(id) on delete cascade,
    analysis_id uuid references public.ai_analyses(id) on delete set null,
    instrument_id uuid not null references public.instruments(id) on delete cascade,
    side order_side_enum not null,
    order_type order_type_enum not null default 'LIMIT',
    quantity numeric(18, 6) not null check (quantity > 0),
    limit_price numeric(18, 6) check (limit_price is null or limit_price > 0),
    stop_loss numeric(18, 6) check (stop_loss is null or stop_loss > 0),
    take_profit numeric(18, 6) check (take_profit is null or take_profit > 0),
    status proposal_status_enum not null default 'draft',
    approval_hash text,
    approved_at timestamptz,
    expires_at timestamptz,
    created_at timestamptz not null default now()
);

create index if not exists idx_proposals_user_status on public.trade_proposals(user_id, status);

alter table public.trade_proposals enable row level security;
drop policy if exists "trade_proposals_own_all" on public.trade_proposals;
create policy "trade_proposals_own_all" on public.trade_proposals
    for all to authenticated using ((select auth.uid()) = user_id) with check ((select auth.uid()) = user_id);

-- ----------------------------------------------------------------------------
-- 7. Orders (Mandatory Risk Check + Idempotency Key)
-- ----------------------------------------------------------------------------
create table if not exists public.orders (
    id uuid primary key default gen_random_uuid(),
    user_id uuid not null references auth.users(id) on delete cascade,
    proposal_id uuid references public.trade_proposals(id) on delete set null,
    instrument_id uuid not null references public.instruments(id) on delete cascade,
    mode execution_mode_enum not null default 'paper',
    broker_adapter text not null default 'paper',
    side order_side_enum not null,
    order_type order_type_enum not null,
    quantity numeric(18, 6) not null check (quantity > 0),
    limit_price numeric(18, 6),
    filled_quantity numeric(18, 6) not null default 0,
    avg_fill_price numeric(18, 6),
    status order_status_enum not null default 'pending_risk',
    idempotency_key text not null,
    risk_check_result jsonb not null default '{}'::jsonb,
    external_order_id text,
    created_at timestamptz not null default now(),
    updated_at timestamptz not null default now(),
    unique (user_id, idempotency_key)
);

create index if not exists idx_orders_user_created on public.orders(user_id, created_at desc);

alter table public.orders enable row level security;
drop policy if exists "orders_own_all" on public.orders;
create policy "orders_own_all" on public.orders
    for all to authenticated using ((select auth.uid()) = user_id) with check ((select auth.uid()) = user_id);

-- ----------------------------------------------------------------------------
-- 8. Paper Accounts & Positions
-- ----------------------------------------------------------------------------
create table if not exists public.paper_accounts (
    user_id uuid primary key references auth.users(id) on delete cascade,
    currency text not null default 'INR',
    initial_cash numeric(18, 2) not null default 1000000.00 check (initial_cash >= 0),
    cash_balance numeric(18, 2) not null default 1000000.00 check (cash_balance >= 0),
    realized_pnl numeric(18, 2) not null default 0.00,
    updated_at timestamptz not null default now()
);

alter table public.paper_accounts enable row level security;
drop policy if exists "paper_accounts_own_all" on public.paper_accounts;
create policy "paper_accounts_own_all" on public.paper_accounts
    for all to authenticated using ((select auth.uid()) = user_id) with check ((select auth.uid()) = user_id);

create table if not exists public.positions (
    id uuid primary key default gen_random_uuid(),
    user_id uuid not null references auth.users(id) on delete cascade,
    instrument_id uuid not null references public.instruments(id) on delete cascade,
    mode execution_mode_enum not null default 'paper',
    quantity numeric(18, 6) not null default 0,
    avg_entry_price numeric(18, 6) not null default 0,
    realized_pnl numeric(18, 2) not null default 0,
    updated_at timestamptz not null default now(),
    unique (user_id, instrument_id, mode)
);

alter table public.positions enable row level security;
drop policy if exists "positions_own_all" on public.positions;
create policy "positions_own_all" on public.positions
    for all to authenticated using ((select auth.uid()) = user_id) with check ((select auth.uid()) = user_id);

-- ----------------------------------------------------------------------------
-- 9. Backtest Runs
-- ----------------------------------------------------------------------------
create table if not exists public.backtest_runs (
    id uuid primary key default gen_random_uuid(),
    user_id uuid not null references auth.users(id) on delete cascade,
    strategy_name text not null,
    params jsonb not null default '{}'::jsonb,
    canonical_symbol text not null,
    timeframe text not null,
    start_date date not null,
    end_date date not null,
    metrics jsonb not null default '{}'::jsonb,
    equity_curve jsonb not null default '[]'::jsonb,
    created_at timestamptz not null default now()
);

alter table public.backtest_runs enable row level security;
drop policy if exists "backtest_runs_own_all" on public.backtest_runs;
create policy "backtest_runs_own_all" on public.backtest_runs
    for all to authenticated using ((select auth.uid()) = user_id) with check ((select auth.uid()) = user_id);

-- ----------------------------------------------------------------------------
-- 10. Immutable Audit Logs (Append-Only)
-- ----------------------------------------------------------------------------
create table if not exists public.audit_logs (
    id uuid primary key default gen_random_uuid(),
    user_id uuid not null references auth.users(id) on delete cascade,
    event_type text not null,
    severity text not null default 'info' check (severity in ('info', 'warning', 'critical')),
    entity_type text not null,
    entity_id text,
    payload jsonb not null default '{}'::jsonb,
    created_at timestamptz not null default now()
);

create index if not exists idx_audit_logs_user_created on public.audit_logs(user_id, created_at desc);

alter table public.audit_logs enable row level security;

drop policy if exists "audit_logs_select_own" on public.audit_logs;
create policy "audit_logs_select_own" on public.audit_logs
    for select to authenticated using ((select auth.uid()) = user_id);

drop policy if exists "audit_logs_insert_own" on public.audit_logs;
create policy "audit_logs_insert_own" on public.audit_logs
    for insert to authenticated with check ((select auth.uid()) = user_id);

-- Prevent updates and deletes on audit_logs even from application roles
create or replace function public.prevent_audit_mutation()
returns trigger
language plpgsql
set search_path = ''
as $$
begin
    raise exception 'audit_logs is append-only and cannot be modified or deleted';
end;
$$;

drop trigger if exists trg_audit_logs_immutable on public.audit_logs;
create trigger trg_audit_logs_immutable
    before update or delete on public.audit_logs
    for each row execute function public.prevent_audit_mutation();

-- ----------------------------------------------------------------------------
-- Bootstrap defaults on new user signup
-- ----------------------------------------------------------------------------
create or replace function public.handle_new_user()
returns trigger
language plpgsql
security definer
set search_path = public
as $$
begin
    insert into public.profiles (id, display_name)
    values (new.id, coalesce(nullif(trim(new.raw_user_meta_data ->> 'display_name'), ''), new.email))
    on conflict (id) do nothing;

    insert into public.trading_controls (user_id, paper_mode_only, live_trading_unlocked, kill_switch_active)
    values (new.id, true, false, false)
    on conflict (user_id) do nothing;

    insert into public.paper_accounts (user_id, currency, initial_cash, cash_balance)
    values (new.id, 'INR', 1000000.00, 1000000.00)
    on conflict (user_id) do nothing;

    return new;
end;
$$;

drop trigger if exists on_auth_user_created on auth.users;
create trigger on_auth_user_created
    after insert on auth.users
    for each row execute function public.handle_new_user();
