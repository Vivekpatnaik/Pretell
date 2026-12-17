"""AI and quantitative analysis router."""

import asyncio
from datetime import datetime, timezone
import time
from typing import Literal

from fastapi import APIRouter, HTTPException, Query
from pydantic import BaseModel, Field

from app.adapters.ai.advisory import generate_advisory_proposal
from app.adapters.market_data.router import market_data_router
from app.core.audit import audit_logger
from app.core.security import sanitize_user_id
from app.core.state import trading_state
from app.domain.catalog import get_instrument_by_symbol
from app.domain.market_hours import get_market_session_status, verified_now_utc
from app.domain.models import AnalysisHorizon, DataStatus
from app.engines.confidence import (
    build_pre_trade_checklist,
    compute_historical_signal_proof,
    compute_mtf_confluence,
    compute_short_term_pulse,
    evaluate_held_positions_advice,
    get_market_mood,
)
from app.engines.fundamentals import get_fundamentals
from app.engines.fx import get_live_fx_rates
from app.engines.guided_advisor import (
    ExperienceLevel,
    GoalChoice,
    HorizonChoice,
    RiskProfile,
    run_guided_two_agent_advisor,
)
from app.engines.indicators import compute_indicators
from app.engines.india_fno_master import (
    ensure_fno_master_loaded,
    get_contracts_for_underlying,
    get_fno_universe,
    infer_nse_strike_step,
    is_index_underlying,
    resolve_underlying_spot_symbol,
)
from app.engines.ml_predictor import sync_bars_with_live_quote, train_and_predict_10y
from app.engines.news import fetch_instrument_news
from app.engines.profit_edge import (
    build_trailing_exit_plan,
    evaluate_a_plus_setup,
    evaluate_session_edge,
)
from app.engines.options import (
    _FNO_UNDERLYINGS,
    compute_black_scholes_analysis,
    compute_spread_strategy,
    compute_strike_ladder_and_sweet_spot,
    fetch_india_vix,
    fetch_live_option_contract_quote,
    fetch_nse_option_chain_safe,
    get_sebi_expiry_context,
)
from app.engines.pairs import analyze_pair_live, scan_curated_pairs
from app.engines.scanner import ScanStrategy, scan_market_opportunities

router = APIRouter(prefix="/v1/analysis", tags=["analysis"])


class ProposeRequest(BaseModel):
    canonical_symbol: str
    horizon: AnalysisHorizon = AnalysisHorizon.SWING
    timeframe: str = "1d"
    user_id: str = "local-paper-user"
    sizing_mode: Literal["risk_budget", "half_kelly"] = "risk_budget"
    regime_gate: bool = False
    refresh: bool = False


class OptionsPricerRequest(BaseModel):
    canonical_symbol: str | None = None
    spot: float | None = Field(default=None, gt=0)
    strike: float = Field(gt=0)
    days_to_expiry: float = Field(default=14.0, gt=0, le=1825)
    volatility_pct: float | None = Field(default=None, gt=0, le=500)
    risk_free_rate_pct: float | None = Field(default=None, ge=0, le=50)
    dividend_yield_pct: float = Field(default=0.0, ge=0, le=30)
    option_type: Literal["CE", "PE", "CALL", "PUT"] = "CE"
    market_price: float | None = Field(default=None, ge=0)
    lot_size: float = Field(default=75.0, gt=0)


class SpreadStrategyRequest(BaseModel):
    underlying: str = "NIFTY"
    canonical_symbol: str | None = None
    spot: float | None = Field(default=None, gt=0)
    strike_step: float | None = Field(default=None, gt=0)
    days_to_expiry: float | None = Field(default=None, gt=0, le=365)
    volatility_pct: float | None = Field(default=None, gt=0, le=500)
    risk_free_rate_pct: float = Field(default=6.75, ge=0, le=50)
    dividend_yield_pct: float = Field(default=1.1, ge=0, le=30)
    lot_size: float | None = Field(default=None, gt=0)
    strategy_type: Literal["BULL_CALL_SPREAD", "BEAR_PUT_SPREAD", "STRADDLE_LONG", "IRON_CONDOR"] = (
        "BULL_CALL_SPREAD"
    )
    width_steps: int = Field(default=2, ge=1, le=10)


class GuidedAdvisorRequest(BaseModel):
    capital: float = Field(default=50_000.0, gt=0, le=100_000_000)
    capital_currency: str = Field(default="INR", min_length=3, max_length=6)
    use_paper_balance: bool = False
    market: str = Field(default="IN", min_length=2, max_length=12)
    horizon: HorizonChoice = "swing"
    risk_profile: RiskProfile = "balanced"
    goal: GoalChoice = "steady_growth"
    experience: ExperienceLevel = "beginner"
    user_id: str = "local-paper-user"


_INDICATOR_CACHE: dict[tuple, tuple[float, dict]] = {}
_INDICATOR_TTL_SECONDS = 15.0
_PROPOSE_CACHE: dict[tuple, tuple[float, dict]] = {}
_PROPOSE_TTL_SECONDS = 20.0


