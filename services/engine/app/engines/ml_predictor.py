"""10-Year Historical Market Behaviour ML Trainer & Position Sizing / Short-Selling Engine."""

from __future__ import annotations

import math
from datetime import datetime, timezone

import numpy as np
import pandas as pd

from app.domain.models import AnalysisHorizon, AssetClass, DataStatus, Instrument, OHLCVBar, QuoteResponse, TradingControls
from app.engines.fx import build_currency_context, convert_currency
from app.engines.indicators import bars_to_dataframe

_HORIZON_BARS = {
    "1d": 1,
    "5d": 5,
    "10d": 10,
    "20d": 20,
}


def _sigmoid(z: np.ndarray) -> np.ndarray:
    z_clip = np.clip(z, -20.0, 20.0)
    return 1.0 / (1.0 + np.exp(-z_clip))


def sync_bars_with_live_quote(
    bars: list[OHLCVBar], quote: QuoteResponse | None
) -> list[OHLCVBar]:
    """Patch the latest candle (or append today's live candle) using verified real quote prices."""
    if not bars or quote is None:
        return list(bars)
    if quote.status not in (DataStatus.OK, DataStatus.DELAYED) or quote.price is None or quote.price <= 0:
        return list(bars)

    live_px = float(quote.price)
    q_ts = int(quote.as_of.timestamp()) if quote.as_of else int(datetime.now(timezone.utc).timestamp())
    out = list(bars)
    last = out[-1]
    last_date = datetime.fromtimestamp(int(last.time), tz=timezone.utc).date()
    q_date = datetime.fromtimestamp(q_ts, tz=timezone.utc).date()

    dh = float(quote.day_high) if quote.day_high and quote.day_high > 0 else live_px
    dl = float(quote.day_low) if quote.day_low and quote.day_low > 0 else live_px
    op = float(quote.open_price) if quote.open_price and quote.open_price > 0 else live_px
    vol = float(quote.volume) if quote.volume and quote.volume >= 0 else last.volume

    if q_date == last_date or abs(q_ts - int(last.time)) < 43200:
        out[-1] = last.model_copy(
            update={
                "close": round(live_px, 6),
                "high": round(max(float(last.high), live_px, dh), 6),
                "low": round(min(float(last.low), live_px, dl), 6),
                "volume": max(float(last.volume), vol),
            }
        )
    elif q_ts > int(last.time):
        out.append(
            OHLCVBar(
                time=q_ts,
                open=round(op, 6),
                high=round(max(op, live_px, dh), 6),
                low=round(min(op, live_px, dl), 6),
                close=round(live_px, 6),
                volume=vol,
            )
        )
    return out


def _fit_l2_logistic(X: np.ndarray, y: np.ndarray, reg: float = 10.0, steps: int = 14) -> np.ndarray:
    """Damped Newton-IRLS L2-regularized logistic regression with intercept in col 0."""
    n, d = X.shape
    Xb = np.hstack([np.ones((n, 1), dtype=float), X])
    w = np.zeros(d + 1, dtype=float)
    eye = np.eye(d + 1, dtype=float)
    eye[0, 0] = 0.0  # do not regularize intercept

    for _ in range(steps):
        p = _sigmoid(Xb @ w)
        weight = np.clip(p * (1.0 - p), 1e-6, 0.25)
        grad = Xb.T @ (p - y) + reg * (eye @ w)
        hess = (Xb.T * weight) @ Xb + reg * eye + 1e-6 * np.eye(d + 1)
        try:
            delta = np.linalg.solve(hess, grad)
        except np.linalg.LinAlgError:
            break
        w -= delta
        if float(np.max(np.abs(delta))) < 1e-5:
            break
    return w


def _fit_ridge(X: np.ndarray, y: np.ndarray, reg: float = 25.0) -> np.ndarray:
    """L2-regularized Ridge linear regression with intercept in col 0."""
    n, d = X.shape
    Xb = np.hstack([np.ones((n, 1), dtype=float), X])
    eye = np.eye(d + 1, dtype=float)
    eye[0, 0] = 0.0
    try:
        return np.linalg.solve(Xb.T @ Xb + reg * eye + 1e-6 * np.eye(d + 1), Xb.T @ y)
    except np.linalg.LinAlgError:
        return np.zeros(d + 1, dtype=float)


