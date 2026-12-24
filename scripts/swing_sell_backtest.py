"""
Swing Sell Backtest — Vente sur surachat, rachat sur baisse
============================================================
Stratégie : on conserve une position longue (888 parts RKLB)
et on profite des pics pour vendre puis racheter plus bas.

Signal de vente : %B > seuil (surachat) + confirmations optionnelles
Signal de rachat : prix baisse de -X% depuis le prix de vente
Résultat : parts bonus accumulées

Teste :
- %B seuils de vente : 0.70, 0.75, 0.80, 0.85, 0.90, 0.95
- Targets de rachat : -1%, -1.5%, -2%, -3%, -5%
- Confirmations : RSI>65, RSI>70, CCI>100, VolSpike>1.5
- Taille swing : 100 parts (fixe)
"""
import numpy as np
import pandas as pd
import json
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

    tp = (h + l + c) / 3
    sma_tp = tp.rolling(20).mean()
    mad = tp.rolling(20).apply(lambda x: np.abs(x - x.mean()).mean(), raw=True)
    df["CCI"] = (tp - sma_tp) / (0.015 * mad + 1e-10)

    df["vol_ratio"] = df["Volume"] / (df["Volume"].rolling(20).mean() + 1)

    return df


# ─── BACKTEST ENGINE ──────────────────────────────────────────

@dataclass
class SwingSellConfig:
    pctb_threshold: float = 0.85      # vend quand %B > seuil
    target_pct: float = 2.0           # rachète quand prix baisse de X%
    max_hold: int = 30                # max jours en cash avant rachat forcé
    cooldown: int = 1
    swing_shares: int = 100           # nombre de parts par swing
    rsi_filter: Optional[float] = None    # RSI > X pour confirmer surachat
    cci_filter: Optional[float] = None    # CCI > X pour confirmer
    vol_spike: Optional[float] = None     # Volume ratio > X
    label: str = ""


def run_swing_sell(df: pd.DataFrame, config: SwingSellConfig) -> dict:
    """
    Simule la vente de N parts au signal de surachat,
    puis le rachat quand le prix baisse de target_pct%.
    Calcule les parts bonus gagnées.
    """
    trades = []
    in_swing = False
    sell_price = sell_idx = 0
    sell_date = sell_pctb = sell_rsi = ""
    last_exit_idx = -config.cooldown - 1

    warmup = 25
    for i in range(warmup, len(df)):
        row = df.iloc[i]
        date_str = str(df.index[i].date()) if hasattr(df.index[i], 'date') else str(df.index[i])

        if pd.isna(row["BB_pctB"]) or pd.isna(row["RSI"]):
            continue

        if in_swing:
            # On a vendu, on attend que le prix baisse de target_pct%
            drop = (row["Close"] - sell_price) / sell_price * 100
            hold = i - sell_idx

            if drop <= -config.target_pct:
                # Rachat ! On rachète plus de parts avec le même cash
                buy_price = row["Close"]
                cash = config.swing_shares * sell_price
                shares_back = cash / buy_price
                bonus = shares_back - config.swing_shares

                trades.append({
                    "sell_date": sell_date, "buy_date": date_str,
                    "sell_price": round(sell_price, 2),
                    "buy_price": round(buy_price, 2),
                    "pctb_at_sell": round(sell_pctb, 3),
                    "rsi_at_sell": round(sell_rsi, 1),
                    "drop_pct": round(drop, 2),
                    "days": hold,
                    "shares_sold": config.swing_shares,
                    "shares_bought": round(shares_back, 2),
                    "bonus_shares": round(bonus, 2),
                    "reason": "target"
                })
                in_swing = False
                last_exit_idx = i

            elif hold >= config.max_hold:
                # Rachat forcé au prix courant (peut être en perte)
                buy_price = row["Close"]
                cash = config.swing_shares * sell_price
                shares_back = cash / buy_price
                bonus = shares_back - config.swing_shares

                trades.append({
                    "sell_date": sell_date, "buy_date": date_str,
                    "sell_price": round(sell_price, 2),
                    "buy_price": round(buy_price, 2),
                    "pctb_at_sell": round(sell_pctb, 3),
                    "rsi_at_sell": round(sell_rsi, 1),
                    "drop_pct": round(drop, 2),
                    "days": hold,
                    "shares_sold": config.swing_shares,
                    "shares_bought": round(shares_back, 2),
                    "bonus_shares": round(bonus, 2),
                    "reason": "max_hold"
                })
                in_swing = False
                last_exit_idx = i

        else:
            # Cherche signal de vente (surachat)
            if i - last_exit_idx < config.cooldown:
                continue
            # %B doit être AU-DESSUS du seuil
            if row["BB_pctB"] <= config.pctb_threshold:
                continue
            # Confirmations optionnelles (inversées : RSI HAUT, CCI HAUT)
            if config.rsi_filter is not None and row["RSI"] <= config.rsi_filter:
                continue
            if config.cci_filter is not None and row["CCI"] <= config.cci_filter:
                continue
            if config.vol_spike is not None and row["vol_ratio"] < config.vol_spike:
                continue

            in_swing = True
            sell_price = row["Close"]
            sell_date = date_str
            sell_pctb = row["BB_pctB"]
            sell_rsi = row["RSI"]
            sell_idx = i

    # Clôture swing ouvert au dernier prix
    if in_swing:
        last = df.iloc[-1]
        date_str = str(df.index[-1].date()) if hasattr(df.index[-1], 'date') else str(df.index[-1])
        drop = (last["Close"] - sell_price) / sell_price * 100
        buy_price = last["Close"]
        cash = config.swing_shares * sell_price
        shares_back = cash / buy_price
        bonus = shares_back - config.swing_shares

        trades.append({
            "sell_date": sell_date, "buy_date": date_str,
            "sell_price": round(sell_price, 2),
            "buy_price": round(buy_price, 2),
            "pctb_at_sell": round(sell_pctb, 3),
            "rsi_at_sell": round(sell_rsi, 1),
            "drop_pct": round(drop, 2),
            "days": len(df) - 1 - sell_idx,
            "shares_sold": config.swing_shares,
            "shares_bought": round(shares_back, 2),
            "bonus_shares": round(bonus, 2),
            "reason": "open"
        })

    # Calcul des métriques
    if not trades:
        return {"config": config.label, "n_trades": 0, "win_rate": 0,
                "total_bonus": 0, "avg_bonus": 0, "avg_hold": 0, "trades": []}

    closed = [t for t in trades if t["reason"] != "open"]
    wins = [t for t in closed if t["bonus_shares"] > 0]
    total_bonus = sum(t["bonus_shares"] for t in closed)
    avg_bonus = total_bonus / len(closed) if closed else 0
    avg_hold = np.mean([t["days"] for t in closed]) if closed else 0
    win_rate = len(wins) / len(closed) * 100 if closed else 0

    return {
        "config": config.label,
        "n_trades": len(closed),
        "win_rate": round(win_rate, 1),
        "total_bonus": round(total_bonus, 2),
        "avg_bonus_per_trade": round(avg_bonus, 2),
        "avg_hold": round(avg_hold, 1),
        "avg_drop_pct": round(np.mean([t["drop_pct"] for t in closed]), 2) if closed else 0,
        "trades": trades
    }


