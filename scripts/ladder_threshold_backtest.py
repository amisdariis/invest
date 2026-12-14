#!/usr/bin/env python3
"""
PEA Leverage Ladder — Backtest avec seuils de variation.

Variantes testées :
  BASE        : seuil 0% (toute variation change le niveau) — référence
  DAILY_0.5   : seuil 0.5% de variation journalière pour changer de niveau
  DAILY_1.0   : seuil 1.0%
  DAILY_1.5   : seuil 1.5%
  COST_0.5    : seuil 0.5% par rapport au prix d'achat (PRU) du niveau actuel
  COST_1.0    : seuil 1.0% par rapport au PRU
  COST_2.0    : seuil 2.0% par rapport au PRU
  COMBINED    : daily ≥0.5% ET cost ≥1.0% (les deux conditions)

Logique weekend : samedi/dimanche = pas de trading, lundi suit vendredi.
"""

import csv
import sys
from datetime import datetime

# --- Load data ---
rows = []
with open("data/daily/qqq_daily.csv") as f:
    reader = csv.DictReader(f)
    for r in reader:
        dt = datetime.strptime(r["Date"], "%Y-%m-%d")
        # Skip weekends (shouldn't be in data, but just in case)
        if dt.weekday() >= 5:
            continue
        rows.append({
            "date": dt,
            "close": float(r["Close"]),
        })

print(f"Loaded {len(rows)} trading days: {rows[0]['date'].date()} → {rows[-1]['date'].date()}")

# --- Simulated ETF daily returns ---
# x1 tracks QQQ 1:1, x2 tracks QQQ 2:1 (daily reset)
def daily_ret(i):
    if i == 0:
        return 0.0
    return rows[i]["close"] / rows[i-1]["close"] - 1.0

# --- Ladder simulation ---
def run_ladder(name, daily_threshold=0.0, cost_threshold=0.0, combined=False):
    """
    daily_threshold: min |daily_return| to trigger level change
    cost_threshold:  min |price vs entry_price| to trigger level change
    combined:        if True, BOTH conditions must be met
    """
    capital = 10000.0
    level = 0  # 0=100% x1, 1=50/50, 2=100% x2
    transitions = 0
    max_capital = capital
    max_dd = 0.0

    # Track entry price for cost-based threshold
    entry_price = rows[0]["close"]  # price when we entered current level

    # Daily tracking
    daily_returns = []

    for i in range(1, len(rows)):
        r_daily = daily_ret(i)

        # Portfolio return based on current level
        if level == 0:
            leverage = 1.0
        elif level == 1:
            leverage = 1.5  # 50% x1 + 50% x2
        else:
            leverage = 2.0

        port_ret = leverage * r_daily
        capital *= (1.0 + port_ret)
        daily_returns.append(port_ret)

        # Update max drawdown
        if capital > max_capital:
            max_capital = capital
        dd = (max_capital - capital) / max_capital
        if dd > max_dd:
            max_dd = dd

        # --- Decide level change ---
        # Check daily threshold
        daily_ok = abs(r_daily) >= daily_threshold

        # Check cost threshold (vs entry price)
        cost_change = (rows[i]["close"] - entry_price) / entry_price
        cost_ok = abs(cost_change) >= cost_threshold

        # Combined or individual
        if combined:
            should_change = daily_ok and cost_ok
        else:
            # If both thresholds > 0, either one triggers (OR logic by default)
            # But we separate daily-only and cost-only variants
            if cost_threshold > 0 and daily_threshold == 0:
                should_change = cost_ok
            elif daily_threshold > 0 and cost_threshold == 0:
                should_change = daily_ok
            else:
                should_change = daily_ok  # fallback

        if should_change:
            old_level = level
            if r_daily < 0:
                # Negative day → increase leverage (go up)
                level = min(2, level + 1)
            elif r_daily > 0:
                # Positive day → decrease leverage (go down)
                level = max(0, level - 1)

            if level != old_level:
                transitions += 1
                entry_price = rows[i]["close"]  # reset entry price on level change

    total_ret = (capital / 10000.0 - 1.0) * 100
    n_years = (rows[-1]["date"] - rows[0]["date"]).days / 365.25
    ann_ret = ((capital / 10000.0) ** (1.0 / n_years) - 1.0) * 100

    # Sharpe (annualized)
    if daily_returns:
        import statistics
        avg_r = statistics.mean(daily_returns)
        std_r = statistics.stdev(daily_returns) if len(daily_returns) > 1 else 1
        sharpe = (avg_r / std_r) * (252 ** 0.5) if std_r > 0 else 0
        vol = std_r * (252 ** 0.5) * 100
    else:
        sharpe = 0
        vol = 0

    return {
        "name": name,
        "total_ret": total_ret,
        "ann_ret": ann_ret,
        "max_dd": max_dd * 100,
        "sharpe": sharpe,
        "vol": vol,
        "transitions": transitions,
        "final": capital,
    }

