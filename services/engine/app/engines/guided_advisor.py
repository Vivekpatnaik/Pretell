"""Two-Agent Interactive Guided Advisor (Agent 1: Real-Time Market Analyst, Agent 2: User & Capital Advisor)."""

from __future__ import annotations

import asyncio
import math
from typing import Literal

from app.domain.catalog import get_instrument_by_symbol
from app.domain.market_hours import get_market_session_status, verified_now_utc
from app.domain.models import TradingControls
from app.engines.confidence import get_market_mood
from app.engines.fx import convert_currency, get_currency_meta, get_exchange_rate, get_live_fx_rates
from app.engines.scanner import scan_market_opportunities

RiskProfile = Literal["low", "balanced", "high"]
HorizonChoice = Literal["intraday", "swing", "long_term"]
ExperienceLevel = Literal["beginner", "active"]
GoalChoice = Literal["capital_safety", "steady_growth", "quick_momentum"]

_RISK_RULES: dict[RiskProfile, dict[str, float | str]] = {
    "low": {
        "risk_pct": 1.0,
        "alloc_pct_small": 40.0,
        "alloc_pct_std": 20.0,
        "label": "Low Risk · Safety First (Max 1% loss/trade)",
    },
    "balanced": {
        "risk_pct": 1.5,
        "alloc_pct_small": 50.0,
        "alloc_pct_std": 30.0,
        "label": "Balanced · Moderate Risk (Max 1.5% loss/trade)",
    },
    "high": {
        "risk_pct": 2.5,
        "alloc_pct_small": 60.0,
        "alloc_pct_std": 40.0,
        "label": "High Risk · Aggressive Momentum (Max 2.5% loss/trade)",
    },
}

_HORIZON_STRATEGIES: dict[HorizonChoice, tuple[str, ...]] = {
    "intraday": ("intraday_breakout", "short_breakdown"),
    "swing": ("swing_momentum", "mean_reversion", "short_breakdown"),
    "long_term": ("long_term_trend", "swing_momentum"),
}


def _describe_market_easy(
    market_code: str,
    mood_data: dict,
    cross_mood: dict | None,
    session_data: dict | None,
) -> dict:
    """Build a plain-language Hinglish/English briefing for Agent 1."""
    mood = str(mood_data.get("mood") or "NEUTRAL")
    label = str(mood_data.get("label") or "Market Neutral")
    idx_name = str(mood_data.get("name") or market_code)
    px = mood_data.get("price")
    chg = mood_data.get("change_pct")
    ccy = str(mood_data.get("currency") or "USD")
    sym = get_currency_meta(ccy)["symbol"]
    px_text = f"{sym}{px:,.2f}" if isinstance(px, (int, float)) else "N/A"
    chg_text = f"{chg:+.2f}%" if isinstance(chg, (int, float)) else "0.00%"

    if mood == "RISK_ON":
        headline = f"{idx_name} aaj positive ({chg_text}) hai — buyers strong hain."
        simple = (
            f"{idx_name} abhi {px_text} ({chg_text}) par chal raha hai. Market mood RISK-ON hai, "
            "iska matlab market me buying interest accha hai aur ache uptrend stocks me tailwind mil raha hai."
        )
    elif mood == "RISK_OFF":
        headline = f"{idx_name} aaj kamzor ({chg_text}) hai — safety first rakhein."
        simple = (
            f"{idx_name} abhi {px_text} ({chg_text}) par pressure me hai (RISK-OFF). "
            "Bina tight Stop-Loss ke badi buying risky ho sakti hai — chhoti quantity aur high-confirmation setups hi chunein."
        )
    else:
        headline = f"{idx_name} abhi sideways / mixed ({chg_text}) hai."
        simple = (
            f"{idx_name} {px_text} ({chg_text}) ke aas-paas range me ghoom raha hai. "
            "Sirf strong trend aur clean Risk:Reward wale setups hi pick karein."
        )

    global_note = ""
    if cross_mood and cross_mood.get("available"):
        c_chg = cross_mood.get("change_pct")
        c_chg_txt = f"{c_chg:+.2f}%" if isinstance(c_chg, (int, float)) else ""
        global_note = (
            f"Global signal ({cross_mood.get('symbol')}): {cross_mood.get('mood')} ({c_chg_txt}) — "
            f"{cross_mood.get('guidance') or ''}"
        ).strip()

    is_open = bool(session_data.get("is_open")) if session_data else True
    sess_label = str(session_data.get("session_label") or ("MARKET OPEN" if is_open else "MARKET CLOSED"))
    return {
        "market": market_code,
        "benchmark_symbol": mood_data.get("symbol"),
        "benchmark_name": idx_name,
        "benchmark_price": px,
        "benchmark_currency": ccy,
        "benchmark_change_pct": chg,
        "mood": mood,
        "mood_label": label,
        "is_open": is_open,
        "session_label": sess_label,
        "trading_hours": session_data.get("trading_hours") if session_data else "",
        "headline": headline,
        "simple_explanation": simple,
        "global_context": global_note,
    }