# ─── GRID SEARCH ─────────────────────────────────────────────

def run_full_grid(df: pd.DataFrame) -> dict:
    pctb_thresholds = [0.70, 0.75, 0.80, 0.85, 0.90, 0.95]
    target_pcts = [1.0, 1.5, 2.0, 3.0, 5.0]

    confirmations = [
        {"label": "seul", "rsi": None, "cci": None, "vol": None},
        {"label": "RSI>65", "rsi": 65, "cci": None, "vol": None},
        {"label": "RSI>70", "rsi": 70, "cci": None, "vol": None},
        {"label": "CCI>100", "rsi": None, "cci": 100, "vol": None},
        {"label": "VolSpike>1.5", "rsi": None, "cci": None, "vol": 1.5},
        {"label": "RSI>65+CCI>100", "rsi": 65, "cci": 100, "vol": None},
        {"label": "RSI>70+CCI>100", "rsi": 70, "cci": 100, "vol": None},
        {"label": "RSI>65+Vol>1.5", "rsi": 65, "cci": None, "vol": 1.5},
        {"label": "RSI>70+Vol>1.5", "rsi": 70, "cci": None, "vol": 1.5},
    ]

    results = {}
    for target in target_pcts:
        target_key = f"-{target}%"
        results[target_key] = {"pure_pctb": [], "combos": []}

        # Pure %B tests
        for pctb in pctb_thresholds:
            cfg = SwingSellConfig(
                pctb_threshold=pctb, target_pct=target,
                label=f"%B>{pctb} → rachat -{target}%"
            )
            res = run_swing_sell(df, cfg)
            results[target_key]["pure_pctb"].append({
                "pctb": pctb, **{k: v for k, v in res.items() if k != "trades"},
                "trades": res["trades"]
            })

        # Combo tests
        for pctb in pctb_thresholds:
            for combo in confirmations:
                if combo["label"] == "seul":
                    continue
                cfg = SwingSellConfig(
                    pctb_threshold=pctb, target_pct=target,
                    rsi_filter=combo["rsi"], cci_filter=combo["cci"],
                    vol_spike=combo["vol"],
                    label=f"%B>{pctb}+{combo['label']} → -{target}%"
                )
                res = run_swing_sell(df, cfg)
                if res["n_trades"] > 0:
                    results[target_key]["combos"].append({
                        "pctb": pctb, "confirmation": combo["label"],
                        **{k: v for k, v in res.items() if k != "trades"},
                        "trades": res["trades"]
                    })

    return results