@router.get("/indicators/{canonical_symbol}")
async def get_indicators(
    canonical_symbol: str,
    timeframe: str = Query(default="1d", pattern="^(1m|5m|15m|1h|4h|1d|1wk)$"),
    limit: int = Query(default=180, ge=20, le=500),
    c4_ema_len: int = Query(default=200, ge=10, le=300),
    c4_st_period: int = Query(default=10, ge=3, le=50),
    c4_st_mult: float = Query(default=3.0, ge=0.5, le=10.0),
    c4_rsi_buy: float = Query(default=55.0, ge=40.0, le=85.0),
    c4_rsi_sell: float = Query(default=45.0, ge=15.0, le=60.0),
    regime_gate: bool = Query(default=False),
    refresh: bool = Query(default=False),
) -> dict:
    instrument = get_instrument_by_symbol(canonical_symbol)
    if instrument is None:
        raise HTTPException(status_code=404, detail=f"Unknown instrument: {canonical_symbol}")

    cache_key = (
        instrument.canonical_symbol,
        timeframe,
        limit,
        c4_ema_len,
        c4_st_period,
        c4_st_mult,
        c4_rsi_buy,
        c4_rsi_sell,
        regime_gate,
    )
    now = time.monotonic()
    if not refresh:
        cached = _INDICATOR_CACHE.get(cache_key)
        if cached and (now - cached[0]) < _INDICATOR_TTL_SECONDS:
            return cached[1]

    series = await market_data_router.get_ohlcv(
        instrument, timeframe=timeframe, limit=limit, force_refresh=refresh
    )
    if series.status not in (DataStatus.OK, DataStatus.DELAYED) or not series.bars:
        return {
            "canonical_symbol": instrument.canonical_symbol,
            "data_status": series.status.value,
            "error_detail": series.error_detail,
            "available": False,
            "snapshot": {},
            "overlays": {},
        }
    calc = await asyncio.to_thread(
        compute_indicators,
        series.bars,
        c4_ema_len=c4_ema_len,
        c4_st_period=c4_st_period,
        c4_st_mult=c4_st_mult,
        c4_rsi_buy=c4_rsi_buy,
        c4_rsi_sell=c4_rsi_sell,
        regime_gate=regime_gate,
    )
    payload = {
        "canonical_symbol": instrument.canonical_symbol,
        "timeframe": timeframe,
        "source": series.source,
        "is_delayed": series.is_delayed,
        **calc,
    }
    _INDICATOR_CACHE[cache_key] = (time.monotonic(), payload)
    return payload


@router.get("/fundamentals/{canonical_symbol}")
async def fundamentals(canonical_symbol: str) -> dict:
    instrument = get_instrument_by_symbol(canonical_symbol)
    if instrument is None:
        raise HTTPException(status_code=404, detail=f"Unknown instrument: {canonical_symbol}")
    return await get_fundamentals(instrument)


@router.get("/news/{canonical_symbol}")
async def news(canonical_symbol: str, limit: int = Query(default=8, ge=1, le=20)) -> dict:
    instrument = get_instrument_by_symbol(canonical_symbol)
    if instrument is None:
        raise HTTPException(status_code=404, detail=f"Unknown instrument: {canonical_symbol}")
    return await fetch_instrument_news(instrument, limit=limit)


@router.get("/market-mood")
async def market_mood(
    country: str = Query(default="IN", min_length=2, max_length=12),
    refresh: bool = Query(default=False),
) -> dict:
    return await get_market_mood(country, force_refresh=refresh)


@router.get("/short-term/{canonical_symbol}")
async def short_term_analysis(
    canonical_symbol: str,
    refresh: bool = Query(default=False),
) -> dict:
    """Real-time Short-Term (5m + 15m + 1h) Bullish vs Bearish analysis from live exchange bars."""
    instrument = get_instrument_by_symbol(canonical_symbol)
    if instrument is None:
        raise HTTPException(status_code=404, detail=f"Unknown instrument: {canonical_symbol}")
    return await compute_short_term_pulse(instrument, force_refresh=refresh)


@router.get("/portfolio-advisor")
async def portfolio_advisor(user_id: str = Query(default="local-paper-user")) -> dict:
    uid = sanitize_user_id(user_id)
    acct = trading_state.paper_broker.get_account(uid)
    positions_raw = []
    for p in acct.positions.values():
        if p.quantity <= 0:
            continue
        inst = get_instrument_by_symbol(p.canonical_symbol)
        cur_px = p.avg_entry_price
        if inst is not None:
            try:
                q = await market_data_router.get_quote(inst)
                if q.status in (DataStatus.OK, DataStatus.DELAYED) and q.price:
                    cur_px = q.price
            except Exception:
                pass
        pnl = (cur_px - p.avg_entry_price) * p.quantity
        pnl_pct = ((cur_px - p.avg_entry_price) / p.avg_entry_price * 100.0) if p.avg_entry_price > 0 else 0.0
        positions_raw.append(
            {
                **p.model_dump(),
                "current_price": cur_px,
                "unrealized_pnl": pnl,
                "unrealized_pnl_pct": pnl_pct,
            }
        )
    advice = await evaluate_held_positions_advice(positions_raw)
    return {
        "user_id": uid,
        "evaluated_count": len(advice),
        "positions": advice,
        "evaluated_at": verified_now_utc()[0].isoformat(),
    }


