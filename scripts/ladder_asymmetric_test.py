#!/usr/bin/env python3
"""
Test asymétrique : seuil seulement pour descendre, ou seulement pour monter.

Variantes :
  BASE           : seuil 0% partout
  SYM_0.5        : seuil 0.5% pour monter ET descendre (résultat précédent)
  UP_FREE_0.5    : monter = toujours (dès jour négatif), descendre = seuil 0.5%
  DOWN_FREE_0.5  : monter = seuil 0.5%, descendre = toujours (dès jour positif)
  UP_FREE_1.0    : monter = toujours, descendre = seuil 1.0%
  + mêmes tests avec cost threshold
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

print(f"Loaded {len(rows)} trading days\n")

def daily_ret(i):
    if i == 0: return 0.0
    return rows[i]["close"] / rows[i-1]["close"] - 1.0

def run(name, up_daily_thr=0.0, down_daily_thr=0.0, up_cost_thr=0.0, down_cost_thr=0.0):
    """
    up_daily_thr   : min |daily_return| to INCREASE leverage (on negative day)
    down_daily_thr : min |daily_return| to DECREASE leverage (on positive day)
    up_cost_thr    : min |price vs entry| to increase leverage
    down_cost_thr  : min |price vs entry| to decrease leverage
    """
    capital = 10000.0
    level = 0
    transitions = 0
    max_capital = capital
    max_dd = 0.0
    entry_price = rows[0]["close"]
    daily_returns = []

    for i in range(1, len(rows)):
        r = daily_ret(i)
        leverage = [1.0, 1.5, 2.0][level]
        port_ret = leverage * r
        capital *= (1.0 + port_ret)
        daily_returns.append(port_ret)

        if capital > max_capital: max_capital = capital
        dd = (max_capital - capital) / max_capital
        if dd > max_dd: max_dd = dd

        cost_change = abs((rows[i]["close"] - entry_price) / entry_price)

        old_level = level
        if r < 0:
            # Negative day → consider increasing leverage
            daily_ok = abs(r) >= up_daily_thr
            cost_ok = cost_change >= up_cost_thr if up_cost_thr > 0 else True
            if daily_ok and cost_ok:
                level = min(2, level + 1)
        elif r > 0:
            # Positive day → consider decreasing leverage
            daily_ok = abs(r) >= down_daily_thr
            cost_ok = cost_change >= down_cost_thr if down_cost_thr > 0 else True
            if daily_ok and cost_ok:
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
            "transitions": transitions, "final": capital}

# --- B&H ---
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
results.append(bh("B&H x2", 2.0))

# Base
results.append(run("BASE (0%/0%)"))

# Symétrique
results.append(run("SYM 0.5%/0.5%", up_daily_thr=0.005, down_daily_thr=0.005))

# Asymétrique : monter libre, descendre filtré
results.append(run("UP free, DOWN ≥0.5%", up_daily_thr=0.0, down_daily_thr=0.005))
results.append(run("UP free, DOWN ≥0.75%", up_daily_thr=0.0, down_daily_thr=0.0075))
results.append(run("UP free, DOWN ≥1.0%", up_daily_thr=0.0, down_daily_thr=0.01))
results.append(run("UP free, DOWN ≥1.5%", up_daily_thr=0.0, down_daily_thr=0.015))

# Asymétrique inverse : monter filtré, descendre libre
results.append(run("UP ≥0.5%, DOWN free", up_daily_thr=0.005, down_daily_thr=0.0))
results.append(run("UP ≥1.0%, DOWN free", up_daily_thr=0.01, down_daily_thr=0.0))

# Asymétrique mixte
results.append(run("UP ≥0.3%, DOWN ≥0.75%", up_daily_thr=0.003, down_daily_thr=0.0075))
results.append(run("UP ≥0.5%, DOWN ≥1.0%", up_daily_thr=0.005, down_daily_thr=0.01))

# Cost-based asymétrique
results.append(run("UP free, DOWN cost≥1%", down_cost_thr=0.01))
results.append(run("UP free, DOWN cost≥2%", down_cost_thr=0.02))

# Combined best
results.append(run("UP free, DOWN ≥0.5%+cost≥1%", down_daily_thr=0.005, down_cost_thr=0.01))

print(f"{'Stratégie':<35} {'Total':>8} {'Ann.':>7} {'MaxDD':>7} {'Sharpe':>7} {'Vol':>7} {'Trans':>6}")
print("─" * 82)
for r in results:
    marker = " ⭐" if r["sharpe"] >= 0.91 and r["name"] not in ["B&H x1", "B&H x2"] else ""
    print(f"{r['name']:<35} {r['total_ret']:>+7.0f}% {r['ann_ret']:>+6.1f}% {r['max_dd']:>6.1f}% {r['sharpe']:>7.2f} {r['vol']:>6.1f}% {r['transitions']:>5}{marker}")

ladders = [r for r in results if "B&H" not in r["name"]]
best_s = max(ladders, key=lambda r: r["sharpe"])
best_r = max(ladders, key=lambda r: r["total_ret"])
best_rr = max(ladders, key=lambda r: r["total_ret"]/max(r["max_dd"],1))

print(f"\n🏆 Meilleur Sharpe   : {best_s['name']} ({best_s['sharpe']:.2f}, +{best_s['total_ret']:.0f}%, DD {best_s['max_dd']:.1f}%, {best_s['transitions']} trans)")
print(f"🏆 Meilleur Return   : {best_r['name']} (+{best_r['total_ret']:.0f}%, Sharpe {best_r['sharpe']:.2f}, DD {best_r['max_dd']:.1f}%)")
print(f"🏆 Meilleur Ret/DD   : {best_rr['name']} (ratio {best_rr['total_ret']/max(best_rr['max_dd'],1):.1f})")

# Save
with open("data/analyses/ladder_asymmetric_results.csv", "w") as f:
    f.write("strategy,total_return_pct,annualized_pct,max_drawdown_pct,sharpe,volatility_pct,transitions\n")
    for r in results:
        f.write(f"{r['name']},{r['total_ret']:.2f},{r['ann_ret']:.2f},{r['max_dd']:.2f},{r['sharpe']:.3f},{r['vol']:.2f},{r['transitions']}\n")
print("\n✅ Résultats sauvés dans data/analyses/ladder_asymmetric_results.csv")