def _size_for_user(
    opp: dict,
    capital_user: float,
    user_ccy: str,
    risk_profile: RiskProfile,
    fx_snapshot: dict,
    controls: TradingControls,
) -> dict | None:
    """Compute exact capital-fitted quantity, risk, and reward in user's currency."""
    entry = float(opp.get("entry_price") or 0.0)
    sl = float(opp.get("stop_loss") or 0.0)
    tp = float(opp.get("target_price") or 0.0)
    inst_ccy = str(opp.get("currency") or "INR").upper()
    if entry <= 0 or capital_user <= 0:
        return None

    rate_user_to_inst = get_exchange_rate(user_ccy, inst_ccy, fx_snapshot)
    rate_inst_to_user = get_exchange_rate(inst_ccy, user_ccy, fx_snapshot)
    if rate_user_to_inst is None or rate_inst_to_user is None:
        return None

    cap_in_inr = convert_currency(capital_user, user_ccy, "INR", fx_snapshot) or capital_user
    rule = _RISK_RULES[risk_profile]
    risk_pct = float(rule["risk_pct"])
    alloc_pct = float(rule["alloc_pct_small"] if cap_in_inr < 25_000 else rule["alloc_pct_std"])

    # Respect engine hard caps only when using large paper/live sizing
    max_risk_user = capital_user * (risk_pct / 100.0)
    max_alloc_user = capital_user * (alloc_pct / 100.0)
    if capital_user >= float(controls.max_order_notional):
        max_alloc_user = min(max_alloc_user, float(controls.max_order_notional))

    max_risk_inst = max_risk_user * rate_user_to_inst
    max_alloc_inst = max_alloc_user * rate_user_to_inst

    risk_per_share = max(abs(entry - sl), entry * 0.01)
    qty_by_risk = math.floor(max_risk_inst / risk_per_share) if risk_per_share > 0 else 0
    qty_by_alloc = math.floor(max_alloc_inst / entry) if entry > 0 else 0
    qty = min(qty_by_risk, qty_by_alloc)

    capital_used_user = round(qty * entry * rate_inst_to_user, 2)
    max_loss_user = round(qty * risk_per_share * rate_inst_to_user, 2)
    reward_per_share = abs(tp - entry)
    expected_gain_user = round(qty * reward_per_share * rate_inst_to_user, 2)

    return {
        "qty": int(qty),
        "alloc_pct": alloc_pct,
        "risk_pct": risk_pct,
        "rate_inst_to_user": rate_inst_to_user,
        "capital_used_user": capital_used_user,
        "max_loss_user": max_loss_user,
        "expected_gain_user": expected_gain_user,
        "single_share_cost_user": round(entry * rate_inst_to_user, 2),
        "single_share_risk_user": round(risk_per_share * rate_inst_to_user, 2),
        "fits_capital": qty >= 1,
    }