@router.get("/scan")
async def scan_market(
    country: str = Query(default="IN", min_length=2, max_length=12),
    strategy: ScanStrategy = Query(default="all"),
    limit: int = Query(default=14, ge=4, le=24),
    user_id: str = Query(default="local-paper-user"),
) -> dict:
    uid = sanitize_user_id(user_id)
    controls = trading_state.get_controls(uid)
    acct = trading_state.paper_broker.get_account(uid)
    holdings_val = sum(p.avg_entry_price * p.quantity for p in acct.positions.values())
    account_equity = max(acct.cash_balance + holdings_val, 1000.0)

    result = await scan_market_opportunities(
        country=country,
        strategy=strategy,
        account_equity=account_equity,
        controls=controls,
        max_symbols=limit,
        account_currency=acct.currency,
    )

    audit_logger.log(
        user_id=uid,
        event_type="AI_MARKET_SCAN_EXECUTED",
        entity_type="scanner",
        entity_id=country.upper(),
        payload={
            "country": country.upper(),
            "strategy": strategy,
            "opportunities_found": result.get("opportunities_found", 0),
        },
    )
    return {
        **result,
        "scanned_at": verified_now_utc()[0].isoformat(),
    }


@router.post("/propose")
async def propose_trade(req: ProposeRequest) -> dict:
    uid = sanitize_user_id(req.user_id)
    instrument = get_instrument_by_symbol(req.canonical_symbol)
    if instrument is None:
        raise HTTPException(status_code=404, detail=f"Unknown instrument: {req.canonical_symbol}")

    prop_key = (
        uid,
        instrument.canonical_symbol,
        req.horizon,
        req.timeframe,
        req.sizing_mode,
        req.regime_gate,
    )
    now_mono = time.monotonic()
    if not req.refresh:
        cached_prop = _PROPOSE_CACHE.get(prop_key)
        if cached_prop and (now_mono - cached_prop[0]) < _PROPOSE_TTL_SECONDS:
            return cached_prop[1]

    series, live_quote, long_series = await asyncio.gather(
        market_data_router.get_ohlcv(
            instrument, timeframe=req.timeframe, limit=180, force_refresh=req.refresh
        ),
        market_data_router.get_quote(instrument, force_refresh=req.refresh),
        market_data_router.get_long_ohlcv(
            instrument, period="10y", limit=2600, force_refresh=req.refresh
        ),
    )
    if series.status not in (DataStatus.OK, DataStatus.DELAYED) or not series.bars:
        raise HTTPException(
            status_code=503,
            detail=f"Cannot generate proposal without real market data: {series.error_detail or series.status.value}",
        )

    live_bars = sync_bars_with_live_quote(series.bars, live_quote)
    raw_ml_bars = long_series.bars if len(long_series.bars) >= 60 else live_bars
    ml_bars = sync_bars_with_live_quote(raw_ml_bars, live_quote)
    country_code = str((instrument.metadata or {}).get("country") or "IN")

    async def _safe_news() -> dict:
        try:
            return await asyncio.wait_for(fetch_instrument_news(instrument, limit=6), timeout=4.0)
        except Exception:
            return {"articles": [], "sentiment_score": 0.0, "sentiment_label": "Neutral"}

    ind, ml_pred, fund, news_data, fx_snapshot, mtf_conf, m_mood, short_term_pulse, hist_proof = await asyncio.gather(
        asyncio.to_thread(compute_indicators, live_bars, regime_gate=req.regime_gate),
        asyncio.to_thread(train_and_predict_10y, ml_bars, req.horizon),
        get_fundamentals(instrument),
        _safe_news(),
        get_live_fx_rates(),
        compute_mtf_confluence(instrument),
        get_market_mood(country_code, force_refresh=req.refresh),
        compute_short_term_pulse(instrument, force_refresh=req.refresh),
        asyncio.to_thread(compute_historical_signal_proof, ml_bars),
    )

    if isinstance(ml_pred, dict) and isinstance(short_term_pulse, dict):
        ml_pred["intraday"] = short_term_pulse.get("live_prediction")

    controls = trading_state.get_controls(uid)
    acct = trading_state.paper_broker.get_account(uid)
    pos = acct.positions.get(instrument.canonical_symbol)
    held_qty = pos.quantity if pos else 0.0
    last_close = ind.get("snapshot", {}).get("last_close") or 0.0
    holdings_val = sum(
        (last_close if p.canonical_symbol == instrument.canonical_symbol and last_close > 0 else p.avg_entry_price)
        * p.quantity
        for p in acct.positions.values()
    )
    account_equity = acct.cash_balance + holdings_val

    proposal, provider_used, verdict = await generate_advisory_proposal(
        user_id=uid,
        instrument=instrument,
        horizon=req.horizon,
        indicators_snapshot=ind.get("snapshot", {}),
        fundamentals_snapshot=fund,
        news_summary=news_data,
        scoreboard=ind.get("scoreboard", []),
        ml_prediction=ml_pred,
        account_equity=account_equity,
        cash_balance=acct.cash_balance,
        held_qty=held_qty,
        controls=controls,
        account_currency=acct.currency,
        fx_snapshot=fx_snapshot,
        sizing_mode=req.sizing_mode,
    )

    checklist = build_pre_trade_checklist(
        indicators_snapshot=ind.get("snapshot", {}),
        stance=proposal.stance.value,
        entry_price=proposal.suggested_limit_price or last_close,
        stop_loss=proposal.stop_loss,
        take_profit=proposal.take_profit,
        mtf_confluence=mtf_conf,
        market_mood=m_mood,
    )

    audit_logger.log(
        user_id=uid,
        event_type="AI_PROPOSAL_GENERATED",
        entity_type="trade_proposal",
        entity_id=proposal.id,
        payload={
            "symbol": instrument.canonical_symbol,
            "stance": proposal.stance.value,
            "verdict_label": verdict.get("verdict_label"),
            "confluence_score": verdict.get("confluence_score"),
            "ml_bars_trained": ml_pred.get("bars_trained", 0),
            "provider": provider_used,
            "advisory_only": True,
        },
    )

    snap_dict = ind.get("snapshot", {})
    entry_ref = proposal.suggested_limit_price or snap_dict.get("last_close")
    a_plus_setup = evaluate_a_plus_setup(
        stance=proposal.stance.value,
        entry_price=entry_ref,
        stop_loss=proposal.stop_loss,
        take_profit=proposal.take_profit,
        indicators_snapshot=snap_dict,
        mtf_confluence=mtf_conf,
        historical_proof=hist_proof,
    )
    trailing_exit_plan = build_trailing_exit_plan(
        stance=proposal.stance.value,
        entry_price=entry_ref,
        stop_loss=proposal.stop_loss,
        take_profit=proposal.take_profit,
        indicators_snapshot=snap_dict,
    )
    session_edge = evaluate_session_edge(instrument)

    propose_res = {
        "proposal": proposal.model_dump(),
        "verdict": {
            "label": verdict.get("verdict_label"),
            "confluence_score": verdict.get("confluence_score"),
            "bullish_count": verdict.get("bullish_count"),
            "bearish_count": verdict.get("bearish_count"),
            "neutral_count": verdict.get("neutral_count"),
        },
        "a_plus_setup": a_plus_setup,
        "trailing_exit_plan": trailing_exit_plan,
        "session_edge": session_edge,
        "ml_prediction": ml_pred,
        "action_plan": verdict.get("action_plan"),
        "mtf_confluence": mtf_conf,
        "short_term_pulse": short_term_pulse,
        "market_mood": m_mood,
        "pre_trade_checklist": checklist,
        "historical_proof": hist_proof,
        "model_provider": provider_used,
        "indicators_snapshot": ind.get("snapshot", {}),
        "interpretations": ind.get("interpretations", {}),
        "scoreboard": ind.get("scoreboard", []),
        "signals": ind.get("signals", []),
        "regime": ind.get("regime"),
        "data_source": series.source,
        "is_delayed": series.is_delayed,
        "analyzed_at": verified_now_utc()[0].isoformat(),
        "market_session": get_market_session_status(instrument),
    }
    _PROPOSE_CACHE[prop_key] = (time.monotonic(), propose_res)
    return propose_res


