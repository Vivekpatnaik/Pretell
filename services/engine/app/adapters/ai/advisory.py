"""AI & Quant Multi-Factor Advisory Verdict Engine (Strictly Advisory - Never Executes Orders)."""

import json
import httpx

from app.core.config import get_settings
from app.domain.models import (
    AnalysisHorizon,
    Instrument,
    OrderSide,
    OrderType,
    TradeProposal,
    TradeStance,
    TradingControls,
)
from app.engines.ml_predictor import compute_trade_action_plan


def compute_weighted_verdict(
    *,
    indicators_snapshot: dict,
    scoreboard: list[dict] | None,
    news_summary: dict,
    fundamentals_snapshot: dict | None = None,
    ml_prediction: dict | None = None,
) -> dict:
    """Compute a transparent weighted multi-factor confluence score (-100 to +100) and BUY/SELL/HOLD verdict."""
    last_close = indicators_snapshot.get("last_close")
    ema20 = indicators_snapshot.get("ema20")
    ema50 = indicators_snapshot.get("ema50")
    sma200 = indicators_snapshot.get("sma200")
    supertrend_dir = indicators_snapshot.get("supertrend_dir")
    tenkan = indicators_snapshot.get("ichimoku_tenkan")
    kijun = indicators_snapshot.get("ichimoku_kijun")
    rsi14 = indicators_snapshot.get("rsi14")
    macd_hist = indicators_snapshot.get("macd_hist")
    stoch_k = indicators_snapshot.get("stoch_k")
    stoch_d = indicators_snapshot.get("stoch_d")
    cci20 = indicators_snapshot.get("cci20")
    adx14 = indicators_snapshot.get("adx14")
    plus_di = indicators_snapshot.get("plus_di")
    minus_di = indicators_snapshot.get("minus_di")
    mfi14 = indicators_snapshot.get("mfi14")
    vwap = indicators_snapshot.get("vwap")
    obv_rising = indicators_snapshot.get("obv_rising")
    vol_ratio = indicators_snapshot.get("volume_ratio_20")
    s1 = indicators_snapshot.get("support_1")
    r1 = indicators_snapshot.get("resistance_1")
    news_score = float(news_summary.get("sentiment_score") or 0.0)

    points = 0.0
    reasons: list[str] = []

    # 1. Trend Alignment (up to +/-40 pts)
    if last_close and ema20 and ema50:
        if last_close > ema20 > ema50:
            points += 18
            reasons.append(f"Bullish EMA alignment (Price {last_close:.2f} > EMA20 {ema20:.2f} > EMA50 {ema50:.2f}).")
        elif last_close < ema20 < ema50:
            points -= 18
            reasons.append(f"Bearish EMA alignment (Price {last_close:.2f} < EMA20 {ema20:.2f} < EMA50 {ema50:.2f}).")
        else:
            reasons.append(f"Price is consolidating between EMA20 ({ema20:.2f}) and EMA50 ({ema50:.2f}).")

    ema200 = indicators_snapshot.get("ema200")
    if (sma200 or ema200) and last_close:
        macro_ma = sma200 or ema200
        points += 7 if last_close > macro_ma else -7

    if supertrend_dir == 1:
        points += 10
        reasons.append("Supertrend (10,3) is in active BUY trend mode.")
    elif supertrend_dir == -1:
        points -= 10
        reasons.append("Supertrend (10,3) is in active SELL trend mode.")

    psar_dir = indicators_snapshot.get("psar_dir")
    hma20 = indicators_snapshot.get("hma20")
    cmf20 = indicators_snapshot.get("cmf20")
    ad_rising = indicators_snapshot.get("ad_rising")
    aroon_up = indicators_snapshot.get("aroon_up")
    aroon_down = indicators_snapshot.get("aroon_down")
    vi_plus = indicators_snapshot.get("vi_plus")
    vi_minus = indicators_snapshot.get("vi_minus")
    chop14 = indicators_snapshot.get("chop14")
    zscore20 = indicators_snapshot.get("zscore20")
    srsi_k = indicators_snapshot.get("stoch_rsi_k")
    chandelier_long = indicators_snapshot.get("chandelier_long")

    if psar_dir == 1:
        points += 5
    elif psar_dir == -1:
        points -= 5
    if hma20 and last_close:
        points += 4 if last_close > hma20 else -4
    if aroon_up is not None and aroon_down is not None:
        if aroon_up >= 70 and aroon_down < 40:
            points += 5
        elif aroon_down >= 70 and aroon_up < 40:
            points -= 5
    if vi_plus is not None and vi_minus is not None:
        if vi_plus > vi_minus * 1.03:
            points += 4
        elif vi_minus > vi_plus * 1.03:
            points -= 4
    if cmf20 is not None:
        if cmf20 > 0.05:
            points += 5
            reasons.append(f"Chaikin Money Flow (+{cmf20:.2f}) shows institutional accumulation.")
        elif cmf20 < -0.05:
            points -= 5
            reasons.append(f"Chaikin Money Flow ({cmf20:.2f}) shows distribution pressure.")
    if ad_rising is True:
        points += 3
    elif ad_rising is False:
        points -= 3

    if tenkan and kijun:
        if tenkan > kijun:
            points += 5
        elif tenkan < kijun:
            points -= 5

    # 2. Momentum Confluence (up to +/-30 pts)
    if rsi14 is not None:
        if rsi14 < 32:
            points += 12
            reasons.append(f"RSI(14) at {rsi14:.1f} signals oversold rebound potential.")
        elif rsi14 > 72:
            points -= 12
            reasons.append(f"RSI(14) at {rsi14:.1f} signals overbought exhaustion risk.")
        elif 52 <= rsi14 <= 68:
            points += 8
            reasons.append(f"RSI(14) at {rsi14:.1f} confirms healthy bullish momentum.")
        elif 32 <= rsi14 <= 46:
            points -= 6

    if macd_hist is not None:
        if macd_hist > 0:
            points += 10
            reasons.append(f"MACD histogram positive ({macd_hist:+.4f}).")
        elif macd_hist < 0:
            points -= 10
            reasons.append(f"MACD histogram negative ({macd_hist:+.4f}).")

    if stoch_k is not None and stoch_d is not None:
        if stoch_k > stoch_d and stoch_k < 80:
            points += 5
        elif stoch_k < stoch_d and stoch_k > 20:
            points -= 5

    if cci20 is not None:
        if cci20 > 100:
            points += 5
        elif cci20 < -100:
            points -= 5

    # 3. Trend Strength ADX (up to +/-12 pts)
    if adx14 is not None and plus_di is not None and minus_di is not None:
        if adx14 >= 22:
            if plus_di > minus_di:
                points += 10
                reasons.append(f"ADX ({adx14:.1f}) confirms strong buyer dominance (+DI {plus_di:.1f} > -DI {minus_di:.1f}).")
            else:
                points -= 10
                reasons.append(f"ADX ({adx14:.1f}) confirms strong seller dominance (-DI {minus_di:.1f} > +DI {plus_di:.1f}).")
        else:
            reasons.append(f"ADX ({adx14:.1f}) indicates weak/sideways trend strength.")

    # 4. Volume & Money Flow (up to +/-15 pts)
    if vwap and last_close:
        points += 5 if last_close > vwap else -5
    if obv_rising is True:
        points += 5
    elif obv_rising is False:
        points -= 5
    if mfi14 is not None:
        if mfi14 < 25:
            points += 5
        elif mfi14 > 80:
            points -= 5
    if vol_ratio is not None and vol_ratio >= 1.3:
        reasons.append(f"Volume elevated at {vol_ratio:.2f}x 20-bar average.")

    # 5. News & Key Levels (up to +/-8 pts)
    if abs(news_score) >= 0.15:
        points += 8 if news_score > 0 else -8
        reasons.append(f"News sentiment score: {news_score:+.2f}.")

    # 6. Statistical Edge, Choppiness Filter & Trailing Profit Protection
    if srsi_k is not None:
        if srsi_k < 20:
            points += 4
        elif srsi_k > 85:
            points -= 4

    if zscore20 is not None:
        if zscore20 > 2.2:
            points -= 5
            reasons.append(f"Price Z-Score ({zscore20:+.2f}σ) is statistically overextended — avoid chasing highs; wait for pullback.")
        elif zscore20 < -2.2:
            points += 5
            reasons.append(f"Price Z-Score ({zscore20:+.2f}σ) is at statistical -2σ mean-reversion discount zone.")

    if chop14 is not None:
        if chop14 >= 61.8:
            points *= 0.72
            reasons.append(f"Choppiness Index ({chop14:.1f} > 61.8) detects sideways chop — conviction reduced to prevent whipsaw losses.")
        elif chop14 <= 38.2:
            reasons.append(f"Choppiness Index ({chop14:.1f} <= 38.2) confirms clean directional trend environment.")

    # 7. TradingView Real-Time Predictive Edge (Squeeze Momentum + UT Bot + SMC BOS + Volume Profile POC)
    sqz_state = indicators_snapshot.get("squeeze_state")
    ut_dir = indicators_snapshot.get("ut_bot_dir")
    ut_flip = indicators_snapshot.get("ut_bot_flip")
    smc_bias = indicators_snapshot.get("smc_bias")
    vp_poc = indicators_snapshot.get("vp_poc")

    if sqz_state == "FIRED_LONG":
        points += 10
        reasons.append("Squeeze Momentum fired BULLISH breakout out of low-volatility compression.")
    elif sqz_state == "FIRED_SHORT":
        points -= 10
        reasons.append("Squeeze Momentum fired BEARISH breakdown out of compression.")
    elif sqz_state == "BULLISH_EXPANSION":
        points += 5
    elif sqz_state == "BEARISH_EXPANSION":
        points -= 5

    if ut_flip == "BUY_FLIP":
        points += 8
        reasons.append("UT Bot ATR trailing stop triggered a fresh real-time BUY flip.")
    elif ut_flip == "SELL_FLIP":
        points -= 8
        reasons.append("UT Bot ATR trailing stop triggered a fresh real-time SELL flip.")
    elif ut_dir == 1:
        points += 4
    elif ut_dir == -1:
        points -= 4

    if smc_bias in ("BULLISH_BOS", "BULLISH_CHOCH"):
        points += 6
        reasons.append(f"Smart Money structure confirmed {smc_bias.replace('_', ' ')}.")
    elif smc_bias in ("BEARISH_BOS", "BEARISH_CHOCH"):
        points -= 6
        reasons.append(f"Smart Money structure confirmed {smc_bias.replace('_', ' ')}.")

    if vp_poc and last_close:
        if last_close > vp_poc and (vol_ratio or 1.0) >= 1.1:
            points += 4
            reasons.append(f"Price holding above Volume Profile POC ({vp_poc:.2f}) with institutional volume.")
        elif last_close < vp_poc and (vol_ratio or 1.0) >= 1.1:
            points -= 4

    if chandelier_long and last_close:
        reasons.append(f"Chandelier Trailing Stop (22, 3xATR): {chandelier_long:.2f} (protects locked-in upside).")

    hist_cnt = indicators_snapshot.get("hist_signal_count")
    hist_wr = indicators_snapshot.get("hist_win_rate_pct")
    hist_pf = indicators_snapshot.get("hist_profit_factor")
    if hist_cnt and hist_wr is not None:
        pf_txt = f" | Profit Factor {hist_pf:.2f}" if hist_pf is not None else ""
        reasons.append(f"Empirical Chart Edge ({hist_cnt} historical signals, 5-bar forward): {hist_wr:.1f}% Win Rate{pf_txt}.")

    if s1 is not None and r1 is not None:
        reasons.append(f"Pivot Levels — Support S1: {s1:.2f} | Resistance R1: {r1:.2f}.")

    # 7. 10-Year Historical Behaviour ML Model Edge (up to +/-14 pts)
    if ml_prediction and ml_prediction.get("available"):
        p_up = float(ml_prediction.get("prob_up_pct") or 50.0)
        e_ret = float(ml_prediction.get("expected_return_pct") or 0.0)
        yrs = ml_prediction.get("years_covered", 0)
        bars_n = ml_prediction.get("bars_trained", 0)
        oos_acc = ml_prediction.get("oos_accuracy_pct", 50.0)
        h_key = ml_prediction.get("active_horizon_key", "5d")
        if p_up >= 58.0 and e_ret > 0:
            points += 14
        elif p_up >= 54.0 and e_ret > 0:
            points += 8
        elif p_up <= 42.0 and e_ret < 0:
            points -= 14
        elif p_up <= 46.0 and e_ret < 0:
            points -= 8
        reasons.append(
            f"10-Year ML Behaviour Model ({yrs} yrs / {bars_n} daily bars · OOS Accuracy {oos_acc}%): "
            f"{p_up:.1f}% upward probability for {h_key} ({e_ret:+.2f}% expected return)."
        )

    score_100 = max(-100, min(100, round(points)))

    if score_100 >= 38:
        verdict_label = "STRONG BUY"
        stance = TradeStance.BUY
    elif score_100 >= 15:
        verdict_label = "BUY"
        stance = TradeStance.BUY
    elif score_100 <= -38:
        verdict_label = "STRONG SELL"
        stance = TradeStance.SELL
    elif score_100 <= -15:
        verdict_label = "SELL"
        stance = TradeStance.SELL
    else:
        verdict_label = "HOLD / WAIT"
        stance = TradeStance.HOLD

    bull_count = sum(1 for item in (scoreboard or []) if item.get("signal") == "Bullish")
    bear_count = sum(1 for item in (scoreboard or []) if item.get("signal") == "Bearish")
    neutral_count = sum(1 for item in (scoreboard or []) if item.get("signal") == "Neutral")

    return {
        "verdict_label": verdict_label,
        "stance": stance,
        "confluence_score": score_100,
        "bullish_count": bull_count,
        "bearish_count": bear_count,
        "neutral_count": neutral_count,
        "market_state": indicators_snapshot.get("market_state"),
        "hist_signal_count": hist_cnt,
        "hist_win_rate_pct": hist_wr,
        "hist_profit_factor": hist_pf,
        "reasons": reasons,
    }


