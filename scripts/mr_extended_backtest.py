"""
Mean Reversion %B Extended Backtest
====================================
- Historique étendu (Jan-Dec 2026, ~170 bars)
- Multi-gain targets: 1%, 1.5%, 2%, 3%, 5%
- Meilleurs combos de %B + confirmation
- Sortie JSON pour widget de résultats
"""
import numpy as np
import pandas as pd
import json
import sys
from dataclasses import dataclass
from typing import Optional


# ─── INDICATORS ───────────────────────────────────────────────

def compute_indicators(df: pd.DataFrame, bb_period: int = 20, bb_std: float = 2.0,
                       rsi_period: int = 14) -> pd.DataFrame:
    df = df.copy()
    c = df["Close"]
    h = df["High"]
    l = df["Low"]

    df["SMA20"] = c.rolling(bb_period).mean()
    df["BB_std"] = c.rolling(bb_period).std()
    df["BB_upper"] = df["SMA20"] + bb_std * df["BB_std"]
    df["BB_lower"] = df["SMA20"] - bb_std * df["BB_std"]
    df["BB_pctB"] = (c - df["BB_lower"]) / (df["BB_upper"] - df["BB_lower"])

    delta = c.diff()
    gain = delta.where(delta > 0, 0.0)
    loss = (-delta).where(delta < 0, 0.0)
    avg_gain = gain.ewm(span=rsi_period, adjust=False).mean()
    avg_loss = loss.ewm(span=rsi_period, adjust=False).mean()
    rs = avg_gain / (avg_loss + 1e-10)
    df["RSI"] = 100 - (100 / (1 + rs))

    df["Z_score"] = (c - df["SMA20"]) / (df["BB_std"] + 1e-10)

    rsi = df["RSI"]
    rsi_min = rsi.rolling(14).min()
    rsi_max = rsi.rolling(14).max()
    df["StochRSI"] = (rsi - rsi_min) / (rsi_max - rsi_min + 1e-10)

    tp = (h + l + c) / 3
    sma_tp = tp.rolling(20).mean()
    mad = tp.rolling(20).apply(lambda x: np.abs(x - x.mean()).mean(), raw=True)
    df["CCI"] = (tp - sma_tp) / (0.015 * mad + 1e-10)

    highest = h.rolling(14).max()
    lowest = l.rolling(14).min()
    df["WilliamsR"] = -100 * (highest - c) / (highest - lowest + 1e-10)

    df["vol_ratio"] = df["Volume"] / (df["Volume"].rolling(20).mean() + 1)

    return df


# ─── BACKTEST ENGINE ──────────────────────────────────────────

@dataclass
class BacktestConfig:
    pctb_threshold: float = 0.10
    target_pct: float = 2.0
    max_hold: int = 30
    cooldown: int = 1
    rsi_filter: Optional[float] = None
    cci_filter: Optional[float] = None
    williams_filter: Optional[float] = None
    vol_spike: Optional[float] = None
    label: str = ""