@router.post("/guided-advisor")
async def guided_two_agent_advisor(req: GuidedAdvisorRequest) -> dict:
    """Two-Agent Interactive Q&A Advisor: Agent 1 studies live market, Agent 2 sizes to user capital."""
    uid = sanitize_user_id(req.user_id)
    controls = trading_state.get_controls(uid)
    acct = trading_state.paper_broker.get_account(uid)

    capital = float(req.capital)
    capital_ccy = req.capital_currency
    if req.use_paper_balance:
        holdings_val = sum(p.avg_entry_price * p.quantity for p in acct.positions.values())
        capital = max(acct.cash_balance + holdings_val, 1000.0)
        capital_ccy = acct.currency

    result = await run_guided_two_agent_advisor(
        capital=capital,
        capital_currency=capital_ccy,
        market=req.market,
        horizon=req.horizon,
        risk_profile=req.risk_profile,
        goal=req.goal,
        experience=req.experience,
        controls=controls,
    )

    audit_logger.log(
        user_id=uid,
        event_type="AI_GUIDED_ADVISOR_RUN",
        entity_type="guided_advisor",
        entity_id=req.market.upper(),
        payload={
            "capital": capital,
            "capital_currency": capital_ccy,
            "market": req.market.upper(),
            "horizon": req.horizon,
            "risk_profile": req.risk_profile,
            "matched_count": result["agent_2_user_advisor"]["matched_count"],
        },
    )
    return result


@router.get("/pairs/scan")
async def scan_pairs(
    country: str = Query(default="IN", min_length=2, max_length=12),
    timeframe: str = Query(default="1d", pattern="^(15m|1h|4h|1d|1wk)$"),
    lookback: int = Query(default=120, ge=30, le=300),
    z_entry: float = Query(default=2.0, ge=1.0, le=4.0),
) -> dict:
    return await scan_curated_pairs(
        country=country,
        timeframe=timeframe,
        lookback=lookback,
        z_entry=z_entry,
    )


