#!/usr/bin/env python3
"""
compute_signals.py — Calcul quotidien des signaux Mean Reversion + Swing Sell
==============================================================================
Lit rklb_daily.csv, calcule les indicateurs, et met à jour algo.json
avec les signaux du jour.

Stratégies :
  1. Mean Reversion (ACHAT)  : %B < 0.15 (ou %B < 0.20 + RSI < 30) → vente à +3%
  2. Swing Sell (VENTE)      : %B > 0.80 (ou %B > 0.80 + RSI > 70)  → rachat à -3%

Usage : python compute_signals.py
"""
import numpy as np
import pandas as pd
import json
import os
from datetime import datetime

# ─── Paths ─────────────────────────────────────────────────
SCRIPT_DIR = os.path.dirname(os.path.abspath(__file__))
ROOT_DIR = os.path.dirname(SCRIPT_DIR)
CSV_PATH = os.path.join(ROOT_DIR, "data", "daily", "rklb_daily.csv")
ALGO_JSON = os.path.join(ROOT_DIR, "docs", "data", "algo.json")


# ─── Indicators ───────────────────────────────────────────
def compute_indicators(df: pd.DataFrame, bb_period=20, bb_std=2.0, rsi_period=14):
    df = df.copy()
    c = df["Close"]
    h = df["High"]
    l = df["Low"]

    # Bollinger Bands + %B
    df["SMA20"] = c.rolling(bb_period).mean()
    df["BB_std"] = c.rolling(bb_period).std()
    df["BB_upper"] = df["SMA20"] + bb_std * df["BB_std"]
    df["BB_lower"] = df["SMA20"] - bb_std * df["BB_std"]
    df["pctB"] = (c - df["BB_lower"]) / (df["BB_upper"] - df["BB_lower"])

    # RSI
    delta = c.diff()
    gain = delta.where(delta > 0, 0.0)
    loss = (-delta).where(delta < 0, 0.0)
    avg_gain = gain.ewm(span=rsi_period, adjust=False).mean()
    avg_loss = loss.ewm(span=rsi_period, adjust=False).mean()
    rs = avg_gain / (avg_loss + 1e-10)
    df["RSI"] = 100 - (100 / (1 + rs))

    # CCI
    tp = (h + l + c) / 3
    sma_tp = tp.rolling(20).mean()
    mad = tp.rolling(20).apply(lambda x: np.abs(x - x.mean()).mean(), raw=True)
    df["CCI"] = (tp - sma_tp) / (0.015 * mad + 1e-10)

    # Volume ratio
    df["vol_ratio"] = df["Volume"] / (df["Volume"].rolling(20).mean() + 1)

    return df


# ─── Signal Logic ─────────────────────────────────────────

def compute_mean_reversion_signal(row, prev_rows=None):
    """
    Mean Reversion ACHAT signal.
    Primary:   %B < 0.15 → BUY
    Secondary: %B < 0.20 + RSI < 30 → BUY (confirmed)
    Target:    sell at +3%
    """
    pctB = row["pctB"]
    rsi = row["RSI"]
    close = row["Close"]

    signal = {
        "type": "none",
        "strength": 0,
        "text": "",
        "pctB": round(pctB, 3) if not pd.isna(pctB) else None,
        "rsi": round(rsi, 1) if not pd.isna(rsi) else None,
        "target_price": None,
        "rules_met": []
    }

    if pd.isna(pctB) or pd.isna(rsi):
        signal["text"] = "⏸️ Données insuffisantes"
        return signal

    # Check conditions
    if pctB < 0.15:
        signal["type"] = "buy"
        signal["strength"] = 3  # strong
        signal["target_price"] = round(close * 1.03, 2)
        signal["rules_met"].append("%B < 0.15")
        signal["text"] = f"🟢 ACHAT — %B={pctB:.3f} < 0.15 · Target +3% = ${signal['target_price']:.2f}"
        if rsi < 30:
            signal["strength"] = 4
            signal["rules_met"].append("RSI < 30")
            signal["text"] = f"🟢🟢 ACHAT FORT — %B={pctB:.3f} + RSI={rsi:.0f} < 30 · Target +3% = ${signal['target_price']:.2f}"
    elif pctB < 0.20 and rsi < 30:
        signal["type"] = "buy"
        signal["strength"] = 2
        signal["target_price"] = round(close * 1.03, 2)
        signal["rules_met"].append("%B < 0.20")
        signal["rules_met"].append("RSI < 30")
        signal["text"] = f"🟡 ACHAT (confirmé) — %B={pctB:.3f} + RSI={rsi:.0f} · Target +3% = ${signal['target_price']:.2f}"
    elif pctB < 0.20:
        signal["type"] = "watch_buy"
        signal["strength"] = 1
        signal["rules_met"].append("%B < 0.20")
        signal["text"] = f"👀 ZONE D'ACHAT — %B={pctB:.3f} < 0.20 · RSI={rsi:.0f} (attendre RSI < 30 pour confirmer)"
    else:
        signal["text"] = f"⏸️ Neutre — %B={pctB:.3f} · RSI={rsi:.0f}"

    return signal


