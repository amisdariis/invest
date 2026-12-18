#!/usr/bin/env python3
"""
Compare ascent filters for PEA Leverage Ladder.
Tests: FREE (any neg), -0.25%, -0.50%, -0.75%, -1.00%
"""
import csv, math, sys, os

CAPITAL = 10_000.0
TER_X1 = 0.0030 / 252
TER_X2 = 0.0060 / 252
DESCENT_THRESHOLD = 0.02

LEVELS = {
    0: (1.00, 0.00),
    1: (0.50, 0.50),
    2: (0.00, 1.00),
}

def load_prices(path):
    prices = []
    with open(path) as f:
        for row in csv.DictReader(f):
            prices.append((row['Date'], float(row['Close'])))
    prices.sort(key=lambda x: x[0])
    return prices

def compute_returns(prices):
    return [(prices[i][0], (prices[i][1]-prices[i-1][1])/prices[i-1][1], prices[i][1])
            for i in range(1, len(prices))]

def simulate(returns, ascent_threshold=0.0):
    """ascent_threshold: e.g. -0.005 means day must be <= -0.5% to trigger ascent"""
    level = 0
    pv = CAPITAL
    entry_price = returns[0][2]
    max_val = CAPITAL
    max_dd = 0.0
    days_at = {0:0, 1:0, 2:0}
    transitions = 0
    bh1 = CAPITAL
    bh2 = CAPITAL

    daily_rets = []

    for date, nasdaq_ret, price in returns:
        x1_pct, x2_pct = LEVELS[level]
        ret_x1 = nasdaq_ret - TER_X1
        ret_x2 = 2.0 * nasdaq_ret - TER_X2
        port_ret = x1_pct * ret_x1 + x2_pct * ret_x2
        pv *= (1 + port_ret)
        bh1 *= (1 + ret_x1)
        bh2 *= (1 + ret_x2)
        daily_rets.append(port_ret)
        days_at[level] += 1

        if pv > max_val: max_val = pv
        dd = (max_val - pv) / max_val
        if dd > max_dd: max_dd = dd

        old = level
        cost = (price - entry_price) / entry_price if entry_price > 0 else 0

        if nasdaq_ret <= ascent_threshold:  # ascent: day loss must exceed threshold
            level = min(level + 1, 2)
        elif nasdaq_ret > 0 and abs(cost) >= DESCENT_THRESHOLD:
            level = max(level - 1, 0)

        if level != old:
            entry_price = price
            transitions += 1

    total_ret = (pv - CAPITAL) / CAPITAL
    bh1_ret = (bh1 - CAPITAL) / CAPITAL
    bh2_ret = (bh2 - CAPITAL) / CAPITAL

    mean_r = sum(daily_rets) / len(daily_rets)
    var_r = sum((r - mean_r)**2 for r in daily_rets) / len(daily_rets)
    vol = math.sqrt(var_r) * math.sqrt(252)
    rf = 0.03 / 252
    sharpe = ((mean_r - rf) / math.sqrt(var_r)) * math.sqrt(252) if var_r > 0 else 0

    n_years = len(returns) / 252
    ann_ret = (1 + total_ret) ** (1/n_years) - 1 if n_years > 0 else 0

    return {
        'total_ret': total_ret * 100,
        'ann_ret': ann_ret * 100,
        'max_dd': max_dd * 100,
        'sharpe': sharpe,
        'vol': vol * 100,
        'transitions': transitions,
        'days_at': days_at,
        'bh1_ret': bh1_ret * 100,
        'bh2_ret': bh2_ret * 100,
        'pct_at_lv2': days_at[2] / sum(days_at.values()) * 100,
    }

if __name__ == '__main__':
    csv_path = os.path.join(os.path.dirname(__file__), '..', 'data', 'daily', 'qqq_daily.csv')
    prices = load_prices(csv_path)
    returns = compute_returns(prices)
    print(f"Données: {returns[0][0]} → {returns[-1][0]} ({len(returns)} jours)\n")

    thresholds = [0.0, -0.0025, -0.005, -0.0075, -0.01]
    labels = ['LIBRE (tout négatif)', '≤ -0.25%', '≤ -0.50%', '≤ -0.75%', '≤ -1.00%']

    print(f"{'Seuil montée':<22} {'Return':>8} {'Ann.':>7} {'MaxDD':>7} {'Sharpe':>7} {'Vol':>6} {'Trans':>6} {'%Lv2':>6} {'B&H×2':>8}")
    print('─' * 95)

    for thresh, label in zip(thresholds, labels):
        r = simulate(returns, ascent_threshold=thresh)
        print(f"{label:<22} {r['total_ret']:>7.0f}% {r['ann_ret']:>6.1f}% {r['max_dd']:>6.1f}% {r['sharpe']:>7.2f} {r['vol']:>5.1f}% {r['transitions']:>5} {r['pct_at_lv2']:>5.1f}% {r['bh2_ret']:>7.0f}%")