@router.get("/pairs/analyze")
async def analyze_pair(
    symbol_a: str = Query(...),
    symbol_b: str = Query(...),
    timeframe: str = Query(default="1d", pattern="^(15m|1h|4h|1d|1wk)$"),
    lookback: int = Query(default=120, ge=30, le=300),
    z_entry: float = Query(default=2.0, ge=1.0, le=4.0),
    z_exit: float = Query(default=0.5, ge=0.0, le=1.5),
    capital: float = Query(default=100_000.0, gt=0, le=100_000_000),
) -> dict:
    return await analyze_pair_live(
        symbol_a=symbol_a,
        symbol_b=symbol_b,
        timeframe=timeframe,
        lookback=lookback,
        z_entry=z_entry,
        z_exit=z_exit,
        pair_capital=capital,
    )


@router.post("/options/pricer")
async def options_black_scholes_pricer(req: OptionsPricerRequest) -> dict:
    spot = req.spot
    vol_pct = req.volatility_pct
    rate_pct = req.risk_free_rate_pct
    source_symbol = req.canonical_symbol
    currency = "INR"

    if req.canonical_symbol:
        inst = get_instrument_by_symbol(req.canonical_symbol)
        if inst is not None:
            currency = inst.currency
            if rate_pct is None:
                rate_pct = 6.75 if inst.currency == "INR" else 4.25
            if spot is None or vol_pct is None:
                q, s = await asyncio.gather(
                    market_data_router.get_quote(inst),
                    market_data_router.get_ohlcv(inst, timeframe="1d", limit=60),
                )
                if spot is None and q.status in (DataStatus.OK, DataStatus.DELAYED) and q.price:
                    spot = float(q.price)
                if s.status in (DataStatus.OK, DataStatus.DELAYED) and s.bars and len(s.bars) >= 20:
                    ind = compute_indicators(s.bars)
                    hv = (ind.get("snapshot") or {}).get("hv20")
                    if spot is None:
                        spot = (ind.get("snapshot") or {}).get("last_close")
                    if vol_pct is None and hv and float(hv) > 1.0:
                        vol_pct = float(hv)

    if spot is None or spot <= 0:
        raise HTTPException(status_code=400, detail="Provide spot price or a symbol with an available live quote.")
    if vol_pct is None or vol_pct <= 0:
        vol_pct = 18.0
    if rate_pct is None:
        rate_pct = 6.75

    res = compute_black_scholes_analysis(
        spot=spot,
        strike=req.strike,
        days_to_expiry=req.days_to_expiry,
        volatility_pct=vol_pct,
        risk_free_rate_pct=rate_pct,
        dividend_yield_pct=req.dividend_yield_pct,
        option_type=req.option_type,
        market_price=req.market_price,
        lot_size=req.lot_size,
    )
    res["canonical_symbol"] = source_symbol
    res["currency"] = currency
    return res


@router.get("/options/fno-universe")
async def india_fno_universe(
    exchange: Literal["ALL", "NSE", "BSE"] = Query(default="ALL"),
    query: str = Query(default="", max_length=40),
    asset_type: Literal["ALL", "INDEX", "EQUITY"] = Query(default="ALL"),
) -> dict:
    """List ALL NSE & BSE F&O indices and equities backed by live exchange masters."""
    return await get_fno_universe(exchange=exchange, query=query, asset_type=asset_type)


@router.get("/options/contract-quote/{canonical_symbol}")
async def get_option_contract_quote(canonical_symbol: str) -> dict:
    """Fetch live true LTP / Bid-Ask for any NSE (NFO:) or BSE (BFO:) option contract."""
    await ensure_fno_master_loaded()
    inst = get_instrument_by_symbol(canonical_symbol)
    if inst is None:
        raise HTTPException(status_code=404, detail=f"Unknown option contract: {canonical_symbol}")
    upstox_tok = trading_state.live_broker.get_upstox_access_token()
    quote = await fetch_live_option_contract_quote(inst, upstox_access_token=upstox_tok)
    return {
        "instrument": inst.model_dump(),
        "quote": quote.model_dump(mode="json"),
    }


