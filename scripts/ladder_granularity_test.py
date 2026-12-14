#!/usr/bin/env python3
"""
Test granularité de paliers avec stratégie asymétrique (UP free, DOWN cost≥2%).

3 configurations :
  - 3 niveaux (50%) : 0%, 50%, 100% LQQ  → paliers actuels
  - 4 niveaux (33%) : 0%, 33%, 67%, 100% LQQ
  - 5 niveaux (25%) : 0%, 25%, 50%, 75%, 100% LQQ
"""

import csv, statistics
from datetime import datetime

rows = []
with open("data/daily/qqq_daily.csv") as f:
    reader = csv.DictReader(f)
    for r in reader:
        dt = datetime.strptime(r["Date"], "%Y-%m-%d")
        if dt.weekday() >= 5:
            continue
        rows.append({"date": dt, "close": float(r["Close"])})

print(f"Loaded {len(rows)} trading days ({rows[0]['date'].date()} → {rows[-1]['date'].date()})\n")

def daily_ret(i):
    if i == 0: return 0.0
    return rows[i]["close"] / rows[i-1]["close"] - 1.0

def run(name, n_levels, down_cost_thr=0.02):
    """
    n_levels: number of levels (3 = current, 4 = 33% steps, 5 = 25% steps)
    Each level has LQQ allocation = level / (n_levels - 1)
    Leverage = 1 + lqq_pct * 1 (since LQQ is 2x and L8IN is 1x)
    """
    max_level = n_levels - 1

    # Build leverage table
    leverages = []
    level_names = []
    for lv in range(n_levels):
        lqq_pct = lv / max_level
        # Effective leverage: (1-lqq_pct)*1 + lqq_pct*2 = 1 + lqq_pct
        lev = 1.0 + lqq_pct
        leverages.append(lev)
        level_names.append(f"L{lv}: {lqq_pct*100:.0f}% LQQ (×{lev:.2f})")

    capital = 10000.0
    level = 0
    transitions = 0
    max_capital = capital
    max_dd = 0.0
    entry_price = rows[0]["close"]
    daily_returns = []

    for i in range(1, len(rows)):
        r = daily_ret(i)
        leverage = leverages[level]
        port_ret = leverage * r
        capital *= (1.0 + port_ret)
        daily_returns.append(port_ret)

        if capital > max_capital: max_capital = capital
        dd = (max_capital - capital) / max_capital
        if dd > max_dd: max_dd = dd

        cost_change = (rows[i]["close"] - entry_price) / entry_price

        old_level = level
        if r < 0:
            # Negative day → UP free: increase leverage immediately
            level = min(max_level, level + 1)
        elif r > 0:
            # Positive day → DOWN only if cost ≥ threshold
            if cost_change >= down_cost_thr:
                level = max(0, level - 1)

        if level != old_level:
            transitions += 1
            entry_price = rows[i]["close"]

    total_ret = (capital / 10000.0 - 1.0) * 100
    n_years = (rows[-1]["date"] - rows[0]["date"]).days / 365.25
    ann_ret = ((capital / 10000.0) ** (1.0 / n_years) - 1.0) * 100
    avg_r = statistics.mean(daily_returns)
    std_r = statistics.stdev(daily_returns)
    sharpe = (avg_r / std_r) * (252**0.5) if std_r > 0 else 0
    vol = std_r * (252**0.5) * 100

    return {"name": name, "total_ret": total_ret, "ann_ret": ann_ret,
            "max_dd": max_dd*100, "sharpe": sharpe, "vol": vol,
            "transitions": transitions, "final": capital,
            "n_levels": n_levels, "leverages": leverages, "level_names": level_names}


def bh(name, lev):
    capital = 10000.0; mc = capital; mdd = 0.0; dr = []
    for i in range(1, len(rows)):
        r = daily_ret(i) * lev; capital *= (1+r); dr.append(r)
        if capital > mc: mc = capital
        d = (mc-capital)/mc
        if d > mdd: mdd = d
    tr = (capital/10000-1)*100; ny = (rows[-1]["date"]-rows[0]["date"]).days/365.25
    ar = ((capital/10000)**(1/ny)-1)*100
    s = (statistics.mean(dr)/statistics.stdev(dr))*(252**0.5)
    v = statistics.stdev(dr)*(252**0.5)*100
    return {"name": name, "total_ret": tr, "ann_ret": ar, "max_dd": mdd*100,
            "sharpe": s, "vol": v, "transitions": 0, "final": capital}

results = []
results.append(bh("B&H x1", 1.0))
results.append(bh("B&H x1.5", 1.5))
results.append(bh("B&H x2", 2.0))

# Test different cost thresholds for each granularity
for cost_thr in [0.0, 0.01, 0.02, 0.03, 0.05]:
    thr_label = f"cost≥{cost_thr*100:.0f}%" if cost_thr > 0 else "free"
    for n_levels, step_label in [(3, "50%"), (4, "33%"), (5, "25%")]:
        name = f"{n_levels}niv({step_label}) UP free DOWN {thr_label}"
        results.append(run(name, n_levels=n_levels, down_cost_thr=cost_thr))

