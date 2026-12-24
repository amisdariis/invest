"""
Mean Reversion %B Backtest — Paramétrique
==========================================
Logique simplifiée :
  - LONG only (on détient RKLB)
  - ACHAT : %B tombe sous un seuil configurable
  - VENTE : gain >= target_pct (défaut 2%)
  - Pas de short, pas de stop loss pour l'instant
  - Cooldown entre trades configurable

On teste :
  1. Différents seuils de %B (0.0, 0.05, 0.10, 0.15, 0.20, 0.25, 0.30)
  2. Avec/sans confirmation RSI
  3. Avec/sans confirmation Z-Score
  4. Avec/sans confirmation StochRSI

Usage :
    python mean_reversion_pctb_backtest.py --csv ../data/daily/rklb_daily.csv
"""

import numpy as np
import pandas as pd
import json
import sys
from dataclasses import dataclass, field
from typing import Optional


# ─── INDICATORS ───────────────────────────────────────────────

def compute_indicators(df: pd.DataFrame, bb_period: int = 20, bb_std: float = 2.0,
                       rsi_period: int = 14) -> pd.DataFrame:
    df = df.copy()
    c = df["Close"]
    h = df["High"]
    l = df["Low"]

    # Bollinger Bands
    df["SMA20"] = c.rolling(bb_period).mean()
    df["BB_std"] = c.rolling(bb_period).std()
    df["BB_upper"] = df["SMA20"] + bb_std * df["BB_std"]
    df["BB_lower"] = df["SMA20"] - bb_std * df["BB_std"]
    df["BB_pctB"] = (c - df["BB_lower"]) / (df["BB_upper"] - df["BB_lower"])

    # RSI
    delta = c.diff()
    gain = delta.where(delta > 0, 0.0)
    loss = (-delta).where(delta < 0, 0.0)
    avg_gain = gain.ewm(span=rsi_period, adjust=False).mean()
    avg_loss = loss.ewm(span=rsi_period, adjust=False).mean()
    rs = avg_gain / (avg_loss + 1e-10)
    df["RSI"] = 100 - (100 / (1 + rs))

    # Z-Score (distance from SMA20 in std devs)
    df["Z_score"] = (c - df["SMA20"]) / (df["BB_std"] + 1e-10)

    # Stochastic RSI
    rsi = df["RSI"]
    rsi_min = rsi.rolling(14).min()
    rsi_max = rsi.rolling(14).max()
    df["StochRSI"] = (rsi - rsi_min) / (rsi_max - rsi_min + 1e-10)

    # CCI (Commodity Channel Index) — autre indicateur de réversion
    tp = (h + l + c) / 3
    sma_tp = tp.rolling(20).mean()
    mad = tp.rolling(20).apply(lambda x: np.abs(x - x.mean()).mean(), raw=True)
    df["CCI"] = (tp - sma_tp) / (0.015 * mad + 1e-10)

    # Williams %R
    highest = h.rolling(14).max()
    lowest = l.rolling(14).min()
    df["WilliamsR"] = -100 * (highest - c) / (highest - lowest + 1e-10)

    # Volume ratio
    df["vol_ratio"] = df["Volume"] / (df["Volume"].rolling(20).mean() + 1)

    return df


# ─── BACKTEST ENGINE ──────────────────────────────────────────

@dataclass
class Trade:
    entry_date: str
    entry_price: float
    entry_pctb: float
    entry_rsi: float
    exit_date: Optional[str] = None
    exit_price: Optional[float] = None
    pnl_pct: float = 0.0
    hold_days: int = 0
    exit_reason: str = ""