def _build_easy_explanation(opp: dict, sizing: dict, user_ccy_sym: str, experience: ExperienceLevel) -> tuple[str, str, list[str]]:
    """Translate quant signals into jargon-free Hinglish/English advice."""
    ml_prob = opp.get("ml_prob_up_pct")
    conf = float(opp.get("confluence_score") or 0.0)
    action = str(opp.get("action") or "BUY")
    strategy = str(opp.get("strategy") or "")

    if action == "BUY":
        if (isinstance(ml_prob, (int, float)) and ml_prob >= 50.0) and conf >= 70:
            badge = "High Dual Confirmation"
        elif conf >= 65 and (ml_prob is None or ml_prob >= 35.0):
            badge = "Strong Technical Setup"
        else:
            badge = "Tactical Watch (ML Caution)"
    else:
        badge = "Bearish Breakdown Setup"

    reasons = opp.get("reasons") or []
    easy_parts = []
    if action == "BUY":
        easy_parts.append(
            f"Chart trend bullish hai (Confluence {conf:.0f}) aur {opp.get('strategy_label')} signal active hai."
        )
    else:
        easy_parts.append(
            f"Stock downtrend me hai (Confluence {conf:.0f}); selling pressure dikh raha hai."
        )
    if isinstance(ml_prob, (int, float)):
        if action == "BUY" and ml_prob >= 50:
            easy_parts.append(f"10-saal ka historical AI pattern bhi {ml_prob:.1f}% up-move support karta hai.")
        elif action == "BUY" and ml_prob < 35:
            easy_parts.append(f"Dhyan dein: 10Y ML probability abhi {ml_prob:.1f}% hai, isliye Stop-Loss strict rakhein.")

    if experience == "beginner" and action == "SELL":
        easy_parts.append("Beginners ko short-selling avoid karni chahiye; sirf existing holding bechne ya stay-away ke liye use karein.")

    entry = float(opp["entry_price"])
    sl = float(opp["stop_loss"])
    tp = float(opp["target_price"])
    inst_sym = str(opp.get("currency_symbol") or "")
    steps = [
        f"1. Quantity: Aapke capital ke hisaab se {sizing['qty']} shares ({user_ccy_sym}{sizing['capital_used_user']:,.2f} lagega).",
        f"2. Entry & Safety Stop-Loss: {inst_sym}{entry:,.2f} ke paas enter karein aur {inst_sym}{sl:,.2f} par SL lagayein (max risk ~{user_ccy_sym}{sizing['max_loss_user']:,.2f}).",
        f"3. Target: {inst_sym}{tp:,.2f} par profit book karein (expected +{user_ccy_sym}{sizing['expected_gain_user']:,.2f}, R:R {opp.get('risk_reward', 0)}).",
    ]
    if reasons:
        steps.append(f"Key Signal: {reasons[0]}")

    return badge, " ".join(easy_parts), steps