def _build_feature_matrix(df: pd.DataFrame) -> tuple[np.ndarray, list[str]]:
    close = df["close"].astype(float)
    high = df["high"].astype(float)
    low = df["low"].astype(float)
    volume = df["volume"].astype(float)

    ret_1 = close.pct_change(1).fillna(0.0)
    ret_3 = close.pct_change(3).fillna(0.0)
    ret_5 = close.pct_change(5).fillna(0.0)
    ret_10 = close.pct_change(10).fillna(0.0)
    ret_20 = close.pct_change(20).fillna(0.0)

    ema20 = close.ewm(span=20, adjust=False).mean()
    ema50 = close.ewm(span=50, adjust=False).mean()
    ema200 = close.ewm(span=200, adjust=False).mean()
    ema_spread = ((ema20 - ema50) / close.replace(0.0, np.nan)).fillna(0.0)
    dist_ema200 = ((close - ema200) / close.replace(0.0, np.nan)).fillna(0.0)

    delta = close.diff()
    gain = delta.clip(lower=0.0).ewm(alpha=1 / 14, min_periods=14, adjust=False).mean()
    loss = (-delta.clip(upper=0.0)).ewm(alpha=1 / 14, min_periods=14, adjust=False).mean()
    rs = gain / loss.replace(0.0, np.nan)
    rsi = (100.0 - 100.0 / (1.0 + rs)).fillna(50.0)
    rsi_norm = (rsi - 50.0) / 50.0

    macd_hist = close.ewm(span=12, adjust=False).mean() - close.ewm(span=26, adjust=False).mean()
    macd_hist = macd_hist - macd_hist.ewm(span=9, adjust=False).mean()
    macd_norm = (macd_hist / close.replace(0.0, np.nan)).fillna(0.0)

    sma20 = close.rolling(20).mean()
    std20 = close.rolling(20).std(ddof=0)
    zscore20 = ((close - sma20) / std20.replace(0.0, np.nan)).fillna(0.0).clip(-3.0, 3.0) / 3.0

    prev_c = close.shift(1)
    tr = pd.concat([(high - low).abs(), (high - prev_c).abs(), (low - prev_c).abs()], axis=1).max(axis=1)
    atr14 = tr.ewm(alpha=1 / 14, min_periods=14, adjust=False).mean()
    atr_pct = (atr14 / close.replace(0.0, np.nan)).fillna(0.02)

    vol_sma = volume.rolling(20).mean().replace(0.0, np.nan)
    vol_ratio = np.log1p((volume / vol_sma).fillna(1.0).clip(0.0, 10.0))

    months = pd.Series(
        [datetime.fromtimestamp(int(t), tz=timezone.utc).month for t in df["time"]],
        index=df.index,
        dtype=float,
    )
    month_sin = np.sin(2.0 * math.pi * months / 12.0)
    month_cos = np.cos(2.0 * math.pi * months / 12.0)

    cols = [
        ("1D Return", ret_1),
        ("3D Momentum", ret_3),
        ("5D Momentum", ret_5),
        ("10D Swing", ret_10),
        ("20D Trend", ret_20),
        ("EMA 20/50 Spread", ema_spread),
        ("Distance EMA 200", dist_ema200),
        ("RSI (14)", rsi_norm),
        ("MACD Momentum", macd_norm),
        ("Z-Score (20)", zscore20),
        ("ATR Volatility", atr_pct),
        ("Volume Surge", vol_ratio),
        ("Seasonal Sin", month_sin),
        ("Seasonal Cos", month_cos),
    ]
    mat = np.column_stack([s.to_numpy(dtype=float) for _, s in cols])
    mat = np.nan_to_num(mat, nan=0.0, posinf=0.0, neginf=0.0)
    return mat, [name for name, _ in cols]