@dataclass
class BacktestConfig:
    pctb_threshold: float = 0.10      # Achat quand %B < ce seuil
    target_pct: float = 2.0           # Vente quand gain >= ce %
    max_hold: int = 30                # Max jours en position
    cooldown: int = 1                 # Jours entre trades
    # Confirmation filters
    rsi_filter: Optional[float] = None      # RSI < ce seuil (ex: 30, 35, 40)
    z_filter: Optional[float] = None        # Z-score < ce seuil (ex: -1.5, -2.0)
    stochrsi_filter: Optional[float] = None # StochRSI < ce seuil (ex: 0.10, 0.20)
    cci_filter: Optional[float] = None      # CCI < ce seuil (ex: -100, -150)
    williams_filter: Optional[float] = None # Williams %R < ce seuil (ex: -80)
    vol_spike: Optional[float] = None       # Volume ratio > ce seuil (ex: 1.5)


def run_backtest(df: pd.DataFrame, config: BacktestConfig) -> dict:
    trades = []
    in_trade = False
    entry_price = 0.0
    entry_date = ""
    entry_pctb = 0.0
    entry_rsi = 0.0
    entry_idx = 0
    last_exit_idx = -config.cooldown - 1

    for i in range(25, len(df)):
        row = df.iloc[i]
        date_str = str(df.index[i].date())

        if pd.isna(row["BB_pctB"]) or pd.isna(row["RSI"]):
            continue

        if in_trade:
            # Check exit
            gain = (row["Close"] - entry_price) / entry_price * 100
            hold = i - entry_idx

            if gain >= config.target_pct:
                trades.append(Trade(
                    entry_date=entry_date, entry_price=entry_price,
                    entry_pctb=entry_pctb, entry_rsi=entry_rsi,
                    exit_date=date_str, exit_price=row["Close"],
                    pnl_pct=gain, hold_days=hold, exit_reason="target"
                ))
                in_trade = False
                last_exit_idx = i
            elif hold >= config.max_hold:
                trades.append(Trade(
                    entry_date=entry_date, entry_price=entry_price,
                    entry_pctb=entry_pctb, entry_rsi=entry_rsi,
                    exit_date=date_str, exit_price=row["Close"],
                    pnl_pct=gain, hold_days=hold, exit_reason="max_hold"
                ))
                in_trade = False
                last_exit_idx = i
        else:
            # Check entry
            if i - last_exit_idx < config.cooldown:
                continue

            # Primary signal: %B < threshold
            if row["BB_pctB"] >= config.pctb_threshold:
                continue

            # Confirmation filters
            if config.rsi_filter is not None and row["RSI"] >= config.rsi_filter:
                continue
            if config.z_filter is not None and row["Z_score"] >= config.z_filter:
                continue
            if config.stochrsi_filter is not None and row["StochRSI"] >= config.stochrsi_filter:
                continue
            if config.cci_filter is not None and row["CCI"] >= config.cci_filter:
                continue
            if config.williams_filter is not None and row["WilliamsR"] >= config.williams_filter:
                continue
            if config.vol_spike is not None and row["vol_ratio"] < config.vol_spike:
                continue

            in_trade = True
            entry_price = row["Close"]
            entry_date = date_str
            entry_pctb = row["BB_pctB"]
            entry_rsi = row["RSI"]
            entry_idx = i

    # Close open trade at last bar
    if in_trade:
        last = df.iloc[-1]
        gain = (last["Close"] - entry_price) / entry_price * 100
        trades.append(Trade(
            entry_date=entry_date, entry_price=entry_price,
            entry_pctb=entry_pctb, entry_rsi=entry_rsi,
            exit_date=str(df.index[-1].date()), exit_price=last["Close"],
            pnl_pct=gain, hold_days=len(df) - 1 - entry_idx,
            exit_reason="open"
        ))

    # Stats
    closed = [t for t in trades if t.exit_reason != "open"]
    winners = [t for t in closed if t.pnl_pct > 0]
    losers = [t for t in closed if t.pnl_pct <= 0]
    target_hits = [t for t in closed if t.exit_reason == "target"]

    return {
        "config": {
            "pctb": config.pctb_threshold,
            "target": config.target_pct,
            "max_hold": config.max_hold,
            "rsi": config.rsi_filter,
            "z": config.z_filter,
            "stochrsi": config.stochrsi_filter,
            "cci": config.cci_filter,
            "williams": config.williams_filter,
            "vol_spike": config.vol_spike,
        },
        "total": len(trades),
        "closed": len(closed),
        "winners": len(winners),
        "losers": len(losers),
        "win_rate": round(len(winners) / len(closed) * 100, 1) if closed else 0,
        "target_hit_rate": round(len(target_hits) / len(closed) * 100, 1) if closed else 0,
        "avg_gain": round(np.mean([t.pnl_pct for t in closed]), 2) if closed else 0,
        "avg_win": round(np.mean([t.pnl_pct for t in winners]), 2) if winners else 0,
        "avg_loss": round(np.mean([t.pnl_pct for t in losers]), 2) if losers else 0,
        "avg_hold": round(np.mean([t.hold_days for t in closed]), 1) if closed else 0,
        "max_hold_actual": max([t.hold_days for t in closed], default=0),
        "total_pnl": round(sum(t.pnl_pct for t in closed), 2),
        "trades": [
            {
                "entry": t.entry_date, "exit": t.exit_date,
                "entry_price": round(t.entry_price, 2),
                "exit_price": round(t.exit_price, 2) if t.exit_price else None,
                "pctb": round(t.entry_pctb, 3),
                "rsi": round(t.entry_rsi, 1),
                "pnl": round(t.pnl_pct, 2),
                "days": t.hold_days,
                "reason": t.exit_reason,
            }
            for t in trades
        ]
    }