@router.get("/options/india-desk")
async def india_fno_desk(
    underlying: str = Query(default="NIFTY"),
    exchange: Literal["NSE", "BSE"] | None = Query(default=None),
    expiry: str | None = Query(default=None),
    volatility_pct: float | None = Query(default=None, gt=0, le=500),
    days_to_expiry: float | None = Query(default=None, gt=0, le=365),
    strategy_type: Literal["BULL_CALL_SPREAD", "BEAR_PUT_SPREAD", "STRADDLE_LONG", "IRON_CONDOR"] | None = Query(
        default=None
    ),
    width_steps: int = Query(default=2, ge=1, le=10),
) -> dict:
    """4-Pillar Indian F&O Desk across ALL NSE & BSE Indices & F&O Stocks with live Option Chain & Buying contracts."""
    key = underlying.upper().strip()
    eff_exch = exchange or ("BSE" if key in ("SENSEX", "BANKEX", "SENSEX50") else "NSE")
    contracts_info = await get_contracts_for_underlying(key, exchange=eff_exch, expiry_iso=expiry)

    override_exp_iso = contracts_info.get("selected_expiry")
    override_lot = contracts_info.get("lot_size")
    override_step = contracts_info.get("inferred_strike_step")
    sebi = get_sebi_expiry_context(
        key,
        exchange=eff_exch,
        override_expiry_iso=override_exp_iso,
        override_lot_size=override_lot,
        override_strike_step=override_step,
    )

    spot_sym = resolve_underlying_spot_symbol(key, eff_exch)
    inst = get_instrument_by_symbol(spot_sym)
    if inst is None:
        raise HTTPException(status_code=404, detail=f"Underlying instrument not configured: {spot_sym}")

    quote, daily_series, intraday_series, vix_info = await asyncio.gather(
        market_data_router.get_quote(inst),
        market_data_router.get_ohlcv(inst, timeframe="1d", limit=60),
        market_data_router.get_ohlcv(inst, timeframe="15m", limit=100),
        fetch_india_vix(),
    )

    spot: float | None = None
    if quote.status in (DataStatus.OK, DataStatus.DELAYED) and quote.price:
        spot = float(quote.price)
    elif intraday_series.status in (DataStatus.OK, DataStatus.DELAYED) and intraday_series.bars:
        spot = float(intraday_series.bars[-1].close)
    elif daily_series.status in (DataStatus.OK, DataStatus.DELAYED) and daily_series.bars:
        spot = float(daily_series.bars[-1].close)

    if spot is None or spot <= 0:
        raise HTTPException(
            status_code=503,
            detail=f"Live spot quote unavailable for {spot_sym}. Try again when market feed responds.",
        )

    hv20: float | None = None
    pdh: float | None = None
    pdl: float | None = None
    pdc: float | None = None
    if daily_series.status in (DataStatus.OK, DataStatus.DELAYED) and daily_series.bars:
        if len(daily_series.bars) >= 20:
            ind_1d = compute_indicators(daily_series.bars)
            raw_hv = (ind_1d.get("snapshot") or {}).get("hv20")
            if raw_hv and float(raw_hv) > 1.0:
                hv20 = round(float(raw_hv), 2)
        prev_bar = daily_series.bars[-2] if len(daily_series.bars) >= 2 else daily_series.bars[-1]
        pdh = round(float(prev_bar.high), 2)
        pdl = round(float(prev_bar.low), 2)
        pdc = round(float(prev_bar.close), 2)

    vwap_15m: float | None = None
    rsi14_15m: float | None = None
    supertrend_dir_15m: int | None = None
    ema20_15m: float | None = None
    if intraday_series.status in (DataStatus.OK, DataStatus.DELAYED) and intraday_series.bars:
        ind_15m = compute_indicators(intraday_series.bars)
        snap_15m = ind_15m.get("snapshot") or {}
        if snap_15m.get("vwap") is not None:
            vwap_15m = round(float(snap_15m["vwap"]), 2)
        if snap_15m.get("rsi14") is not None:
            rsi14_15m = round(float(snap_15m["rsi14"]), 2)
        if snap_15m.get("supertrend_dir") is not None:
            supertrend_dir_15m = int(snap_15m["supertrend_dir"])
        if snap_15m.get("ema20") is not None:
            ema20_15m = round(float(snap_15m["ema20"]), 2)

    vwap_bias = "NEUTRAL"
    if vwap_15m and vwap_15m > 0:
        if spot > vwap_15m:
            vwap_bias = "BULLISH (SPOT > 15m VWAP → CE Zone)"
        elif spot < vwap_15m:
            vwap_bias = "BEARISH (SPOT < 15m VWAP → PE Zone)"

    range_context = "INSIDE_PREV_DAY_RANGE"
    if pdh and spot > pdh:
        range_context = "ABOVE_PDH_BREAKOUT"
    elif pdl and spot < pdl:
        range_context = "BELOW_PDL_BREAKDOWN"

    # Resolve Upstox key if connected so Upstox Option Chain can serve BSE (SENSEX/BANKEX) live too
    upstox_tok = trading_state.live_broker.get_upstox_access_token()
    upstox_und_key = None
    contracts_map = contracts_info.get("contracts_by_strike") or {}
    if contracts_map:
        first_row = next(iter(contracts_map.values()), {})
        first_c = first_row.get("CE") or first_row.get("PE") or {}
        upstox_und_key = first_c.get("underlying_key") or None

    # Convert requested expiry ISO -> DD-Mon-YYYY if Upstox master didn't resolve one yet
    requested_expiry_nse = contracts_info.get("selected_expiry_nse")
    if not requested_expiry_nse and expiry:
        try:
            requested_expiry_nse = datetime.strptime(expiry, "%Y-%m-%d").strftime("%d-%b-%Y")
        except Exception:
            requested_expiry_nse = None

    chain_raw = await fetch_nse_option_chain_safe(
        key,
        spot,
        is_index=is_index_underlying(key, eff_exch),
        expiry_nse=requested_expiry_nse,
        exchange=eff_exch,
        upstox_access_token=upstox_tok,
        upstox_underlying_key=upstox_und_key,
        expiry_iso=override_exp_iso or expiry,
    )
    chain_by_strike = chain_raw.get("by_strike") if chain_raw.get("available") else None
    chain_summary = {k: v for k, v in chain_raw.items() if k != "by_strike"}

    # Fallback expiries from live NSE option-chain-contract-info if Upstox master was offline
    expiries_list = list(contracts_info.get("expiries") or [])
    if not expiries_list and chain_raw.get("expiry_dates"):
        today_ist = (datetime.now(timezone.utc) + __import__("datetime").timedelta(hours=5, minutes=30)).date()
        for raw_d in chain_raw["expiry_dates"]:
            try:
                dt_d = datetime.strptime(str(raw_d), "%d-%b-%Y").date()
                d_iso = dt_d.isoformat()
                dte_val = round(max(0.25, float((dt_d - today_ist).days) + 0.5), 2)
                expiries_list.append(
                    {
                        "expiry_iso": d_iso,
                        "expiry_nse": str(raw_d),
                        "days_to_expiry": dte_val,
                        "lot_size": sebi["lot_size"],
                        "weekly": False,
                    }
                )
            except Exception:
                continue
        if chain_raw.get("expiry_used"):
            try:
                used_iso = datetime.strptime(str(chain_raw["expiry_used"]), "%d-%b-%Y").date().isoformat()
                sebi = get_sebi_expiry_context(
                    key,
                    exchange=eff_exch,
                    override_expiry_iso=used_iso,
                    override_lot_size=override_lot,
                    override_strike_step=override_step,
                )
            except Exception:
                pass

    if volatility_pct is not None and volatility_pct > 0:
        benchmark_vol_pct = float(volatility_pct)
        vol_source = "user_override"
    elif vix_info.get("available") and vix_info.get("value"):
        benchmark_vol_pct = float(vix_info["value"])
        vol_source = "india_vix"
    elif hv20 is not None and hv20 > 1.0:
        benchmark_vol_pct = float(hv20)
        vol_source = "hv20"
    else:
        benchmark_vol_pct = 16.0
        vol_source = "fallback_16pct"

    eff_dte = float(days_to_expiry) if days_to_expiry else float(sebi["days_to_expiry"])

    # Prefer real strikes from contract master (or live NSE chain strikes) for uneven stock strike grids
    real_strikes = contracts_info.get("strikes") or (sorted(chain_by_strike.keys()) if chain_by_strike else None)
    eff_step = float(contracts_info.get("inferred_strike_step") or 0.0)
    if real_strikes and len(real_strikes) >= 3:
        near = sorted(real_strikes, key=lambda k: abs(k - spot))[:5]
        near_sorted = sorted(near)
        diffs = [round(near_sorted[i + 1] - near_sorted[i], 4) for i in range(len(near_sorted) - 1) if near_sorted[i + 1] > near_sorted[i]]
        if diffs:
            eff_step = min(diffs)
    if eff_step <= 0:
        eff_step = float(sebi["strike_step"]) if key in _FNO_UNDERLYINGS else infer_nse_strike_step(spot)
    sebi["strike_step"] = eff_step

    strike_ladder = compute_strike_ladder_and_sweet_spot(
        spot=spot,
        strike_step=eff_step,
        days_to_expiry=eff_dte,
        volatility_pct=benchmark_vol_pct,
        risk_free_rate_pct=6.75,
        dividend_yield_pct=1.1,
        chain_by_strike=chain_by_strike,
        strikes_override=real_strikes,
        contracts_by_strike=contracts_map,
        fno_segment=sebi["fno_segment"],
        underlying=key,
        expiry_iso=sebi["next_expiry_date"],
        default_lot_size=float(sebi["lot_size"]),
    )

    chosen_strategy = strategy_type or (
        "BEAR_PUT_SPREAD" if (vwap_15m is not None and spot < vwap_15m) else "BULL_CALL_SPREAD"
    )
    spread_preview = compute_spread_strategy(
        strategy_type=chosen_strategy,
        spot=spot,
        strike_step=eff_step,
        days_to_expiry=eff_dte,
        volatility_pct=benchmark_vol_pct,
        risk_free_rate_pct=6.75,
        dividend_yield_pct=1.1,
        lot_size=float(sebi["lot_size"]),
        width_steps=width_steps,
    )

    # 4-Pillar Institutional Synthesis
    is_bull_spot = vwap_15m is None or spot >= vwap_15m
    vix_reg = vix_info.get("regime", "UNAVAILABLE")
    if sebi["in_vwap_settlement_window"]:
        overall_verdict = "EXPIRY 3:00–3:30 PM VWAP SETTLEMENT GUARD — AVOID NAKED OTM"
        action_summary = (
            "SEBI 3:00–3:30 PM expiry settlement window chal rahi hai. Final 30m VWAP par settlement hota hai; "
            "naked hero-zero OTM buying avoid karein."
        )
    elif vix_reg == "HIGH_VIX_IV_CRUSH":
        overall_verdict = (
            f"HIGH VIX ({vix_info.get('value')}) — PREFER {chosen_strategy.replace('_', ' ')}"
        )
        action_summary = (
            "India VIX elevated hai jisse naked option premiums mehnge hain (IV Crush risk). "
            "Bull/Bear Debit Spread use karein jo Theta aur Vega risk kam karta hai."
        )
    elif eff_dte <= 1.5:
        overall_verdict = (
            f"EXPIRY THETA ALERT ({eff_dte:.1f}d) — USE DELTA 0.50–0.65 ITM OR SPREAD"
        )
        action_summary = (
            f"Expiry sirf {eff_dte:.1f} din door hai (high Theta burn). OTM lottery skip karein; "
            f"15m VWAP ke saath {'CE' if is_bull_spot else 'PE'} Delta 0.50–0.65 strike ya Debit Spread lein."
        )
    else:
        overall_verdict = (
            f"{'BULLISH CE ZONE' if is_bull_spot else 'BEARISH PE ZONE'} · "
            f"RECOMMENDED DELTA 0.50–0.65 {'CE' if is_bull_spot else 'PE'} OR {chosen_strategy.replace('_', ' ')}"
        )
        action_summary = (
            f"Spot ({spot:.2f}) 15m VWAP ({vwap_15m or spot:.2f}) ke "
            f"{'upar' if is_bull_spot else 'niche'} hai. Sweet-spot strike ladder (Delta 0.50–0.65) "
            "ya capped-risk Debit Spread check karein."
        )

    return {
        "underlying": sebi["underlying"],
        "exchange": eff_exch,
        "fno_segment": sebi["fno_segment"],
        "asset_type": "INDEX" if is_index_underlying(key, eff_exch) else "EQUITY",
        "label": sebi["label"],
        "canonical_symbol": spot_sym,
        "spot": round(spot, 2),
        "benchmark_vol_pct": round(benchmark_vol_pct, 2),
        "vol_source": vol_source,
        "hv20": hv20,
        "expiries": expiries_list,
        "selected_expiry": sebi["next_expiry_date"],
        "sebi_expiry": sebi,
        "spot_structure_15m": {
            "vwap_15m": vwap_15m,
            "ema20_15m": ema20_15m,
            "rsi14_15m": rsi14_15m,
            "supertrend_dir_15m": supertrend_dir_15m,
            "pdh": pdh,
            "pdl": pdl,
            "pdc": pdc,
            "vwap_bias": vwap_bias,
            "range_context": range_context,
        },
        "india_vix": vix_info,
        "option_chain": chain_summary,
        "strike_ladder": strike_ladder,
        "spread_preview": spread_preview,
        "four_pillar_verdict": {
            "headline": overall_verdict,
            "summary": action_summary,
        },
    }