def run_backtest(df: pd.DataFrame, config: BacktestConfig) -> dict:
    trades = []
    in_trade = False
    entry_price = entry_idx = 0
    entry_date = entry_pctb = entry_rsi = ""
    last_exit_idx = -config.cooldown - 1

    warmup = 25
    for i in range(warmup, len(df)):
        row = df.iloc[i]
        date_str = str(df.index[i].date()) if hasattr(df.index[i], 'date') else str(df.index[i])

        if pd.isna(row["BB_pctB"]) or pd.isna(row["RSI"]):
            continue

        if in_trade:
            gain = (row["Close"] - entry_price) / entry_price * 100
            hold = i - entry_idx

            if gain >= config.target_pct:
                trades.append({
                    "entry": entry_date, "exit": date_str,
                    "entry_price": round(entry_price, 2),
                    "exit_price": round(row["Close"], 2),
                    "pctb": round(entry_pctb, 3), "rsi": round(entry_rsi, 1),
                    "pnl": round(gain, 2), "days": hold, "reason": "target"
                })
                in_trade = False
                last_exit_idx = i
            elif hold >= config.max_hold:
                trades.append({
                    "entry": entry_date, "exit": date_str,
                    "entry_price": round(entry_price, 2),
                    "exit_price": round(row["Close"], 2),
                    "pctb": round(entry_pctb, 3), "rsi": round(entry_rsi, 1),
                    "pnl": round(gain, 2), "days": hold, "reason": "max_hold"
                })
                in_trade = False
                last_exit_idx = i
        else:
            if i - last_exit_idx < config.cooldown:
                continue
            if row["BB_pctB"] >= config.pctb_threshold:
                continue
            if config.rsi_filter is not None and row["RSI"] >= config.rsi_filter:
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

    # Close open trade
    if in_trade:
        last = df.iloc[-1]
        gain = (last["Close"] - entry_price) / entry_price * 100
        trades.append({
            "entry": entry_date,
            "exit": str(df.index[-1].date()) if hasattr(df.index[-1], 'date') else str(df.index[-1]),
            "entry_price": round(entry_price, 2),
            "exit_price": round(last["Close"], 2),
            "pctb": round(entry_pctb, 3), "rsi": round(entry_rsi, 1),
            "pnl": round(gain, 2), "days": len(df) - 1 - entry_idx, "reason": "open"
        })

    closed = [t for t in trades if t["reason"] != "open"]
    winners = [t for t in closed if t["pnl"] > 0]
    losers = [t for t in closed if t["pnl"] <= 0]
    target_hits = [t for t in closed if t["reason"] == "target"]

    return {
        "label": config.label,
        "target_pct": config.target_pct,
        "config": {
            "pctb": config.pctb_threshold,
            "target": config.target_pct,
            "rsi": config.rsi_filter,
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
        "avg_gain": round(np.mean([t["pnl"] for t in closed]), 2) if closed else 0,
        "avg_win": round(np.mean([t["pnl"] for t in winners]), 2) if winners else 0,
        "avg_loss": round(np.mean([t["pnl"] for t in losers]), 2) if losers else 0,
        "avg_hold": round(np.mean([t["days"] for t in closed]), 1) if closed else 0,
        "max_hold_actual": max([t["days"] for t in closed], default=0),
        "total_pnl": round(sum(t["pnl"] for t in closed), 2),
        "trades": trades
    }


# ─── MULTI-TARGET GRID ──────────────────────────────────────

def run_full_grid(df: pd.DataFrame):
    targets = [1.0, 1.5, 2.0, 3.0, 5.0]
    pctb_levels = [0.05, 0.10, 0.15, 0.20, 0.25, 0.30]

    all_results = {}

    for target in targets:
        target_key = f"{target}%"
        all_results[target_key] = {"pure_pctb": [], "best_combos": []}

        print(f"\n{'='*80}")
        print(f"  TARGET +{target}% — {len(df)} bars")
        print(f"{'='*80}")

        # Test 1: Pure %B thresholds
        print(f"\n  %B seul:")
        print(f"  {'%B<':>6} {'Trades':>7} {'Win%':>6} {'AvgGain':>8} {'AvgHold':>8} {'TotalPnL':>9}")
        print(f"  {'-'*50}")

        for pctb in pctb_levels:
            cfg = BacktestConfig(pctb_threshold=pctb, target_pct=target, max_hold=30,
                                 label=f"%B<{pctb}")
            r = run_backtest(df, cfg)
            all_results[target_key]["pure_pctb"].append(r)
            marker = " ★" if r["closed"] > 0 and r["win_rate"] == 100 else ""
            print(f"  {pctb:>6.2f} {r['closed']:>7} {r['win_rate']:>5.1f}% "
                  f"{r['avg_gain']:>+7.2f}% {r['avg_hold']:>7.1f}j {r['total_pnl']:>+8.2f}%{marker}")

        # Test 2: Best combos for key %B levels
        print(f"\n  Meilleures combos:")
        print(f"  {'Config':>35} {'Trades':>7} {'Win%':>6} {'AvgGain':>8} {'AvgHold':>8} {'TotalPnL':>9}")
        print(f"  {'-'*78}")

        combos = [
            # %B 0.15 combos
            {"label": "%B<0.15 seul", "pctb": 0.15},
            {"label": "%B<0.15+RSI<35", "pctb": 0.15, "rsi": 35},
            {"label": "%B<0.15+CCI<-100", "pctb": 0.15, "cci": -100},
            {"label": "%B<0.15+VolSpike>1.5", "pctb": 0.15, "vol_spike": 1.5},
            # %B 0.20 combos
            {"label": "%B<0.20 seul", "pctb": 0.20},
            {"label": "%B<0.20+RSI<30", "pctb": 0.20, "rsi": 30},
            {"label": "%B<0.20+RSI<35", "pctb": 0.20, "rsi": 35},
            {"label": "%B<0.20+CCI<-100", "pctb": 0.20, "cci": -100},
            # %B 0.25 combos
            {"label": "%B<0.25 seul", "pctb": 0.25},
            {"label": "%B<0.25+RSI<30", "pctb": 0.25, "rsi": 30},
            {"label": "%B<0.25+RSI<35", "pctb": 0.25, "rsi": 35},
            {"label": "%B<0.25+CCI<-100", "pctb": 0.25, "cci": -100},
            {"label": "%B<0.25+VolSpike>1.5", "pctb": 0.25, "vol_spike": 1.5},
            # %B 0.30 combos
            {"label": "%B<0.30 seul", "pctb": 0.30},
            {"label": "%B<0.30+RSI<30", "pctb": 0.30, "rsi": 30},
            {"label": "%B<0.30+RSI<35", "pctb": 0.30, "rsi": 35},
        ]

        for combo in combos:
            cfg = BacktestConfig(
                pctb_threshold=combo["pctb"], target_pct=target, max_hold=30,
                rsi_filter=combo.get("rsi"), cci_filter=combo.get("cci"),
                vol_spike=combo.get("vol_spike"), label=combo["label"]
            )
            r = run_backtest(df, cfg)
            all_results[target_key]["best_combos"].append(r)
            marker = " ★" if r["closed"] > 0 and r["win_rate"] == 100 else ""
            print(f"  {combo['label']:>35} {r['closed']:>7} {r['win_rate']:>5.1f}% "
                  f"{r['avg_gain']:>+7.2f}% {r['avg_hold']:>7.1f}j {r['total_pnl']:>+8.2f}%{marker}")

    return all_results


def find_best_configs(all_results):
    """Find the best config for each target level."""
    summary = {}
    for target_key, data in all_results.items():
        all_configs = data["pure_pctb"] + data["best_combos"]
        # Filter configs with at least 1 closed trade
        valid = [r for r in all_configs if r["closed"] > 0]
        if not valid:
            continue

        # Sort by: win_rate desc, then total_pnl desc
        best_winrate = sorted(valid, key=lambda x: (-x["win_rate"], -x["total_pnl"]))
        # Sort by total_pnl desc (among 100% win rate if possible)
        perfect = [r for r in valid if r["win_rate"] == 100]
        if perfect:
            best_pnl = sorted(perfect, key=lambda x: -x["total_pnl"])
        else:
            best_pnl = sorted(valid, key=lambda x: -x["total_pnl"])

        # Sort by trade count (more trades = more statistical significance)
        best_count = sorted(valid, key=lambda x: (-x["win_rate"], -x["closed"]))

        summary[target_key] = {
            "best_by_winrate": best_winrate[0],
            "best_by_pnl": best_pnl[0],
            "best_by_trades": best_count[0],
        }

    return summary


# ─── MAIN ─────────────────────────────────────────────────────

if __name__ == "__main__":
    csv_path = "rklb_extended.csv"

    df = pd.read_csv(csv_path, parse_dates=["Date"], index_col="Date")
    df.sort_index(inplace=True)

    # Find longest continuous segment (gap < 5 trading days)
    diffs = pd.Series(df.index).diff().dt.days
    gap_indices = diffs[diffs > 7].index.tolist()

    if gap_indices:
        # Split into segments
        segments = []
        start = 0
        for gi in gap_indices:
            segments.append(df.iloc[start:gi])
            start = gi
        segments.append(df.iloc[start:])

        # Pick longest
        longest = max(segments, key=len)
        print(f"⚠️  Found {len(gap_indices)} gaps > 7 days. Using longest continuous segment.")
        print(f"   Segments: {', '.join(f'{len(s)} bars ({s.index[0].date()}-{s.index[-1].date()})' for s in segments)}")
        df = longest

    print(f"\n📊 Data: {len(df)} bars — {df.index[0].date()} → {df.index[-1].date()}")
    df = compute_indicators(df)

    all_results = run_full_grid(df)
    best = find_best_configs(all_results)

    print(f"\n{'='*80}")
    print(f"  RÉSUMÉ — MEILLEURE CONFIG PAR NIVEAU DE GAIN")
    print(f"{'='*80}")
    for target_key, bests in best.items():
        b = bests["best_by_pnl"]
        print(f"\n  Target {target_key}:")
        print(f"    Best PnL:    {b['label']:>30} — {b['closed']} trades, "
              f"win {b['win_rate']:.0f}%, PnL {b['total_pnl']:+.2f}%, "
              f"avg hold {b['avg_hold']:.0f}j")
        b2 = bests["best_by_trades"]
        if b2["label"] != b["label"]:
            print(f"    Most trades: {b2['label']:>30} — {b2['closed']} trades, "
                  f"win {b2['win_rate']:.0f}%, PnL {b2['total_pnl']:+.2f}%")

    # Save full results
    output = {
        "data_range": f"{df.index[0].date()} → {df.index[-1].date()}",
        "bars": len(df),
        "targets": list(all_results.keys()),
        "results": {},
        "best_per_target": {},
    }

    for target_key, data in all_results.items():
        output["results"][target_key] = {
            "pure_pctb": [
                {"label": r["label"], "trades": r["closed"], "win_rate": r["win_rate"],
                 "avg_gain": r["avg_gain"], "total_pnl": r["total_pnl"],
                 "avg_hold": r["avg_hold"], "trade_details": r["trades"]}
                for r in data["pure_pctb"]
            ],
            "combos": [
                {"label": r["label"], "trades": r["closed"], "win_rate": r["win_rate"],
                 "avg_gain": r["avg_gain"], "total_pnl": r["total_pnl"],
                 "avg_hold": r["avg_hold"], "trade_details": r["trades"]}
                for r in data["best_combos"]
            ]
        }

    for target_key, bests in best.items():
        output["best_per_target"][target_key] = {
            "best_pnl": {"label": bests["best_by_pnl"]["label"],
                         "trades": bests["best_by_pnl"]["closed"],
                         "win_rate": bests["best_by_pnl"]["win_rate"],
                         "total_pnl": bests["best_by_pnl"]["total_pnl"],
                         "avg_gain": bests["best_by_pnl"]["avg_gain"],
                         "avg_hold": bests["best_by_pnl"]["avg_hold"],
                         "trade_details": bests["best_by_pnl"]["trades"]},
            "best_trades": {"label": bests["best_by_trades"]["label"],
                            "trades": bests["best_by_trades"]["closed"],
                            "win_rate": bests["best_by_trades"]["win_rate"],
                            "total_pnl": bests["best_by_trades"]["total_pnl"],
                            "avg_gain": bests["best_by_trades"]["avg_gain"],
                            "avg_hold": bests["best_by_trades"]["avg_hold"]},
        }

    with open("mr_extended_results.json", "w") as f:
        json.dump(output, f, indent=2, default=str)
    print(f"\n💾 Résultats sauvés dans scripts/mr_extended_results.json")