def find_best_configs(results: dict) -> dict:
    """Find best config per target (highest total_bonus with 100% win rate)"""
    best = {}
    for target_key, data in results.items():
        candidates = []

        # From pure %B
        for r in data["pure_pctb"]:
            if r["n_trades"] > 0 and r["win_rate"] == 100:
                candidates.append({
                    "config": f"%B>{r['pctb']} seul",
                    "trades": r["n_trades"],
                    "total_bonus": r["total_bonus"],
                    "avg_bonus": r["avg_bonus_per_trade"],
                    "avg_hold": r["avg_hold"]
                })

        # From combos
        for r in data["combos"]:
            if r["n_trades"] > 0 and r["win_rate"] == 100:
                candidates.append({
                    "config": f"%B>{r['pctb']}+{r['confirmation']}",
                    "trades": r["n_trades"],
                    "total_bonus": r["total_bonus"],
                    "avg_bonus": r["avg_bonus_per_trade"],
                    "avg_hold": r["avg_hold"]
                })

        if candidates:
            # Sort by total_bonus descending, then by fewer trades (more selective)
            candidates.sort(key=lambda x: (-x["total_bonus"], x["trades"]))
            best[target_key] = candidates[0]
        else:
            # Best effort: highest bonus even without 100% win
            all_results = data["pure_pctb"] + data["combos"]
            all_results = [r for r in all_results if r["n_trades"] > 0]
            if all_results:
                all_results.sort(key=lambda x: -x["total_bonus"])
                r = all_results[0]
                cfg_name = f"%B>{r['pctb']}" + (f"+{r.get('confirmation','seul')}" if 'confirmation' in r else " seul")
                best[target_key] = {
                    "config": cfg_name,
                    "trades": r["n_trades"],
                    "total_bonus": r["total_bonus"],
                    "avg_bonus": r["avg_bonus_per_trade"],
                    "avg_hold": r["avg_hold"],
                    "win_rate": r["win_rate"]
                }

    return best


# ─── MAIN ────────────────────────────────────────────────────

if __name__ == "__main__":
    # Load extended data
    csv_path = "rklb_extended.csv"
    df = pd.read_csv(csv_path, parse_dates=["Date"], index_col="Date")
    df = df.sort_index()

    # Find longest continuous segment (handle gaps)
    dates = df.index
    gaps = []
    for i in range(1, len(dates)):
        delta = (dates[i] - dates[i-1]).days
        if delta > 5:
            gaps.append(i)

    if gaps:
        segments = []
        prev = 0
        for g in gaps:
            segments.append((prev, g))
            prev = g
        segments.append((prev, len(df)))
        longest = max(segments, key=lambda s: s[1] - s[0])
        df = df.iloc[longest[0]:longest[1]]
        print(f"Using longest continuous segment: {len(df)} bars "
              f"({df.index[0].date()} → {df.index[-1].date()})")
    else:
        print(f"Full data: {len(df)} bars")

    df = compute_indicators(df)

    print(f"\nRunning swing sell grid search...")
    results = run_full_grid(df)

    # Save results
    output = {
        "metadata": {
            "bars": len(df),
            "start": str(df.index[0].date()),
            "end": str(df.index[-1].date()),
            "swing_shares": 100,
            "strategy": "sell on overbought %B, buy back on drop"
        },
        "results": {}
    }

    # Clean trades for JSON serialization
    for target_key, data in results.items():
        clean_data = {"pure_pctb": [], "combos": []}
        for r in data["pure_pctb"]:
            clean_data["pure_pctb"].append({k: v for k, v in r.items()})
        for r in data["combos"]:
            clean_data["combos"].append({k: v for k, v in r.items()})
        output["results"][target_key] = clean_data

    best = find_best_configs(results)
    output["best_per_target"] = best

    with open("swing_sell_results.json", "w") as f:
        json.dump(output, f, indent=2, default=str)

    # Print summary
    print("\n" + "="*70)
    print("SWING SELL BACKTEST — RÉSULTATS")
    print(f"Données : {len(df)} bars ({df.index[0].date()} → {df.index[-1].date()})")
    print(f"Swing : 100 parts par trade")
    print("="*70)

    for target_key in sorted(results.keys(), key=lambda x: float(x.strip('-%'))):
        data = results[target_key]
        print(f"\n--- Target rachat : {target_key} ---")
        print(f"{'%B seuil':<12} {'Trades':>6} {'Win%':>6} {'Bonus tot':>10} {'Bonus/trade':>12} {'Hold moy':>9}")

        for r in data["pure_pctb"]:
            print(f" >{r['pctb']:<10} {r['n_trades']:>6} {r['win_rate']:>5.0f}% "
                  f"{r['total_bonus']:>10.2f} {r['avg_bonus_per_trade']:>12.2f} "
                  f"{r['avg_hold']:>8.1f}j")

    print("\n" + "="*70)
    print("MEILLEURE CONFIG PAR TARGET (100% win rate si possible)")
    print("="*70)
    for target_key in sorted(best.keys(), key=lambda x: float(x.strip('-%'))):
        b = best[target_key]
        wr = b.get("win_rate", 100)
        print(f"  {target_key:>5} : {b['config']:<30} {b['trades']} trades, "
              f"+{b['total_bonus']:.1f} parts bonus, hold {b['avg_hold']:.0f}j"
              f"{'' if wr == 100 else f' (win {wr:.0f}%)'}")