# --- Buy & Hold benchmarks ---
def run_bh(leverage_name, leverage):
    capital = 10000.0
    max_capital = capital
    max_dd = 0.0
    daily_returns = []

    for i in range(1, len(rows)):
        r = daily_ret(i) * leverage
        capital *= (1.0 + r)
        daily_returns.append(r)
        if capital > max_capital:
            max_capital = capital
        dd = (max_capital - capital) / max_capital
        if dd > max_dd:
            max_dd = dd

    total_ret = (capital / 10000.0 - 1.0) * 100
    n_years = (rows[-1]["date"] - rows[0]["date"]).days / 365.25
    ann_ret = ((capital / 10000.0) ** (1.0 / n_years) - 1.0) * 100

    import statistics
    avg_r = statistics.mean(daily_returns)
    std_r = statistics.stdev(daily_returns)
    sharpe = (avg_r / std_r) * (252 ** 0.5) if std_r > 0 else 0
    vol = std_r * (252 ** 0.5) * 100

    return {
        "name": leverage_name,
        "total_ret": total_ret,
        "ann_ret": ann_ret,
        "max_dd": max_dd * 100,
        "sharpe": sharpe,
        "vol": vol,
        "transitions": 0,
        "final": capital,
    }

# --- Run all variants ---
results = []

# Benchmarks
results.append(run_bh("B&H x1 (PUST)", 1.0))
results.append(run_bh("B&H x2 (LQQ)", 2.0))

# Base ladder (no threshold)
results.append(run_ladder("BASE (seuil 0%)", daily_threshold=0.0))

# Daily threshold variants
for t in [0.3, 0.5, 0.75, 1.0, 1.5]:
    results.append(run_ladder(f"DAILY ≥{t}%", daily_threshold=t/100))

# Cost-based threshold variants
for t in [0.5, 1.0, 2.0, 3.0]:
    results.append(run_ladder(f"COST ≥{t}%", cost_threshold=t/100))

# Combined (AND)
results.append(run_ladder("COMBINED daily≥0.5% & cost≥1%", daily_threshold=0.005, cost_threshold=0.01, combined=True))
results.append(run_ladder("COMBINED daily≥0.3% & cost≥0.5%", daily_threshold=0.003, cost_threshold=0.005, combined=True))

# --- Print results ---
print()
print(f"{'Stratégie':<38} {'Total':>8} {'Ann.':>7} {'MaxDD':>7} {'Sharpe':>7} {'Vol':>7} {'Trans':>6}")
print("─" * 85)
for r in results:
    print(f"{r['name']:<38} {r['total_ret']:>+7.0f}% {r['ann_ret']:>+6.1f}% {r['max_dd']:>6.1f}% {r['sharpe']:>7.2f} {r['vol']:>6.1f}% {r['transitions']:>5}")

# --- Find best ---
print()
# Best by Sharpe among ladder variants
ladders = [r for r in results if r["name"] not in ["B&H x1 (PUST)", "B&H x2 (LQQ)"]]
best_sharpe = max(ladders, key=lambda r: r["sharpe"])
best_return = max(ladders, key=lambda r: r["total_ret"])
best_risk_adj = max(ladders, key=lambda r: r["total_ret"] / max(r["max_dd"], 1))

print(f"🏆 Meilleur Sharpe    : {best_sharpe['name']} (Sharpe {best_sharpe['sharpe']:.2f}, Return +{best_sharpe['total_ret']:.0f}%, DD {best_sharpe['max_dd']:.1f}%)")
print(f"🏆 Meilleur Return    : {best_return['name']} (Return +{best_return['total_ret']:.0f}%, Sharpe {best_return['sharpe']:.2f}, DD {best_return['max_dd']:.1f}%)")
print(f"🏆 Meilleur Risk/Rwd  : {best_risk_adj['name']} (Return/DD = {best_risk_adj['total_ret']/max(best_risk_adj['max_dd'],1):.1f})")

# --- Save CSV ---
with open("data/analyses/ladder_threshold_results.csv", "w") as f:
    f.write("strategy,total_return_pct,annualized_pct,max_drawdown_pct,sharpe,volatility_pct,transitions\n")
    for r in results:
        f.write(f"{r['name']},{r['total_ret']:.2f},{r['ann_ret']:.2f},{r['max_dd']:.2f},{r['sharpe']:.3f},{r['vol']:.2f},{r['transitions']}\n")

print("\n✅ Résultats sauvés dans data/analyses/ladder_threshold_results.csv")
