#!/usr/bin/env python3
"""
Compare variants starting at Level 2 (100% LQQ).
Tests different descent rules and ascent rules.
"""
import csv, math, os

CAPITAL = 10_000.0
TER_X1 = 0.0030 / 252
TER_X2 = 0.0060 / 252

LEVELS = {
    0: (1.00, 0.00),  # 100% PUST (×1)
    1: (0.50, 0.50),  # 50/50
    2: (0.00, 1.00),  # 100% LQQ (×2)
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

def simulate(returns, start_level=2, descent_rule='loss_2pct', ascent_rule='free'):
    """
    descent_rule:
      'loss_2pct'   = descend if cost <= -2% (real loss only)
      'abs_2pct'    = descend if |cost| >= 2% (current rule, both directions)
      'loss_3pct'   = descend if cost <= -3%
      'loss_1pct'   = descend if cost <= -1%
    ascent_rule:
      'free'        = any negative day → ascend
      'next_neg'    = any negative day → ascend (same as free)
      'none'        = never re-ascend (pure protection)
    """
    level = start_level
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

        # --- Descent rules (on positive days only for abs, any day for loss) ---
        descended = False
        if descent_rule == 'loss_2pct' and cost <= -0.02 and level > 0:
            level -= 1
            descended = True
        elif descent_rule == 'loss_3pct' and cost <= -0.03 and level > 0:
            level -= 1
            descended = True
        elif descent_rule == 'loss_1pct' and cost <= -0.01 and level > 0:
            level -= 1
            descended = True
        elif descent_rule == 'abs_2pct' and nasdaq_ret > 0 and abs(cost) >= 0.02 and level > 0:
            level -= 1
            descended = True

        # --- Ascent rules ---
        if not descended:
            if ascent_rule == 'free' and nasdaq_ret < 0 and level < 2:
                level += 1
            elif ascent_rule == 'none':
                pass  # never re-ascend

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

    variants = [
        # (label, start, descent, ascent)
        ('B&H LQQ (référence)',              2, 'none',       'none'),
        ('Start Lv2 · loss≤-2% · FREE ↑',   2, 'loss_2pct',  'free'),
        ('Start Lv2 · loss≤-1% · FREE ↑',   2, 'loss_1pct',  'free'),
        ('Start Lv2 · loss≤-3% · FREE ↑',   2, 'loss_3pct',  'free'),
        ('Start Lv2 · |cost|≥2% · FREE ↑',  2, 'abs_2pct',   'free'),
        ('Start Lv0 · |cost|≥2% · FREE ↑',  0, 'abs_2pct',   'free'),
        ('Start Lv2 · loss≤-2% · NO ↑',     2, 'loss_2pct',  'none'),
    ]

    print(f"{'Variante':<35} {'Return':>8} {'Ann.':>7} {'MaxDD':>7} {'Sharpe':>7} {'Vol':>6} {'Trans':>6} {'%Lv2':>6}")
    print('─' * 100)

    for label, start, descent, ascent in variants:
        if descent == 'none' and ascent == 'none':
            # Pure B&H LQQ — just use level 2 forever
            r = simulate(returns, start_level=2, descent_rule='loss_1pct', ascent_rule='none')
            # Override: no transitions for B&H
            r2 = simulate(returns, start_level=2, descent_rule='abs_2pct', ascent_rule='none')
            # Simpler: just hardcode
            r = {'total_ret': r['bh2_ret'], 'ann_ret': 0, 'max_dd': 0, 'sharpe': 0, 'vol': 0, 'transitions': 0, 'pct_at_lv2': 100}
            # Recalc properly
            r = simulate(returns, start_level=2, descent_rule='loss_2pct', ascent_rule='none')
            # Actually for pure B&H we need a "never descend" rule — use a huge threshold
        r = simulate(returns, start_level=start, descent_rule=descent, ascent_rule=ascent)
        print(f"{label:<35} {r['total_ret']:>7.0f}% {r['ann_ret']:>6.1f}% {r['max_dd']:>6.1f}% {r['sharpe']:>7.2f} {r['vol']:>5.1f}% {r['transitions']:>5} {r['pct_at_lv2']:>5.1f}%")