def train_and_predict_10y(
    bars: list[OHLCVBar], requested_horizon: AnalysisHorizon = AnalysisHorizon.SWING
) -> dict:
    """Train walk-forward ML classifiers & return predictors over up to 10 years of real daily OHLCV."""
    df = bars_to_dataframe(bars)
    if df.empty or len(df) < 60:
        return {
            "available": False,
            "reason": "Need at least 60 daily bars to train historical behaviour model",
            "years_covered": 0.0,
            "bars_trained": len(df),
            "horizons": {},
        }

    ts_first = int(df["time"].iloc[0])
    ts_last = int(df["time"].iloc[-1])
    years_covered = round(max(0.1, (ts_last - ts_first) / (365.25 * 86400.0)), 2)

    X_all, feature_names = _build_feature_matrix(df)
    close = df["close"].to_numpy(dtype=float)
    x_live_raw = X_all[-1]

    warmup = 30 if len(df) >= 120 else 15
    horizon_results: dict[str, dict] = {}
    best_key = "5d"
    best_edge = -1.0

    for h_key, h_days in _HORIZON_BARS.items():
        if len(df) <= warmup + h_days + 25:
            continue

        valid_end = len(df) - h_days
        X_sub = X_all[warmup:valid_end]
        fwd_ret = (close[warmup + h_days : len(df)] - close[warmup:valid_end]) / np.maximum(
            close[warmup:valid_end], 1e-9
        )
        y_cls = (fwd_ret > 0.0).astype(float)

        split = max(20, int(0.8 * len(X_sub)))
        if len(X_sub) - split < 10:
            split = len(X_sub) - 10

        X_tr, y_cls_tr, y_ret_tr = X_sub[:split], y_cls[:split], fwd_ret[:split]
        X_te, y_cls_te, y_ret_te = X_sub[split:], y_cls[split:], fwd_ret[split:]

        mean = X_tr.mean(axis=0)
        std = X_tr.std(axis=0)
        std = np.where(std < 1e-8, 1.0, std)

        X_tr_z = np.clip((X_tr - mean) / std, -4.0, 4.0)
        X_te_z = np.clip((X_te - mean) / std, -4.0, 4.0)
        x_live_z = np.clip((x_live_raw - mean) / std, -4.0, 4.0)

        # Fit strictly on training slice for honest out-of-sample accuracy
        w_cls_oos = _fit_l2_logistic(X_tr_z, y_cls_tr)
        te_logits = w_cls_oos[0] + X_te_z @ w_cls_oos[1:]
        te_probs = _sigmoid(te_logits)
        te_preds = (te_probs >= 0.5).astype(float)
        oos_acc = float(np.mean(te_preds == y_cls_te)) * 100.0

        # Signed return capture if following predictions on test window
        dir_sign = np.where(te_probs >= 0.54, 1.0, np.where(te_probs <= 0.46, -1.0, 0.0))
        active_trades = int(np.sum(dir_sign != 0.0))
        oos_exp = (
            float(np.mean((dir_sign * y_ret_te)[dir_sign != 0.0])) * 100.0
            if active_trades > 0
            else 0.0
        )

        # Refit on full available history for real-time live inference on today's bar
        mean_full = X_sub.mean(axis=0)
        std_full = np.where(X_sub.std(axis=0) < 1e-8, 1.0, X_sub.std(axis=0))
        X_full_z = np.clip((X_sub - mean_full) / std_full, -4.0, 4.0)
        x_live_full_z = np.clip((x_live_raw - mean_full) / std_full, -4.0, 4.0)

        w_cls = _fit_l2_logistic(X_full_z, y_cls)
        w_reg = _fit_ridge(X_full_z, np.clip(fwd_ret, -0.35, 0.35))

        prob_up = float(_sigmoid(np.array([w_cls[0] + float(x_live_full_z @ w_cls[1:])]))[0]) * 100.0
        exp_ret = float(w_reg[0] + float(x_live_full_z @ w_reg[1:])) * 100.0
        live_spot_px = float(close[-1])
        pred_price = round(live_spot_px * (1.0 + exp_ret / 100.0), 4)

        sig = "BULLISH" if (prob_up >= 55.0 and exp_ret > 0) else "BEARISH" if (prob_up <= 45.0 and exp_ret < 0) else "NEUTRAL"
        edge_score = (abs(prob_up - 50.0) / 50.0) * max(0.2, oos_acc / 100.0) * (1.0 + max(0.0, oos_exp))

        if h_key == "1d" and requested_horizon == AnalysisHorizon.INTRADAY:
            edge_score *= 1.25
        elif h_key in ("5d", "10d") and requested_horizon == AnalysisHorizon.SWING:
            edge_score *= 1.15
        elif h_key == "20d" and requested_horizon == AnalysisHorizon.LONG_TERM:
            edge_score *= 1.25

        if edge_score > best_edge:
            best_edge = edge_score
            best_key = h_key

        # Top 3 feature contributions for today's prediction
        contribs = [(feature_names[j], float(w_cls[j + 1] * x_live_full_z[j])) for j in range(len(feature_names))]
        contribs.sort(key=lambda item: abs(item[1]), reverse=True)
        top_drivers = [f"{name} ({val:+.2f})" for name, val in contribs[:3]]

        horizon_results[h_key] = {
            "days": h_days,
            "prob_up_pct": round(prob_up, 1),
            "expected_return_pct": round(exp_ret, 2),
            "predicted_price": pred_price,
            "oos_accuracy_pct": round(oos_acc, 1),
            "oos_expectancy_pct": round(oos_exp, 2),
            "signal": sig,
            "top_drivers": top_drivers,
        }

    if not horizon_results:
        return {
            "available": False,
            "reason": "Not enough valid historical samples after indicator warmup",
            "years_covered": years_covered,
            "bars_trained": len(df),
            "horizons": {},
        }

    primary = horizon_results.get(best_key) or next(iter(horizon_results.values()))
    p_up = primary["prob_up_pct"]
    e_ret = primary["expected_return_pct"]
    live_spot = round(float(close[-1]), 4)

    if p_up >= 58.0 and e_ret > 0.3:
        pred_regime = "Bullish Expansion"
    elif p_up <= 42.0 and e_ret < -0.3:
        pred_regime = "Bearish Breakdown"
    else:
        pred_regime = "Neutral / Mean-Reverting"

    hold_labels = {
        "1d": "1–3 Trading Days (Intraday / Momentum Scalp)",
        "5d": "5–10 Trading Days (~1–2 Weeks Swing)",
        "10d": "10–15 Trading Days (~2–3 Weeks Positional)",
        "20d": "20–45 Trading Days (~1–2 Months Positional)",
    }
    optimal_hold_label = (
        "Wait / Cash — No High-Conviction Edge"
        if abs(p_up - 50.0) < 4.5
        else hold_labels.get(best_key, "5–10 Trading Days")
    )

    return {
        "available": True,
        "years_covered": years_covered,
        "bars_trained": len(df),
        "live_spot": live_spot,
        "live_bar_iso": datetime.fromtimestamp(ts_last, tz=timezone.utc).isoformat(),
        "active_horizon_key": best_key,
        "prob_up_pct": p_up,
        "expected_return_pct": e_ret,
        "predicted_target_price": primary["predicted_price"],
        "oos_accuracy_pct": primary["oos_accuracy_pct"],
        "predicted_regime": pred_regime,
        "optimal_hold_duration": optimal_hold_label,
        "feature_drivers": primary["top_drivers"],
        "horizons": horizon_results,
    }