def build_deterministic_quant_proposal(
    *,
    user_id: str,
    instrument: Instrument,
    horizon: AnalysisHorizon,
    indicators_snapshot: dict,
    news_summary: dict,
    scoreboard: list[dict] | None = None,
    fundamentals_snapshot: dict | None = None,
    ml_prediction: dict | None = None,
    account_equity: float = 100_000.0,
    cash_balance: float = 100_000.0,
    held_qty: float = 0.0,
    controls: TradingControls | None = None,
    account_currency: str = "INR",
    fx_snapshot: dict | None = None,
    sizing_mode: str = "risk_budget",
) -> tuple[TradeProposal, str, dict]:
    """Deterministic multi-factor + 10Y ML quantitative proposal (fallback & baseline)."""
    last_close = indicators_snapshot.get("last_close")
    atr14 = indicators_snapshot.get("atr14") or (last_close * 0.02 if last_close else None)

    verdict = compute_weighted_verdict(
        indicators_snapshot=indicators_snapshot,
        scoreboard=scoreboard,
        news_summary=news_summary,
        fundamentals_snapshot=fundamentals_snapshot,
        ml_prediction=ml_prediction,
    )

    stance: TradeStance = verdict["stance"]
    side: OrderSide | None = (
        OrderSide.BUY if stance == TradeStance.BUY else OrderSide.SELL if stance == TradeStance.SELL else None
    )
    confidence = round(min(0.95, max(0.30, 0.45 + abs(verdict["confluence_score"]) / 160.0)), 3)

    stop_loss = None
    take_profit = None
    if last_close and atr14 and side is not None:
        mult = 1.5 if horizon == AnalysisHorizon.INTRADAY else 2.0 if horizon == AnalysisHorizon.SWING else 3.0
        if side == OrderSide.BUY:
            stop_loss = round(max(instrument.tick_size, last_close - mult * atr14), 4)
            take_profit = round(last_close + mult * 1.8 * atr14, 4)
        else:
            stop_loss = round(last_close + mult * atr14, 4)
            take_profit = round(max(instrument.tick_size, last_close - mult * 1.8 * atr14), 4)
        verdict["reasons"].append(
            f"Risk Plan (1:1.8 R:R) — Entry ~{last_close:.2f}, Stop Loss {stop_loss:.2f}, Take Profit {take_profit:.2f}."
        )

    eff_controls = controls or TradingControls(user_id=user_id)
    action_plan = compute_trade_action_plan(
        instrument=instrument,
        horizon=horizon,
        stance_label=verdict["verdict_label"],
        confluence_score=verdict["confluence_score"],
        ml_pred=ml_prediction or {"available": False},
        last_close=last_close,
        stop_loss=stop_loss,
        take_profit=take_profit,
        indicators_snapshot=indicators_snapshot,
        account_equity=account_equity,
        cash_balance=cash_balance,
        held_qty=held_qty,
        controls=eff_controls,
        account_currency=account_currency,
        fx_snapshot=fx_snapshot,
        sizing_mode=sizing_mode,
    )
    verdict["action_plan"] = action_plan
    fx_ctx = action_plan.get("currency_context") or {}
    sym = fx_ctx.get("instrument_symbol", instrument.currency)
    if fx_ctx.get("instrument_currency") and fx_ctx.get("account_currency"):
        verdict["reasons"].append(
            f"Currency & Live Exchange Rate: Quoted in {fx_ctx['instrument_currency']} ({fx_ctx.get('instrument_currency_name', '')}) · "
            f"{fx_ctx.get('pair_label', '')}"
            + (
                f" · Capital Req {sym}{action_plan['capital_required']:,.2f} (≈ {fx_ctx['account_symbol']}{action_plan['capital_required_account']:,.2f} {fx_ctx['account_currency']})."
                if action_plan.get("capital_required_account") is not None and fx_ctx["instrument_currency"] != fx_ctx["account_currency"]
                else "."
            )
        )
    rec_qty = float(action_plan.get("recommended_quantity") or 0)
    verdict["reasons"].append(
        f"Position Size & Hold Plan: {action_plan['action']} | Hold: {action_plan['hold_duration']} | Short Selling: {action_plan['short_selling']['status']}."
    )

    rationale = (
        f"**{verdict['verdict_label']}** (Confluence Score: {verdict['confluence_score']:+d}/100 · "
        f"{verdict['bullish_count']} Bullish / {verdict['bearish_count']} Bearish / {verdict['neutral_count']} Neutral)\n\n"
        + "\n".join(f"- {r}" for r in verdict["reasons"])
        + "\n\n*Advisory only: human confirmation and Risk Engine checks are mandatory before any order.*"
    )

    suggested_qty = rec_qty if (side and rec_qty > 0) else (instrument.lot_size if side else None)

    proposal = TradeProposal(
        user_id=user_id,
        canonical_symbol=instrument.canonical_symbol,
        horizon=horizon,
        stance=stance,
        confidence=confidence,
        suggested_side=side,
        suggested_order_type=OrderType.LIMIT if last_close else OrderType.MARKET,
        suggested_quantity=suggested_qty,
        suggested_limit_price=round(last_close, 4) if (last_close and side) else None,
        stop_loss=stop_loss,
        take_profit=take_profit,
        rationale_md=rationale,
    )
    return proposal, "quant_10y_ml", verdict


