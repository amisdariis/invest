#!/usr/bin/env python3
"""
Asymmetric abs() thresholds for descent:
- cost >= +X% (take profit) → descend
- cost <= -Y% (crash protect) → descend
X and Y can be different.
Ascent always FREE (any negative day).
"""
import csv, math, os

CAPITAL = 10_000.0
TER_X1 = 0.0030 / 252
TER_X2 = 0.0060 / 252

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

def simulate(returns, up_thresh=0.02, down_thresh=0.02, descent_on_neg_day=False):
    """
    up_thresh:   descend if cost >= +up_thresh on positive day (take profit)
    down_thresh: descend if cost <= -down_thresh (crash protect)
                 if descent_on_neg_day=True: triggers on neg days too
                 if False: only on positive days (like current for the up side)
    """
    level = 0
    pv = CAPITAL
    entry_price = returns[0][2]
    max_val = CAPITAL
    max_dd = 0.0
    days_at = {0:0, 1:0, 2:0}
    transitions = 0
    bh2 = CAPITAL
    daily_rets = []

    for date, nasdaq_ret, price in returns:
        x1_pct, x2_pct = LEVELS[level]
        ret_x1 = nasdaq_ret - TER_X1
        ret_x2 = 2.0 * nasdaq_ret - TER_X2
        port_ret = x1_pct * ret_x1 + x2_pct * ret_x2
        pv *= (1 + port_ret)
        bh2 *= (1 + (2.0 * nasdaq_ret - TER_X2))
        daily_rets.append(port_ret)
        days_at[level] += 1

        if pv > max_val: max_val = pv
        dd = (max_val - pv) / max_val
        if dd > max_dd: max_dd = dd

        old = level
        cost = (price - entry_price) / entry_price if entry_price > 0 else 0

        descended = False

        # Crash protection descent (cost <= -down_thresh)
        if down_thresh > 0 and cost <= -down_thresh and level > 0:
            if descent_on_neg_day or nasdaq_ret > 0:
                level -= 1
                descended = True

        # Take profit descent (cost >= +up_thresh, only on positive day)
        if not descended and nasdaq_ret > 0 and cost >= up_thresh and level > 0:
            level -= 1
            descended = True

        # Ascent: FREE on negative day (if no crash descent happened)
        if not descended and nasdaq_ret < 0 and level < 2:
            level += 1

        if level != old:
            entry_price = price
            transitions += 1

    total_ret = (pv - CAPITAL) / CAPITAL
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
        'pct_at_lv2': days_at[2] / sum(days_at.values()) * 100,
        'bh2_ret': bh2_ret * 100,
    }

if __name__ == '__main__':
    csv_path = os.path.join(os.path.dirname(__file__), '..', 'data', 'daily', 'qqq_daily.csv')
    prices = load_prices(csv_path)
    returns = compute_returns(prices)
    print(f"Données: {returns[0][0]} → {returns[-1][0]} ({len(returns)} jours)\n")

    # Header
    print(f"{'Variante':<42} {'Return':>8} {'Ann.':>7} {'MaxDD':>7} {'Sharpe':>7} {'Vol':>6} {'Trans':>6} {'%Lv2':>6}")
    print('─' * 105)

    # Reference: current rule (symmetric |cost|>=2%)
    r = simulate(returns, up_thresh=0.02, down_thresh=0.02, descent_on_neg_day=False)
    print(f"{'ACTUEL: abs(cost)≥2% jour pos':<42} {r['total_ret']:>7.0f}% {r['ann_ret']:>6.1f}% {r['max_dd']:>6.1f}% {r['sharpe']:>7.2f} {r['vol']:>5.1f}% {r['transitions']:>5} {r['pct_at_lv2']:>5.1f}%")
    print('─' * 105)

    variants = [
        # (label, up_thresh, down_thresh, descent_on_neg_day)
        # Asymmetric: tight profit taking, loose crash protect
        ('Profit ≥1% / Crash ≤-3%',           0.01, 0.03, True),
        ('Profit ≥1% / Crash ≤-2%',           0.01, 0.02, True),
        ('Profit ≥2% / Crash ≤-1% (neg day)', 0.02, 0.01, True),
        ('Profit ≥2% / Crash ≤-2% (neg day)', 0.02, 0.02, True),
        ('Profit ≥2% / Crash ≤-3% (neg day)', 0.02, 0.03, True),
        ('Profit ≥2% / Crash ≤-5% (neg day)', 0.02, 0.05, True),
        ('Profit ≥3% / Crash ≤-2% (neg day)', 0.03, 0.02, True),
        ('Profit ≥3% / Crash ≤-1% (neg day)', 0.03, 0.01, True),
        ('Profit ≥1.5% / Crash ≤-2% (neg)',   0.015, 0.02, True),
        ('Profit ≥2% / NO crash protect',      0.02, 0.00, False),
        ('Profit ≥1% / NO crash protect',      0.01, 0.00, False),
        ('Profit ≥3% / NO crash protect',      0.03, 0.00, False),
    ]

    for label, up_t, down_t, neg_day in variants:
        r = simulate(returns, up_thresh=up_t, down_thresh=down_t, descent_on_neg_day=neg_day)
        print(f"{label:<42} {r['total_ret']:>7.0f}% {r['ann_ret']:>6.1f}% {r['max_dd']:>6.1f}% {r['sharpe']:>7.2f} {r['vol']:>5.1f}% {r['transitions']:>5} {r['pct_at_lv2']:>5.1f}%")