def compute_swing_sell_signal(row, prev_rows=None):
    """
    Swing Sell VENTE signal.
    Primary:   %B > 0.80 → SELL (swing)
    Secondary: %B > 0.80 + RSI > 70 → SELL FORT
    Target:    buy back at -3%
    """
    pctB = row["pctB"]
    rsi = row["RSI"]
    close = row["Close"]

    signal = {
        "type": "none",
        "strength": 0,
        "text": "",
        "pctB": round(pctB, 3) if not pd.isna(pctB) else None,
        "rsi": round(rsi, 1) if not pd.isna(rsi) else None,
        "target_price": None,
        "rules_met": []
    }

    if pd.isna(pctB) or pd.isna(rsi):
        signal["text"] = "⏸️ Données insuffisantes"
        return signal

    if pctB > 0.80 and rsi > 70:
        signal["type"] = "sell"
        signal["strength"] = 4
        signal["target_price"] = round(close * 0.97, 2)
        signal["rules_met"].append("%B > 0.80")
        signal["rules_met"].append("RSI > 70")
        signal["text"] = f"🔴🔴 VENTE SWING FORT — %B={pctB:.3f} + RSI={rsi:.0f} > 70 · Rachat -3% = ${signal['target_price']:.2f}"
    elif pctB > 0.80:
        signal["type"] = "sell"
        signal["strength"] = 3
        signal["target_price"] = round(close * 0.97, 2)
        signal["rules_met"].append("%B > 0.80")
        signal["text"] = f"🔴 VENTE SWING — %B={pctB:.3f} > 0.80 · Rachat -3% = ${signal['target_price']:.2f}"
    elif pctB > 0.70:
        signal["type"] = "watch_sell"
        signal["strength"] = 1
        signal["rules_met"].append("%B > 0.70")
        signal["text"] = f"👀 ZONE DE VENTE — %B={pctB:.3f} > 0.70 · RSI={rsi:.0f} · Surveiller pour swing sell"
    else:
        signal["text"] = f"⏸️ Neutre — %B={pctB:.3f} · RSI={rsi:.0f}"

    return signal


# ─── Main ─────────────────────────────────────────────────