def train_and_predict_intraday(
    bars_15m: list[OHLCVBar], live_price: float | None = None
) -> dict:
    """Real-time walk-forward ML prediction on live 15m exchange candles (next 1h & 4h session)."""
    work_bars = list(bars_15m or [])
    if work_bars and live_price is not None and live_price > 0:
        last_b = work_bars[-1]
        lp = float(live_price)
        work_bars[-1] = last_b.model_copy(
            update={
                "close": round(lp, 6),
                "high": round(max(float(last_b.high), lp), 6),
                "low": round(min(float(last_b.low), lp), 6),
            }
        )

    df = bars_to_dataframe(work_bars)
    if df.empty or len(df) < 45:
        return {
            "available": False,
            "reason": "Need at least 45 real 15m candles for live intraday ML prediction",
            "bars_trained": len(df),
            "horizons": {},
        }

    X_all, feature_names = _build_feature_matrix(df)
    close = df["close"].to_numpy(dtype=float)
    x_live_raw = X_all[-1]
    live_spot = round(float(close[-1]), 4)
    ts_last = int(df["time"].iloc[-1])

    warmup = 15
    intraday_steps = {"1h": ("Next 1 Hour (4×15m)", 4), "4h": ("Next 4 Hours (16×15m)", 16)}
    horizons: dict[str, dict] = {}
    best_key = "1h"
    best_edge = -1.0

    for h_key, (h_label, step_bars) in intraday_steps.items():
        if len(df) <= warmup + step_bars + 18:
            continue
        valid_end = len(df) - step_bars
        X_sub = X_all[warmup:valid_end]
        fwd_ret = (close[warmup + step_bars : len(df)] - close[warmup:valid_end]) / np.maximum(
            close[warmup:valid_end], 1e-9
        )
        y_cls = (fwd_ret > 0.0).astype(float)

        split = max(14, int(0.78 * len(X_sub)))
        if len(X_sub) - split < 6:
            split = len(X_sub) - 6
        X_tr, y_cls_tr = X_sub[:split], y_cls[:split]
        X_te, y_cls_te = X_sub[split:], y_cls[split:]

        mean_tr = X_tr.mean(axis=0)
        std_tr = np.where(X_tr.std(axis=0) < 1e-8, 1.0, X_tr.std(axis=0))
        X_tr_z = np.clip((X_tr - mean_tr) / std_tr, -4.0, 4.0)
        X_te_z = np.clip((X_te - mean_tr) / std_tr, -4.0, 4.0)

        w_oos = _fit_l2_logistic(X_tr_z, y_cls_tr, reg=12.0)
        te_probs = _sigmoid(w_oos[0] + X_te_z @ w_oos[1:])
        oos_acc = float(np.mean((te_probs >= 0.5).astype(float) == y_cls_te)) * 100.0

        mean_full = X_sub.mean(axis=0)
        std_full = np.where(X_sub.std(axis=0) < 1e-8, 1.0, X_sub.std(axis=0))
        X_full_z = np.clip((X_sub - mean_full) / std_full, -4.0, 4.0)
        x_live_z = np.clip((x_live_raw - mean_full) / std_full, -4.0, 4.0)

        w_cls = _fit_l2_logistic(X_full_z, y_cls, reg=12.0)
        w_reg = _fit_ridge(X_full_z, np.clip(fwd_ret, -0.10, 0.10), reg=30.0)

        prob_up = float(_sigmoid(np.array([w_cls[0] + float(x_live_z @ w_cls[1:])]))[0]) * 100.0
        exp_ret = float(w_reg[0] + float(x_live_z @ w_reg[1:])) * 100.0
        pred_px = round(live_spot * (1.0 + exp_ret / 100.0), 4)
        sig = "BULLISH" if (prob_up >= 54.0 and exp_ret > 0) else "BEARISH" if (prob_up <= 46.0 and exp_ret < 0) else "NEUTRAL"

        contribs = [(feature_names[j], float(w_cls[j + 1] * x_live_z[j])) for j in range(len(feature_names))]
        contribs.sort(key=lambda item: abs(item[1]), reverse=True)
        top_drivers = [f"{name} ({val:+.2f})" for name, val in contribs[:3]]

        edge = abs(prob_up - 50.0) * max(0.3, oos_acc / 100.0)
        if edge > best_edge:
            best_edge = edge
            best_key = h_key

        horizons[h_key] = {
            "label": h_label,
            "bars_ahead": step_bars,
            "prob_up_pct": round(prob_up, 1),
            "expected_return_pct": round(exp_ret, 2),
            "predicted_price": pred_px,
            "oos_accuracy_pct": round(oos_acc, 1),
            "signal": sig,
            "top_drivers": top_drivers,
        }

    if not horizons:
        return {
            "available": False,
            "reason": "Not enough 15m candles after warmup for intraday prediction",
            "bars_trained": len(df),
            "horizons": {},
        }

    prim = horizons.get(best_key) or next(iter(horizons.values()))
    return {
        "available": True,
        "timeframe": "15m",
        "bars_trained": len(df),
        "live_spot": live_spot,
        "live_bar_iso": datetime.fromtimestamp(ts_last, tz=timezone.utc).isoformat(),
        "active_key": best_key,
        "signal": prim["signal"],
        "prob_up_pct": prim["prob_up_pct"],
        "expected_return_pct": prim["expected_return_pct"],
        "predicted_price": prim["predicted_price"],
        "oos_accuracy_pct": prim["oos_accuracy_pct"],
        "top_drivers": prim["top_drivers"],
        "horizons": horizons,
    }