async def run_guided_two_agent_advisor(
    *,
    capital: float,
    capital_currency: str = "INR",
    market: str = "IN",
    horizon: HorizonChoice = "swing",
    risk_profile: RiskProfile = "balanced",
    goal: GoalChoice = "steady_growth",
    experience: ExperienceLevel = "beginner",
    controls: TradingControls | None = None,
) -> dict:
    """Execute Agent 1 (live market scan/mood) and Agent 2 (user capital & risk matcher)."""
    cc = (market or "IN").upper().strip()
    user_ccy = (capital_currency or "INR").upper().strip()
    user_ccy_sym = get_currency_meta(user_ccy)["symbol"]
    ctrl = controls or TradingControls(user_id="guided-advisor")

    # Determine representative benchmark session
    session_symbol = "NSE:RELIANCE" if cc in ("IN", "ALL") else "NASDAQ:AAPL" if cc == "US" else "CRYPTO:BTCUSDT"
    inst_ref = get_instrument_by_symbol(session_symbol)
    session_data = get_market_session_status(inst_ref) if inst_ref else None

    primary_mood_cc = "IN" if cc in ("IN", "ALL") else "US"
    cross_mood_cc = "US" if primary_mood_cc == "IN" else "IN"

    # --- AGENT 1: Real-Time Market Study ---
    fx_snapshot, primary_mood, cross_mood, scan_data = await asyncio.gather(
        get_live_fx_rates(),
        get_market_mood(primary_mood_cc),
        get_market_mood(cross_mood_cc),
        scan_market_opportunities(
            country=cc,
            strategy="all",
            account_equity=max(capital, 1000.0),
            controls=ctrl,
            max_symbols=18,
            account_currency=user_ccy,
        ),
    )

    market_brief = _describe_market_easy(cc, primary_mood, cross_mood, session_data)

    # --- AGENT 2: User Requirement, Capital & Risk Matching ---
    preferred_strats = _HORIZON_STRATEGIES.get(horizon, ("swing_momentum",))
    recommendations: list[dict] = []
    avoid_list: list[dict] = []
    seen_rec_keys: set[str] = set()

    opportunities = list(scan_data.get("opportunities") or [])

    # Sort putting user's chosen horizon strategies first, dual-confirmed (ML >= 50%) boosted
    def _rank_key(opp: dict) -> tuple[int, int, float, float]:
        strat = str(opp.get("strategy") or "")
        in_horizon = 1 if strat in preferred_strats else 0
        ml_prob = opp.get("ml_prob_up_pct")
        action = str(opp.get("action") or "BUY")
        dual_ok = 1 if (action == "BUY" and isinstance(ml_prob, (int, float)) and ml_prob >= 50.0) else 0
        if action == "SELL" and experience == "beginner":
            in_horizon = 0
        return (in_horizon, dual_ok, float(opp.get("score") or 0), float(opp.get("risk_reward") or 0))

    opportunities.sort(key=_rank_key, reverse=True)

    for opp in opportunities:
        sym = str(opp.get("canonical_symbol") or "")
        action = str(opp.get("action") or "BUY")
        ml_prob = opp.get("ml_prob_up_pct")
        conf = float(opp.get("confluence_score") or 0.0)
        strat = str(opp.get("strategy") or "")

        # Filter out shorting for beginners and low-ML / weak-confluence traps into Avoid list
        if action == "SELL" and experience == "beginner":
            avoid_list.append(
                {
                    "canonical_symbol": sym,
                    "name": opp.get("name"),
                    "action": action,
                    "entry_price": opp.get("entry_price"),
                    "currency_symbol": opp.get("currency_symbol"),
                    "reason": "Bearish setup (SELL signal) hai — beginners ke liye short-selling risky hoti hai, isse avoid karein.",
                }
            )
            continue

        if action == "BUY" and isinstance(ml_prob, (int, float)) and ml_prob < 25.0:
            avoid_list.append(
                {
                    "canonical_symbol": sym,
                    "name": opp.get("name"),
                    "action": action,
                    "entry_price": opp.get("entry_price"),
                    "currency_symbol": opp.get("currency_symbol"),
                    "reason": f"ML upside probability sirf {ml_prob:.1f}% hai — girawat/pullback ka risk zyada hai, abhi skip karein.",
                }
            )
            continue

        if goal == "capital_safety" and isinstance(ml_prob, (int, float)) and ml_prob < 40.0 and action == "BUY":
            avoid_list.append(
                {
                    "canonical_symbol": sym,
                    "name": opp.get("name"),
                    "action": action,
                    "entry_price": opp.get("entry_price"),
                    "currency_symbol": opp.get("currency_symbol"),
                    "reason": f"Capital Safety mode active hai aur ML probability {ml_prob:.1f}% (<40%) hai, isliye filtered out.",
                }
            )
            continue

        sizing = _size_for_user(opp, capital, user_ccy, risk_profile, fx_snapshot, ctrl)
        if sizing is None:
            continue

        if not sizing["fits_capital"]:
            avoid_list.append(
                {
                    "canonical_symbol": sym,
                    "name": opp.get("name"),
                    "action": action,
                    "entry_price": opp.get("entry_price"),
                    "currency_symbol": opp.get("currency_symbol"),
                    "reason": (
                        f"1 share ki keemat (~{user_ccy_sym}{sizing['single_share_cost_user']:,.0f}) ya SL risk "
                        f"(~{user_ccy_sym}{sizing['single_share_risk_user']:,.0f}) aapke {user_ccy_sym}{capital:,.0f} capital & risk limit se zyada hai."
                    ),
                }
            )
            continue

        # Deduplicate symbol if already picked for preferred strategy
        if sym in seen_rec_keys:
            continue
        if strat not in preferred_strats and len([r for r in recommendations if r.get("matches_horizon")]) >= 3:
            continue

        seen_rec_keys.add(sym)
        badge, easy_reason, simple_steps = _build_easy_explanation(opp, sizing, user_ccy_sym, experience)
        recommendations.append(
            {
                **opp,
                "suggested_qty": sizing["qty"],
                "matches_horizon": strat in preferred_strats,
                "confidence_label": badge,
                "easy_reason": easy_reason,
                "simple_steps": simple_steps,
                "user_currency": user_ccy,
                "user_currency_symbol": user_ccy_sym,
                "capital_required_user": sizing["capital_used_user"],
                "max_loss_user": sizing["max_loss_user"],
                "expected_gain_user": sizing["expected_gain_user"],
                "risk_pct_used": sizing["risk_pct"],
                "alloc_pct_used": sizing["alloc_pct"],
            }
        )
        if len(recommendations) >= 6:
            break

    # Deduplicate avoid list by symbol
    unique_avoid: list[dict] = []
    seen_avoid: set[str] = set()
    for item in avoid_list:
        s = str(item.get("canonical_symbol") or "")
        if s and s not in seen_avoid and s not in seen_rec_keys:
            seen_avoid.add(s)
            unique_avoid.append(item)
        if len(unique_avoid) >= 5:
            break

    rule_meta = _RISK_RULES[risk_profile]
    return {
        "generated_at": verified_now_utc()[0].isoformat(),
        "user_profile": {
            "capital": capital,
            "capital_currency": user_ccy,
            "capital_currency_symbol": user_ccy_sym,
            "market": cc,
            "horizon": horizon,
            "risk_profile": risk_profile,
            "risk_label": rule_meta["label"],
            "goal": goal,
            "experience": experience,
        },
        "agent_1_market_study": {
            "agent_name": "Agent 1 · Real-Time Market Study",
            "scanned_count": scan_data.get("scanned_count", 0),
            "opportunities_found": scan_data.get("opportunities_found", 0),
            **market_brief,
        },
        "agent_2_user_advisor": {
            "agent_name": "Agent 2 · User Capital & Requirement Advisor",
            "matched_count": len(recommendations),
            "recommendations": recommendations,
            "avoid_list": unique_avoid,
            "beginner_rules": [
                "Har trade me Entry ke saath hi Stop-Loss (SL) zaroor lagayein taaki loss limit me rahe.",
                "Apne poore capital ko kabhi ek hi stock me mat lagayein — max allocation rule follow karein.",
                "Target hit ho ya SL hit ho, emotion me aakar rule mat todein.",
            ],
        },
        "honest_disclaimer": (
            "Zero Fake Guarantee: Stock market me koi bhi AI ya indicator 100% guaranteed profit nahi de sakta. "
            "Ye setups real-time market data, technical confluence aur 10Y historical probability par based hain — "
            "strict Stop-Loss aur sahi position sizing hi aapke capital ko safe rakhta hai."
        ),
    }