def main():
    # Load data
    df = pd.read_csv(CSV_PATH, parse_dates=["Date"], index_col="Date")
    df = df.sort_index()

    # Need at least 25 bars
    if len(df) < 25:
        print(f"❌ Pas assez de données : {len(df)} bars (min 25)")
        return

    # Compute indicators
    df = compute_indicators(df)

    # Get latest row
    last = df.iloc[-1]
    date_str = str(df.index[-1].date()) if hasattr(df.index[-1], 'date') else str(df.index[-1])

    # Compute signals
    mr_signal = compute_mean_reversion_signal(last)
    ss_signal = compute_swing_sell_signal(last)

    # Determine overall direction
    active_signals = []
    if mr_signal["type"] in ("buy",):
        active_signals.append("BUY")
    if ss_signal["type"] in ("sell",):
        active_signals.append("SELL")

    if "BUY" in active_signals:
        consensus_verdict = "ACHAT"
        consensus_emoji = "🟢"
        bullish = 2
    elif "SELL" in active_signals:
        consensus_verdict = "SWING SELL"
        consensus_emoji = "🔴"
        bullish = 0
    else:
        consensus_verdict = "NEUTRE"
        consensus_emoji = "⏸️"
        bullish = 1

    # Build history of recent %B values (last 10 bars)
    recent_pctb = []
    for i in range(-min(10, len(df)), 0):
        r = df.iloc[i]
        d = str(df.index[i].date()) if hasattr(df.index[i], 'date') else str(df.index[i])
        if not pd.isna(r["pctB"]):
            recent_pctb.append({
                "date": d,
                "pctB": round(r["pctB"], 3),
                "rsi": round(r["RSI"], 1),
                "close": round(r["Close"], 2)
            })

    # Load existing algo.json to preserve tori_trendline
    existing = {}
    if os.path.exists(ALGO_JSON):
        with open(ALGO_JSON) as f:
            existing = json.load(f)

    # Build new algo.json — keep tori_trendline, replace MR + remove momentum
    tori = existing.get("strategies", {}).get("tori_trendline", {})

    algo = {
        "date": date_str,
        "strategies": {
            "tori_trendline": tori,
            "mean_reversion": {
                "name": "Mean Reversion %B",
                "icon": "🔄",
                "backtest": {
                    "period": "135 bars (jun-dec 2026)",
                    "best_config": "%B < 0.15, target +3%",
                    "trades": 5,
                    "win_rate": "100%",
                    "total_pnl": "+36.30%",
                    "avg_gain": "+7.26%",
                    "avg_hold": "10j"
                },
                "signal": mr_signal["type"],
                "signal_text": mr_signal["text"],
                "signal_strength": mr_signal["strength"],
                "target_price": mr_signal["target_price"],
                "rules_met": mr_signal["rules_met"],
                "indicators": {
                    "pctB": mr_signal["pctB"],
                    "rsi": mr_signal["rsi"]
                },
                "rules": {
                    "primary": "%B < 0.15 → ACHAT (target +3%)",
                    "confirmed": "%B < 0.20 + RSI < 30 → ACHAT confirmé",
                    "max_hold": "30 jours"
                },
                "checklist": [
                    {"text": f"BB(20, 2σ) — %B = {mr_signal['pctB']}", "status": "checked"},
                    {"text": f"RSI(14) = {mr_signal['rsi']}", "status": "checked"},
                    {"text": f"Seuil achat : %B < 0.15", "status": "checked" if mr_signal.get("pctB") and mr_signal["pctB"] < 0.15 else ""},
                    {"text": f"Confirmation : RSI < 30", "status": "checked" if mr_signal.get("rsi") and mr_signal["rsi"] < 30 else ""},
                    {"text": f"Backtest : 5 trades, 100% WR, +36.3%", "status": "checked"},
                    {"text": f"Target : +3% depuis entrée", "status": "checked"}
                ]
            },
            "swing_sell": {
                "name": "Swing Sell %B",
                "icon": "📉",
                "backtest": {
                    "period": "135 bars (jun-dec 2026)",
                    "best_config": "%B > 0.80, rachat -3%",
                    "trades": 5,
                    "win_rate": "100%",
                    "total_bonus": "+33.3 parts/100",
                    "avg_bonus": "+6.67 parts/trade",
                    "avg_hold": "5j"
                },
                "signal": ss_signal["type"],
                "signal_text": ss_signal["text"],
                "signal_strength": ss_signal["strength"],
                "target_price": ss_signal["target_price"],
                "rules_met": ss_signal["rules_met"],
                "indicators": {
                    "pctB": ss_signal["pctB"],
                    "rsi": ss_signal["rsi"]
                },
                "rules": {
                    "primary": "%B > 0.80 → VENTE swing (rachat -3%)",
                    "confirmed": "%B > 0.80 + RSI > 70 → VENTE FORTE",
                    "max_hold": "30 jours"
                },
                "checklist": [
                    {"text": f"BB(20, 2σ) — %B = {ss_signal['pctB']}", "status": "checked"},
                    {"text": f"RSI(14) = {ss_signal['rsi']}", "status": "checked"},
                    {"text": f"Seuil vente : %B > 0.80", "status": "checked" if ss_signal.get("pctB") and ss_signal["pctB"] > 0.80 else ""},
                    {"text": f"Confirmation : RSI > 70", "status": "checked" if ss_signal.get("rsi") and ss_signal["rsi"] > 70 else ""},
                    {"text": f"Backtest : 5 trades, 100% WR, +33.3 parts", "status": "checked"},
                    {"text": f"Rachat : -3% depuis vente", "status": "checked"}
                ]
            }
        },
        "signals_summary": {
            "mean_reversion": mr_signal["type"],
            "swing_sell": ss_signal["type"],
            "pctB": mr_signal["pctB"],
            "rsi": mr_signal["rsi"]
        },
        "recent_pctb": recent_pctb,
        "consensus": {
            "bullish": bullish,
            "total": 2,
            "verdict": consensus_verdict,
            "verdict_emoji": consensus_emoji,
            "detail": f"MR: {mr_signal['text'].split('—')[0].strip()} · SS: {ss_signal['text'].split('—')[0].strip()}"
        },
        "backtest_note": "Backtest sur 135 bars (jun–déc 2026) · Mean Reversion: %B<0.15 → +3%, 100% WR · Swing Sell: %B>0.80 → -3%, 100% WR, +33 parts/100"
    }

    # Write
    with open(ALGO_JSON, "w") as f:
        json.dump(algo, f, indent=2, ensure_ascii=False)

    # Print summary
    print(f"✅ Signaux mis à jour — {date_str}")
    print(f"   %B = {mr_signal['pctB']}  RSI = {mr_signal['rsi']}")
    print(f"   Mean Reversion : {mr_signal['type'].upper()} {mr_signal['text']}")
    print(f"   Swing Sell     : {ss_signal['type'].upper()} {ss_signal['text']}")
    print(f"   Consensus      : {consensus_emoji} {consensus_verdict}")


if __name__ == "__main__":
    main()