# ─── MULTI-VARIANT TEST ──────────────────────────────────────

def run_grid(df: pd.DataFrame, target_pct: float = 2.0):
    """Test multiple %B thresholds and confirmation combos."""
    results = []

    # 1. Pure %B — different thresholds
    pctb_levels = [0.0, 0.05, 0.10, 0.15, 0.20, 0.25, 0.30]
    print("\n" + "=" * 80)
    print(f"  TEST 1 : %B seul — différents seuils — target +{target_pct}%")
    print("=" * 80)
    print(f"  {'%B <':>8} {'Trades':>7} {'Win%':>6} {'Target%':>8} {'AvgGain':>8} {'AvgHold':>8} {'TotalPnL':>9}")
    print(f"  {'-'*60}")

    for pctb in pctb_levels:
        cfg = BacktestConfig(pctb_threshold=pctb, target_pct=target_pct, max_hold=30)
        r = run_backtest(df, cfg)
        r["label"] = f"pctB<{pctb}"
        results.append(r)
        print(f"  {pctb:>8.2f} {r['total']:>7} {r['win_rate']:>5.1f}% {r['target_hit_rate']:>7.1f}% "
              f"{r['avg_gain']:>+7.2f}% {r['avg_hold']:>7.1f}j {r['total_pnl']:>+8.2f}%")

    # 2. %B + RSI confirmation
    print(f"\n{'=' * 80}")
    print(f"  TEST 2 : %B + RSI — confirmation RSI < seuil")
    print(f"{'=' * 80}")
    print(f"  {'%B <':>6} {'RSI<':>6} {'Trades':>7} {'Win%':>6} {'Target%':>8} {'AvgGain':>8} {'TotalPnL':>9}")
    print(f"  {'-'*58}")

    for pctb in [0.10, 0.15, 0.20, 0.25]:
        for rsi in [30, 35, 40, 45, None]:
            cfg = BacktestConfig(pctb_threshold=pctb, target_pct=target_pct,
                                 max_hold=30, rsi_filter=rsi)
            r = run_backtest(df, cfg)
            rsi_lbl = str(rsi) if rsi else "off"
            r["label"] = f"pctB<{pctb}+RSI<{rsi_lbl}"
            results.append(r)
            print(f"  {pctb:>6.2f} {rsi_lbl:>6} {r['total']:>7} {r['win_rate']:>5.1f}% "
                  f"{r['target_hit_rate']:>7.1f}% {r['avg_gain']:>+7.2f}% {r['total_pnl']:>+8.2f}%")

    # 3. %B + indicateurs de réversion alternatifs
    print(f"\n{'=' * 80}")
    print(f"  TEST 3 : %B 0.15 + indicateurs alternatifs de confirmation")
    print(f"{'=' * 80}")
    print(f"  {'Combo':>35} {'Trades':>7} {'Win%':>6} {'Target%':>8} {'AvgGain':>8} {'TotalPnL':>9}")
    print(f"  {'-'*72}")

    combos = [
        {"label": "pctB seul", "pctb": 0.15},
        {"label": "pctB + RSI<35", "pctb": 0.15, "rsi": 35},
        {"label": "pctB + RSI<40", "pctb": 0.15, "rsi": 40},
        {"label": "pctB + Z<-1.5", "pctb": 0.15, "z": -1.5},
        {"label": "pctB + Z<-2.0", "pctb": 0.15, "z": -2.0},
        {"label": "pctB + StochRSI<0.10", "pctb": 0.15, "stochrsi": 0.10},
        {"label": "pctB + StochRSI<0.20", "pctb": 0.15, "stochrsi": 0.20},
        {"label": "pctB + CCI<-100", "pctb": 0.15, "cci": -100},
        {"label": "pctB + CCI<-150", "pctb": 0.15, "cci": -150},
        {"label": "pctB + Williams<-80", "pctb": 0.15, "williams": -80},
        {"label": "pctB + Williams<-90", "pctb": 0.15, "williams": -90},
        {"label": "pctB + VolSpike>1.5", "pctb": 0.15, "vol_spike": 1.5},
        {"label": "pctB + RSI<40 + Z<-1.5", "pctb": 0.15, "rsi": 40, "z": -1.5},
        {"label": "pctB + RSI<40 + CCI<-100", "pctb": 0.15, "rsi": 40, "cci": -100},
        {"label": "pctB + RSI<40 + Williams<-80", "pctb": 0.15, "rsi": 40, "williams": -80},
        {"label": "pctB + CCI<-100 + Williams<-80", "pctb": 0.15, "cci": -100, "williams": -80},
    ]

    for combo in combos:
        cfg = BacktestConfig(
            pctb_threshold=combo["pctb"], target_pct=target_pct, max_hold=30,
            rsi_filter=combo.get("rsi"), z_filter=combo.get("z"),
            stochrsi_filter=combo.get("stochrsi"), cci_filter=combo.get("cci"),
            williams_filter=combo.get("williams"), vol_spike=combo.get("vol_spike"),
        )
        r = run_backtest(df, cfg)
        r["label"] = combo["label"]
        results.append(r)
        print(f"  {combo['label']:>35} {r['total']:>7} {r['win_rate']:>5.1f}% "
              f"{r['target_hit_rate']:>7.1f}% {r['avg_gain']:>+7.2f}% {r['total_pnl']:>+8.2f}%")

    # 4. Best combos — test with pctB 0.20 and 0.25 too
    print(f"\n{'=' * 80}")
    print(f"  TEST 4 : Meilleurs combos — %B 0.20 et 0.25")
    print(f"{'=' * 80}")
    print(f"  {'Combo':>35} {'Trades':>7} {'Win%':>6} {'Target%':>8} {'AvgGain':>8} {'AvgHold':>8} {'TotalPnL':>9}")
    print(f"  {'-'*78}")

    for pctb in [0.20, 0.25]:
        for combo_name, filters in [
            ("seul", {}),
            ("+ RSI<40", {"rsi": 40}),
            ("+ CCI<-100", {"cci": -100}),
            ("+ Williams<-80", {"williams": -80}),
            ("+ RSI<40+CCI<-100", {"rsi": 40, "cci": -100}),
            ("+ RSI<40+Williams<-80", {"rsi": 40, "williams": -80}),
        ]:
            cfg = BacktestConfig(
                pctb_threshold=pctb, target_pct=target_pct, max_hold=30,
                rsi_filter=filters.get("rsi"), cci_filter=filters.get("cci"),
                williams_filter=filters.get("williams"),
            )
            r = run_backtest(df, cfg)
            lbl = f"pctB<{pctb} {combo_name}"
            r["label"] = lbl
            results.append(r)
            print(f"  {lbl:>35} {r['total']:>7} {r['win_rate']:>5.1f}% "
                  f"{r['target_hit_rate']:>7.1f}% {r['avg_gain']:>+7.2f}% {r['avg_hold']:>7.1f}j {r['total_pnl']:>+8.2f}%")

    return results