@router.post("/options/spread")
async def build_options_spread(req: SpreadStrategyRequest) -> dict:
    """Calculate multi-leg Option Spread / Volatility strategy (Bull Call, Bear Put, Straddle, Iron Condor)."""
    key = req.underlying.upper().strip()
    eff_exch = "BSE" if key in ("SENSEX", "BANKEX", "SENSEX50") else "NSE"
    meta = _FNO_UNDERLYINGS.get(key)
    contracts_info = await get_contracts_for_underlying(key, exchange=eff_exch)
    sebi = get_sebi_expiry_context(
        key,
        exchange=eff_exch,
        override_expiry_iso=contracts_info.get("selected_expiry"),
        override_lot_size=contracts_info.get("lot_size"),
        override_strike_step=contracts_info.get("inferred_strike_step"),
    )

    spot = req.spot
    vol_pct = req.volatility_pct
    strike_step = req.strike_step or contracts_info.get("inferred_strike_step") or (float(meta["strike_step"]) if meta else None)
    lot_size = req.lot_size or float(contracts_info.get("lot_size") or sebi["lot_size"] or 1.0)
    dte = req.days_to_expiry or float(sebi["days_to_expiry"])

    sym = req.canonical_symbol or resolve_underlying_spot_symbol(key, eff_exch)
    if spot is None or vol_pct is None:
        inst = get_instrument_by_symbol(sym)
        if inst is not None:
            q, s, vix = await asyncio.gather(
                market_data_router.get_quote(inst),
                market_data_router.get_ohlcv(inst, timeframe="1d", limit=60),
                fetch_india_vix(),
            )
            if spot is None and q.status in (DataStatus.OK, DataStatus.DELAYED) and q.price:
                spot = float(q.price)
            if s.status in (DataStatus.OK, DataStatus.DELAYED) and s.bars:
                if spot is None:
                    spot = float(s.bars[-1].close)
                if vol_pct is None and len(s.bars) >= 20:
                    ind = compute_indicators(s.bars)
                    hv = (ind.get("snapshot") or {}).get("hv20")
                    if hv and float(hv) > 1.0:
                        vol_pct = float(hv)
            if vol_pct is None and vix.get("available") and vix.get("value"):
                vol_pct = float(vix["value"])

    if spot is None or spot <= 0:
        raise HTTPException(status_code=400, detail="Provide spot price or an underlying with an available live quote.")
    if vol_pct is None or vol_pct <= 0:
        vol_pct = 16.0
    if not strike_step or strike_step <= 0:
        strike_step = infer_nse_strike_step(spot)

    return compute_spread_strategy(
        strategy_type=req.strategy_type,
        spot=spot,
        strike_step=strike_step,
        days_to_expiry=dte,
        volatility_pct=vol_pct,
        risk_free_rate_pct=req.risk_free_rate_pct,
        dividend_yield_pct=req.dividend_yield_pct,
        lot_size=lot_size,
        width_steps=req.width_steps,
    )