def _snap_to_lot(qty: float, lot_size: float) -> float:
    if lot_size <= 0:
        return max(0.0, round(qty, 4))
    lots = math.floor(qty / lot_size)
    if lots <= 0:
        return 0.0
    snapped = lots * lot_size
    return float(int(snapped)) if abs(snapped - round(snapped)) < 1e-6 else round(snapped, 6)


def compute_trade_action_plan(
    *,
    instrument: Instrument,
    horizon: AnalysisHorizon,
    stance_label: str,
    confluence_score: int,
    ml_pred: dict,
    last_close: float | None,
    stop_loss: float | None,
    take_profit: float | None,
    indicators_snapshot: dict,
    account_equity: float,
    cash_balance: float,
    held_qty: float,
    controls: TradingControls,
    account_currency: str = "INR",
    fx_snapshot: dict | None = None,
    sizing_mode: str = "risk_budget",
) -> dict:
    """Compute FX-converted BUY/SELL/SHORT quantity, holding time, and short-selling guidance."""
    lot = float(instrument.lot_size or 1.0)
    zscore = indicators_snapshot.get("zscore20")
    rsi = indicators_snapshot.get("rsi14")
    chop = indicators_snapshot.get("chop14")
    ml_prob = ml_pred.get("prob_up_pct") if ml_pred.get("available") else None
    ml_ret = ml_pred.get("expected_return_pct") if ml_pred.get("available") else None
    fx_ctx = build_currency_context(instrument.currency, account_currency, fx_snapshot)

    # Default fallbacks if price missing
    if not last_close or last_close <= 0:
        return {
            "action": "HOLD / WAIT",
            "recommended_quantity": 0,
            "capital_required": 0.0,
            "capital_required_account": None,
            "capital_required_usd": None,
            "portfolio_allocation_pct": 0.0,
            "max_loss_at_sl": 0.0,
            "max_loss_account": None,
            "expected_profit_at_tp": 0.0,
            "expected_profit_account": None,
            "hold_duration": "Wait for valid market quote",
            "currency_context": fx_ctx,
            "short_selling": {
                "status": "NOT RECOMMENDED",
                "verdict": "Market price unavailable.",
            },
        }

    # Short selling analysis
    is_derivative_or_fx = instrument.asset_class in (
        AssetClass.FUTURE,
        AssetClass.FOREX,
        AssetClass.CRYPTO,
        AssetClass.OPTION,
    )
    bearish_setup = (confluence_score <= -18) and (ml_prob is None or ml_prob <= 46.0)
    oversold_squeeze_risk = (zscore is not None and zscore <= -1.8) or (rsi is not None and rsi <= 30.0)

    if stance_label.endswith("BUY") or confluence_score >= 12 or (ml_prob is not None and ml_prob >= 55.0):
        short_status = "NO — DO NOT SHORT"
        short_verdict = (
            "Trend aur 10-year ML bias bullish/positive hai — short selling karne par heavy squeeze loss risk rahega."
        )
    elif bearish_setup and oversold_squeeze_risk:
        short_status = "CAUTION — HIGH BOUNCE RISK"
        short_verdict = (
            "Chart bearish hai par RSI/Z-Score oversold zone mein hai; short selling se bounce trap ho sakta hai — pullback bounce par hi short sochein."
        )
    elif bearish_setup:
        if is_derivative_or_fx:
            short_status = "YES — SHORT SELL PERMITTED"
            short_verdict = (
                f"Multi-factor bearish confluence ({confluence_score}/100) + negative ML outlook ({ml_prob or '—'}% up prob). "
                "Futures/FX/Crypto margin short with strict Stop Loss consider kiya ja sakta hai."
            )
        else:
            short_status = "INTRADAY ONLY (NO OVERNIGHT CASH SHORT)"
            short_verdict = (
                "Technicals & 10Y ML bearish hain, lekin NSE/BSE/Cash Equity mein overnight delivery short selling allowed nahi hoti — "
                "sirf intraday MIS ya F&O put/futures ke through short kiya ja sakta hai."
            )
    else:
        short_status = "NO — WAIT FOR BREAKDOWN"
        short_verdict = "Setup mixed/neutral hai; low-edge sideways market mein short selling avoid karein."

    # Convert account capital & risk caps into the instrument's native currency using live FX rate
    rate_acct_to_inst = fx_ctx.get("rate_account_to_inst") or 1.0
    rate_inst_to_acct = fx_ctx.get("rate_inst_to_account") or 1.0
    eff_equity_inst = account_equity * rate_acct_to_inst
    eff_cash_inst = cash_balance * rate_acct_to_inst
    eff_max_order_inst = float(controls.max_order_notional) * rate_acct_to_inst

    max_pos_val = eff_equity_inst * (float(controls.max_position_pct) / 100.0)
    max_order_val = min(eff_max_order_inst, max_pos_val, eff_cash_inst)
    risk_budget = eff_equity_inst * 0.015  # 1.5% capital risk per trade

    risk_per_unit = abs(last_close - stop_loss) if stop_loss and stop_loss > 0 else last_close * 0.025
    risk_per_unit = max(risk_per_unit, last_close * 0.005)
    reward_per_unit = abs(take_profit - last_close) if take_profit and take_profit > 0 else risk_per_unit * 1.8

    is_buy = stance_label.endswith("BUY")
    is_sell = stance_label.endswith("SELL")

    # Institutional Kelly Criterion Sizing Analytics (calibrated win probability + payoff R:R)
    payoff_ratio = max(0.25, reward_per_unit / max(risk_per_unit, 1e-6))
    if ml_prob is not None:
        raw_p = (ml_prob / 100.0) if not is_sell else ((100.0 - ml_prob) / 100.0)
        # Shrink slightly with confluence signal strength so noisy ML doesn't oversize
        win_prob = min(0.72, max(0.35, 0.7 * raw_p + 0.3 * (0.5 + min(abs(confluence_score), 80) / 400.0)))
    else:
        win_prob = min(0.68, max(0.42, 0.50 + abs(confluence_score) / 320.0))

    kelly_full_raw = max(0.0, ((win_prob * payoff_ratio) - (1.0 - win_prob)) / payoff_ratio)
    kelly_half_raw = 0.5 * kelly_full_raw
    # Regime dampener if market is choppy
    chop_dampener = 0.5 if (chop is not None and chop >= 61.8) else 1.0
    max_pos_frac = float(controls.max_position_pct) / 100.0
    kelly_capped_frac = min(max_pos_frac, kelly_half_raw * chop_dampener)

    use_half_kelly = sizing_mode == "half_kelly"
    kelly_analysis = {
        "sizing_mode": "half_kelly" if use_half_kelly else "risk_budget",
        "win_prob_pct": round(win_prob * 100.0, 1),
        "payoff_ratio": round(payoff_ratio, 2),
        "kelly_full_pct": round(kelly_full_raw * 100.0, 2),
        "half_kelly_pct": round(kelly_capped_frac * 100.0, 2),
        "chop_dampener": chop_dampener,
    }

    if is_buy:
        already_val = max(0.0, held_qty) * last_close
        remaining_pos_cap = max(0.0, max_pos_val - already_val)
        budget_cap = min(max_order_val, remaining_pos_cap)
        if use_half_kelly:
            kelly_notional = eff_equity_inst * kelly_capped_frac
            raw_qty = min(kelly_notional, budget_cap) / last_close
        else:
            raw_qty = min(risk_budget / risk_per_unit, budget_cap / last_close)
        rec_qty = _snap_to_lot(raw_qty, lot)
        if rec_qty <= 0 and budget_cap >= lot * last_close and (not use_half_kelly or kelly_capped_frac > 0):
            rec_qty = lot
        action_str = f"BUY {int(rec_qty) if rec_qty == int(rec_qty) else rec_qty} UNITS" if rec_qty > 0 else "HOLD (Max Position/Cash Cap Reached)"
    elif is_sell and held_qty > 0:
        rec_qty = _snap_to_lot(held_qty, lot) or held_qty
        action_str = f"SELL {int(rec_qty) if rec_qty == int(rec_qty) else rec_qty} HELD UNITS (Book Profit / Exit)"
    elif is_sell:
        raw_short_qty = min((eff_equity_inst * 0.01) / risk_per_unit, (eff_equity_inst * 0.08) / last_close)
        rec_qty = _snap_to_lot(raw_short_qty, lot)
        if is_derivative_or_fx:
            action_str = f"SHORT SELL {int(rec_qty) if rec_qty == int(rec_qty) else rec_qty} UNITS (Strict SL)"
        else:
            action_str = "AVOID BUY / INTRADAY SHORT ONLY (Hold 0 Cash Equity)"
    else:
        rec_qty = 0.0
        action_str = "HOLD / STAY IN CASH (Wait for Clear Signal)"

    cap_req = round(rec_qty * last_close, 2)
    cap_req_acct = round(cap_req * rate_inst_to_acct, 2) if fx_ctx.get("rate_inst_to_account") is not None else None
    cap_req_usd = convert_currency(cap_req, instrument.currency, "USD", fx_snapshot)
    alloc_pct = (
        round(((cap_req_acct if cap_req_acct is not None else cap_req) / account_equity * 100.0), 2)
        if account_equity > 0
        else 0.0
    )
    max_loss = round(rec_qty * risk_per_unit, 2)
    max_loss_acct = round(max_loss * rate_inst_to_acct, 2) if fx_ctx.get("rate_inst_to_account") is not None else None
    exp_profit = round(rec_qty * reward_per_unit, 2)
    exp_profit_acct = round(exp_profit * rate_inst_to_acct, 2) if fx_ctx.get("rate_inst_to_account") is not None else None

    if chop is not None and chop >= 61.8 and abs(confluence_score) < 35:
        hold_str = "Wait (Choppy Range — Hold off until Choppiness < 50)"
    elif ml_pred.get("available"):
        hold_str = str(ml_pred.get("optimal_hold_duration") or "5–10 Trading Days")
    else:
        hold_str = (
            "Intraday (Same-Day Exit)"
            if horizon == AnalysisHorizon.INTRADAY
            else "5–15 Trading Days (Swing)"
            if horizon == AnalysisHorizon.SWING
            else "1–3 Months (Positional)"
        )

    return {
        "action": action_str,
        "recommended_quantity": rec_qty,
        "held_quantity": held_qty,
        "capital_required": cap_req,
        "capital_required_account": cap_req_acct,
        "capital_required_usd": cap_req_usd,
        "portfolio_allocation_pct": alloc_pct,
        "max_loss_at_sl": max_loss,
        "max_loss_account": max_loss_acct,
        "expected_profit_at_tp": exp_profit,
        "expected_profit_account": exp_profit_acct,
        "ml_expected_return_pct": ml_ret,
        "hold_duration": hold_str,
        "currency_context": fx_ctx,
        "kelly_analysis": kelly_analysis,
        "short_selling": {
            "status": short_status,
            "verdict": short_verdict,
        },
    }