async def generate_advisory_proposal(
    *,
    user_id: str,
    instrument: Instrument,
    horizon: AnalysisHorizon,
    indicators_snapshot: dict,
    fundamentals_snapshot: dict,
    news_summary: dict,
    scoreboard: list[dict] | None = None,
    ml_prediction: dict | None = None,
    account_equity: float = 100_000.0,
    cash_balance: float = 100_000.0,
    held_qty: float = 0.0,
    controls: TradingControls | None = None,
    account_currency: str = "INR",
    fx_snapshot: dict | None = None,
    sizing_mode: str = "risk_budget",
) -> tuple[TradeProposal, str, dict]:
    """Generate an advisory TradeProposal using configured free-tier AI or 10Y ML quant engine."""
    base_proposal, fallback_provider, verdict = build_deterministic_quant_proposal(
        user_id=user_id,
        instrument=instrument,
        horizon=horizon,
        indicators_snapshot=indicators_snapshot,
        news_summary=news_summary,
        scoreboard=scoreboard,
        fundamentals_snapshot=fundamentals_snapshot,
        ml_prediction=ml_prediction,
        account_equity=account_equity,
        cash_balance=cash_balance,
        held_qty=held_qty,
        controls=controls,
        account_currency=account_currency,
        fx_snapshot=fx_snapshot,
        sizing_mode=sizing_mode,
    )

    settings = get_settings()
    if settings.ai_provider == "none":
        return base_proposal, fallback_provider, verdict

    fx_ctx = (verdict.get("action_plan") or {}).get("currency_context") or {}
    prompt = (
        "You are an institutional quantitative analyst. Respond ONLY in strict JSON with keys: "
        '{"stance": "BUY|SELL|HOLD", "verdict_label": "STRONG BUY|BUY|HOLD / WAIT|SELL|STRONG SELL", "confidence": 0.0-1.0, "rationale_md": "concise markdown"}. '
        f"Instrument: {instrument.canonical_symbol} ({instrument.asset_class.value}, Currency: {instrument.currency} / {fx_ctx.get('instrument_symbol', instrument.currency)}). "
        f"FX Context: {fx_ctx.get('pair_label', '')} (Account Currency: {account_currency}). "
        f"Horizon: {horizon.value}. "
        f"Confluence: {verdict['confluence_score']}/100 ({verdict['bullish_count']} bullish, {verdict['bearish_count']} bearish). "
        f"Indicators: {json.dumps(indicators_snapshot)}. "
        f"Fundamentals: {json.dumps(fundamentals_snapshot.get('metrics', {}))}. "
        f"News sentiment: {news_summary.get('overall_sentiment')} ({news_summary.get('sentiment_score')}). "
        "Always refer to prices in the instrument's true currency and mention exchange rate impact when relevant. Do not invent any prices."
    )

    try:
        raw_text = ""
        provider_used = fallback_provider

        if settings.ai_provider == "gemini" and settings.gemini_api_key:
            url = (
                "https://generativelanguage.googleapis.com/v1beta/models/"
                f"gemini-2.0-flash:generateContent?key={settings.gemini_api_key}"
            )
            async with httpx.AsyncClient(timeout=12.0) as client:
                r = await client.post(url, json={"contents": [{"parts": [{"text": prompt}]}]})
                r.raise_for_status()
                raw_text = r.json()["candidates"][0]["content"]["parts"][0]["text"]
                provider_used = "gemini_free"

        elif settings.ai_provider == "groq" and settings.groq_api_key:
            async with httpx.AsyncClient(timeout=12.0) as client:
                r = await client.post(
                    "https://api.groq.com/openai/v1/chat/completions",
                    headers={"Authorization": f"Bearer {settings.groq_api_key}"},
                    json={
                        "model": "llama-3.1-8b-instant",
                        "messages": [{"role": "user", "content": prompt}],
                        "temperature": 0.2,
                    },
                )
                r.raise_for_status()
                raw_text = r.json()["choices"][0]["message"]["content"]
                provider_used = "groq_free"

        elif settings.ai_provider == "ollama":
            async with httpx.AsyncClient(timeout=15.0) as client:
                r = await client.post(
                    f"{settings.ollama_base_url.rstrip('/')}/api/generate",
                    json={"model": settings.ollama_model, "prompt": prompt, "stream": False},
                )
                r.raise_for_status()
                raw_text = r.json().get("response", "")
                provider_used = f"ollama:{settings.ollama_model}"

        if raw_text:
            cleaned = raw_text.strip().removeprefix("```json").removeprefix("```").removesuffix("```").strip()
            parsed = json.loads(cleaned)
            stance = TradeStance(parsed["stance"])
            conf = float(parsed["confidence"])
            base_proposal.stance = stance
            base_proposal.confidence = max(0.0, min(1.0, conf))
            base_proposal.suggested_side = (
                OrderSide.BUY if stance == TradeStance.BUY else OrderSide.SELL if stance == TradeStance.SELL else None
            )
            base_proposal.rationale_md = str(parsed["rationale_md"])
            if "verdict_label" in parsed:
                verdict["verdict_label"] = str(parsed["verdict_label"])
            return base_proposal, provider_used, verdict
    except Exception:
        pass

    return base_proposal, fallback_provider, verdict
