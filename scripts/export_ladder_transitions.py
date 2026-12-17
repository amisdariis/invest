#!/usr/bin/env python3
"""
Export Ladder Transitions — Génère ladder_transitions.json
==========================================================
Produit un JSON avec :
  - equity: courbe equity échantillonnée (date, valeur, niveau, prix Nasdaq)
  - transitions: liste des changements de niveau avec direction et cost
"""

import csv
import json
import os
import sys
from datetime import datetime

# ─── Configuration ──────────────────────────────────────────────
CAPITAL_INITIAL = 10_000.0
TER_X1_ANNUAL = 0.0030
TER_X2_ANNUAL = 0.0060
TRADING_DAYS_YEAR = 252
DESCENT_THRESHOLD = 0.02

TER_X1_DAILY = TER_X1_ANNUAL / TRADING_DAYS_YEAR
TER_X2_DAILY = TER_X2_ANNUAL / TRADING_DAYS_YEAR

LEVELS = {
    0: {"x1_pct": 1.00, "x2_pct": 0.00},
    1: {"x1_pct": 0.50, "x2_pct": 0.50},
    2: {"x1_pct": 0.00, "x2_pct": 1.00},
}


def main():
    base_dir = os.path.dirname(__file__)
    csv_path = os.path.join(base_dir, '..', 'data', 'daily', 'qqq_daily.csv')
    out_path = os.path.join(base_dir, '..', 'docs', 'data', 'ladder_transitions.json')

    # Charger les prix
    prices = []
    with open(csv_path) as f:
        for row in csv.DictReader(f):
            prices.append((row['Date'], float(row['Close'])))
    prices.sort(key=lambda x: x[0])

    # Rendements quotidiens
    returns = []
    for i in range(1, len(prices)):
        ret = (prices[i][1] - prices[i-1][1]) / prices[i-1][1]
        returns.append({
            'date': prices[i][0],
            'ret': ret,
            'price': prices[i][1],
        })

    # Simulation avec tracking des transitions
    level = 0
    portfolio = CAPITAL_INITIAL
    level_entry_price = returns[0]['price']
    bh_x1 = CAPITAL_INITIAL
    bh_x2 = CAPITAL_INITIAL

    equity_full = []
    transitions = []

    for r in returns:
        nasdaq_ret = r['ret']
        price = r['price']

        ret_x1 = nasdaq_ret - TER_X1_DAILY
        ret_x2 = 2.0 * nasdaq_ret - TER_X2_DAILY

        cfg = LEVELS[level]
        port_ret = cfg["x1_pct"] * ret_x1 + cfg["x2_pct"] * ret_x2
        portfolio *= (1 + port_ret)
        bh_x1 *= (1 + ret_x1)
        bh_x2 *= (1 + ret_x2)

        equity_full.append({
            'd': r['date'],
            'v': round(portfolio, 0),
            'lv': level,
            'p': round(price, 2),
            'bh1': round(bh_x1, 0),
            'bh2': round(bh_x2, 0),
        })

        # Transition
        old_level = level
        cost = (price - level_entry_price) / level_entry_price if level_entry_price > 0 else 0

        if nasdaq_ret < 0:
            level = min(level + 1, 2)
        elif nasdaq_ret > 0 and abs(cost) >= DESCENT_THRESHOLD:
            level = max(level - 1, 0)

        if level != old_level:
            level_entry_price = price
            transitions.append({
                'd': r['date'],
                'from': old_level,
                'to': level,
                'dir': 'up' if level > old_level else 'down',
                'cost': round(cost * 100, 2),
                'ret': round(nasdaq_ret * 100, 2),
                'p': round(price, 2),
                'v': round(portfolio, 0),
            })

    # Échantillonner la courbe equity (1 point / 2 jours pour garder la lisibilité)
    step = 2
    equity_sampled = equity_full[::step]
    if equity_full[-1] not in equity_sampled:
        equity_sampled.append(equity_full[-1])

    # Stats
    up_count = sum(1 for t in transitions if t['dir'] == 'up')
    down_count = sum(1 for t in transitions if t['dir'] == 'down')

    output = {
        "generated": datetime.now().strftime('%Y-%m-%d %H:%M'),
        "period": f"{returns[0]['date']} → {returns[-1]['date']}",
        "totalDays": len(returns),
        "totalTransitions": len(transitions),
        "upCount": up_count,
        "downCount": down_count,
        "descentThreshold": DESCENT_THRESHOLD,
        "equity": equity_sampled,
        "transitions": transitions,
    }

    with open(out_path, 'w') as f:
        json.dump(output, f, separators=(',', ':'))

    size_kb = os.path.getsize(out_path) / 1024
    print(f"✅ {out_path}")
    print(f"   {len(equity_sampled)} points equity, {len(transitions)} transitions")
    print(f"   ↑ {up_count} montées, ↓ {down_count} descentes")
    print(f"   {size_kb:.1f} KB")


if __name__ == '__main__':
    main()