# ─── DETAIL PRINT ─────────────────────────────────────────────

def print_trades(result: dict):
    print(f"\n  Détail des trades — {result['label']}:")
    print(f"  {'#':>3} {'Entrée':>12} {'Prix':>8} {'%B':>6} {'RSI':>5} "
          f"{'Sortie':>12} {'PrixS':>8} {'P&L':>7} {'Jours':>5} {'Raison'}")
    print(f"  {'-'*85}")
    for i, t in enumerate(result["trades"], 1):
        ep = f"${t['entry_price']:.2f}"
        xp = f"${t['exit_price']:.2f}" if t["exit_price"] else "open"
        print(f"  {i:>3} {t['entry']:>12} {ep:>8} {t['pctb']:>6.3f} {t['rsi']:>5.1f} "
              f"{t['exit']:>12} {xp:>8} {t['pnl']:>+6.2f}% {t['days']:>5} {t['reason']}")


# ─── MAIN ─────────────────────────────────────────────────────

if __name__ == "__main__":
    import argparse
    parser = argparse.ArgumentParser()
    parser.add_argument("--csv", type=str, default="../data/daily/rklb_daily.csv")
    parser.add_argument("--target", type=float, default=2.0, help="Target gain %")
    parser.add_argument("--detail", type=str, default=None, help="Print trades for a specific label")
    args = parser.parse_args()

    df = pd.read_csv(args.csv, parse_dates=["Date"], index_col="Date")
    col_map = {c: c.strip().title() for c in df.columns}
    df.rename(columns=col_map, inplace=True)
    df.sort_index(inplace=True)
    print(f"\n📊 Data: {len(df)} bars — {df.index[0].date()} → {df.index[-1].date()}")

    df = compute_indicators(df)

    results = run_grid(df, target_pct=args.target)

    # Print trades for best configs
    best = sorted([r for r in results if r["closed"] > 0],
                   key=lambda x: x["total_pnl"], reverse=True)

    print(f"\n{'=' * 80}")
    print(f"  TOP 5 par PnL total:")
    print(f"{'=' * 80}")
    for i, r in enumerate(best[:5], 1):
        print(f"  {i}. {r['label']:>35} — {r['closed']} trades, "
              f"win {r['win_rate']:.0f}%, PnL {r['total_pnl']:+.2f}%, "
              f"avg gain {r['avg_gain']:+.2f}%, avg hold {r['avg_hold']:.0f}j")

    # Detail of top 3
    for r in best[:3]:
        print_trades(r)

    # Save results
    output = {
        "data_range": f"{df.index[0].date()} → {df.index[-1].date()}",
        "bars": len(df),
        "target_pct": args.target,
        "top5": [
            {"label": r["label"], "trades": r["closed"], "win_rate": r["win_rate"],
             "avg_gain": r["avg_gain"], "total_pnl": r["total_pnl"],
             "avg_hold": r["avg_hold"], "config": r["config"]}
            for r in best[:5]
        ],
        "all_results": [
            {"label": r["label"], "trades": r["closed"], "win_rate": r["win_rate"],
             "target_hit_rate": r["target_hit_rate"], "avg_gain": r["avg_gain"],
             "total_pnl": r["total_pnl"], "avg_hold": r["avg_hold"]}
            for r in results if r["closed"] > 0
        ]
    }
    with open("mr_pctb_results.json", "w") as f:
        json.dump(output, f, indent=2)
    print(f"\n💾 Résultats sauvés dans scripts/mr_pctb_results.json")
