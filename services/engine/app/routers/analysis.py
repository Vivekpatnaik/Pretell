"""AI and quantitative analysis router."""

import asyncio
from datetime import datetime, timezone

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
from app.engines.ml_predictor import train_and_predict_10y
from app.engines.news import fetch_instrument_news
from app.engines.scanner import ScanStrategy, scan_market_opportunities

router = APIRouter(prefix="/v1/analysis", tags=["analysis"])


class ProposeRequest(BaseModel):
    canonical_symbol: str
    horizon: AnalysisHorizon = AnalysisHorizon.SWING
    timeframe: str = "1d"
    user_id: str = "local-paper-user"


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


@router.get("/indicators/{canonical_symbol}")
async def get_indicators(
    canonical_symbol: str,
    timeframe: str = Query(default="1d", pattern="^(1m|5m|15m|1h|4h|1d|1wk)$"),
    limit: int = Query(default=180, ge=20, le=500),
) -> dict:
    instrument = get_instrument_by_symbol(canonical_symbol)
    if instrument is None:
        raise HTTPException(status_code=404, detail=f"Unknown instrument: {canonical_symbol}")
    series = await market_data_router.get_ohlcv(instrument, timeframe=timeframe, limit=limit)
    if series.status not in (DataStatus.OK, DataStatus.DELAYED) or not series.bars:
        return {
            "canonical_symbol": instrument.canonical_symbol,
            "data_status": series.status.value,
            "error_detail": series.error_detail,
            "available": False,
            "snapshot": {},
            "overlays": {},
        }
    calc = compute_indicators(series.bars)
    return {
        "canonical_symbol": instrument.canonical_symbol,
        "timeframe": timeframe,
        "source": series.source,
        "is_delayed": series.is_delayed,
        **calc,
    }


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
async def market_mood(country: str = Query(default="IN", min_length=2, max_length=12)) -> dict:
    return await get_market_mood(country)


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

    series = await market_data_router.get_ohlcv(instrument, timeframe=req.timeframe, limit=180)
    if series.status not in (DataStatus.OK, DataStatus.DELAYED) or not series.bars:
        raise HTTPException(
            status_code=503,
            detail=f"Cannot generate proposal without real market data: {series.error_detail or series.status.value}",
        )

    ind = compute_indicators(series.bars)
    long_series = await market_data_router.get_long_ohlcv(instrument, period="10y", limit=2600)
    ml_bars = long_series.bars if len(long_series.bars) >= 60 else series.bars
    ml_pred = train_and_predict_10y(ml_bars, req.horizon)

    country_code = str((instrument.metadata or {}).get("country") or "IN")

    fund, news_data, fx_snapshot, mtf_conf, m_mood = await asyncio.gather(
        get_fundamentals(instrument),
        fetch_instrument_news(instrument, limit=6),
        get_live_fx_rates(),
        compute_mtf_confluence(instrument),
        get_market_mood(country_code),
    )

    hist_proof = compute_historical_signal_proof(ml_bars)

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

    return {
        "proposal": proposal.model_dump(),
        "verdict": {
            "label": verdict.get("verdict_label"),
            "confluence_score": verdict.get("confluence_score"),
            "bullish_count": verdict.get("bullish_count"),
            "bearish_count": verdict.get("bearish_count"),
            "neutral_count": verdict.get("neutral_count"),
        },
        "ml_prediction": ml_pred,
        "action_plan": verdict.get("action_plan"),
        "mtf_confluence": mtf_conf,
        "market_mood": m_mood,
        "pre_trade_checklist": checklist,
        "historical_proof": hist_proof,
        "model_provider": provider_used,
        "indicators_snapshot": ind.get("snapshot", {}),
        "interpretations": ind.get("interpretations", {}),
        "scoreboard": ind.get("scoreboard", []),
        "signals": ind.get("signals", []),
        "data_source": series.source,
        "is_delayed": series.is_delayed,
        "analyzed_at": verified_now_utc()[0].isoformat(),
        "market_session": get_market_session_status(instrument),
    }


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