print(f"{'Stratégie':<45} {'Total':>8} {'Ann.':>7} {'MaxDD':>7} {'Sharpe':>7} {'Vol':>7} {'Trans':>6} {'Ret/DD':>7}")
print("─" * 100)
for r in results:
    ret_dd = r['total_ret'] / max(r['max_dd'], 1)
    marker = " ⭐" if r.get("n_levels") and r["sharpe"] >= 1.0 else ""
    print(f"{r['name']:<45} {r['total_ret']:>+7.0f}% {r['ann_ret']:>+6.1f}% {r['max_dd']:>6.1f}% {r['sharpe']:>7.2f} {r['vol']:>6.1f}% {r['transitions']:>5} {ret_dd:>6.1f}{marker}")

# Find best per category
print("\n" + "═" * 100)
print("COMPARAISON PAR GRANULARITÉ (meilleur cost threshold pour chaque)")
print("═" * 100)

for n_levels, step_label in [(3, "50%"), (4, "33%"), (5, "25%")]:
    subset = [r for r in results if r.get("n_levels") == n_levels]
    best = max(subset, key=lambda r: r["sharpe"])
    best_ret = max(subset, key=lambda r: r["total_ret"])
    print(f"\n{n_levels} niveaux (paliers {step_label}):")
    print(f"  Meilleur Sharpe : {best['name']} → Sharpe {best['sharpe']:.2f}, +{best['total_ret']:.0f}%, DD {best['max_dd']:.1f}%, {best['transitions']} trans, ann. {best['ann_ret']:.1f}%")
    print(f"  Meilleur Return : {best_ret['name']} → +{best_ret['total_ret']:.0f}%, Sharpe {best_ret['sharpe']:.2f}, DD {best_ret['max_dd']:.1f}%")

# Overall best
ladders = [r for r in results if r.get("n_levels")]
best_overall = max(ladders, key=lambda r: r["sharpe"])
best_ret_overall = max(ladders, key=lambda r: r["total_ret"])
best_rr = max(ladders, key=lambda r: r["total_ret"]/max(r["max_dd"],1))

print(f"\n{'═'*100}")
print(f"🏆 MEILLEUR GLOBAL Sharpe : {best_overall['name']} → Sharpe {best_overall['sharpe']:.2f}, +{best_overall['total_ret']:.0f}%, DD {best_overall['max_dd']:.1f}%, {best_overall['transitions']} trans")
print(f"🏆 MEILLEUR GLOBAL Return : {best_ret_overall['name']} → +{best_ret_overall['total_ret']:.0f}%, Sharpe {best_ret_overall['sharpe']:.2f}, DD {best_ret_overall['max_dd']:.1f}%")
print(f"🏆 MEILLEUR GLOBAL Ret/DD : {best_rr['name']} → ratio {best_rr['total_ret']/max(best_rr['max_dd'],1):.1f}")

# Simulate current state for the best strategy
print(f"\n{'═'*100}")
print("SIMULATION ÉTAT ACTUEL (depuis oct 2026)")
print("═" * 100)

for n_levels, step_label in [(3, "50%"), (4, "33%"), (5, "25%")]:
    max_level = n_levels - 1
    leverages = [1.0 + lv/max_level for lv in range(n_levels)]
    level = 0
    entry_price = rows[0]["close"]
    transitions = 0

    # Find Oct 7 2026 index
    oct7_idx = None
    for i, row in enumerate(rows):
        if row["date"] >= datetime(2026, 10, 7):
            oct7_idx = i
            break

    if oct7_idx is None:
        oct7_idx = len(rows) - 60  # fallback

    # Run from start to get current state
    for i in range(1, len(rows)):
        r = daily_ret(i)
        cost_change = (rows[i]["close"] - entry_price) / entry_price
        old_level = level
        if r < 0:
            level = min(max_level, level + 1)
        elif r > 0:
            if cost_change >= 0.02:
                level = max(0, level - 1)
        if level != old_level:
            transitions += 1
            entry_price = rows[i]["close"]

    last_price = rows[-1]["close"]
    cost_pct = (last_price - entry_price) / entry_price * 100
    descent_target = entry_price * 1.02
    lqq_pct = level / max_level * 100

    print(f"\n{n_levels} niveaux (paliers {step_label}):")
    print(f"  Niveau actuel : {level}/{max_level} ({lqq_pct:.0f}% LQQ, levier ×{leverages[level]:.2f})")
    print(f"  Entry price   : ${entry_price:.2f}")
    print(f"  Last close    : ${last_price:.2f} ({cost_pct:+.1f}% vs entry)")
    print(f"  Descente si   : Nasdaq ≥ ${descent_target:.2f} ({(descent_target/last_price-1)*100:+.1f}%)")
    print(f"  Transitions   : {transitions}")

# Save results
with open("data/analyses/ladder_granularity_results.csv", "w") as f:
    f.write("strategy,n_levels,total_return_pct,annualized_pct,max_drawdown_pct,sharpe,volatility_pct,transitions\n")
    for r in results:
        f.write(f"{r['name']},{r.get('n_levels',0)},{r['total_ret']:.2f},{r['ann_ret']:.2f},{r['max_dd']:.2f},{r['sharpe']:.3f},{r['vol']:.2f},{r['transitions']}\n")
print(f"\n✅ Résultats sauvés dans data/analyses/ladder_granularity_results.csv")
