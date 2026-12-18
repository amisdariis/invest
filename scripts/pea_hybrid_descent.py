#!/usr/bin/env python3
"""
Hybrid descent: descend on positive day if |cost|>=2% (current)
              + descend on negative day if cost <= -2% (crash protection)
Also simulate specific sequences to understand behavior.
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

def simulate(returns, start_level=0, mode='current'):
    """
    mode:
      'current'    = descend only on pos day if |cost|>=2%, ascend FREE
      'hybrid'     = current + also descend on neg day if cost<=-2%
      'hybrid_3'   = current + also descend on neg day if cost<=-3%
      'hybrid_1'   = current + also descend on neg day if cost<=-1%
      'bh_lqq'     = buy & hold LQQ (no transitions)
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

        if mode == 'bh_lqq':
            continue

        old = level
        cost = (price - entry_price) / entry_price if entry_price > 0 else 0

        if mode == 'current':
            # Current rule: ascend FREE on neg, descend on pos if |cost|>=2%
            if nasdaq_ret < 0:
                level = min(level + 1, 2)
            elif nasdaq_ret > 0 and abs(cost) >= 0.02:
                level = max(level - 1, 0)

        elif mode in ('hybrid', 'hybrid_3', 'hybrid_1'):
            neg_thresh = {'hybrid': -0.02, 'hybrid_3': -0.03, 'hybrid_1': -0.01}[mode]

            if nasdaq_ret < 0:
                # Crash protection: descend if losing >= threshold
                if cost <= neg_thresh and level > 0:
                    level -= 1  # Descend for crash protection
                else:
                    level = min(level + 1, 2)  # Normal: ascend FREE
            elif nasdaq_ret > 0 and abs(cost) >= 0.02:
                level = max(level - 1, 0)  # Current descent rule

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
        'days_at': days_at,
        'bh2_ret': bh2_ret * 100,
        'pct_at_lv2': days_at[2] / sum(days_at.values()) * 100,
    }

def simulate_sequence(sequence, start_level=1, entry_price=667.39, mode='current'):
    """Simulate a specific daily return sequence and print step by step."""
    level = start_level
    ep = entry_price
    price = entry_price

    print(f"\n{'Jour':<5} {'Nasdaq':>7} {'Prix':>8} {'Cost':>7} {'Action':<35} {'Niv':>4} {'Entry':>8}")
    print('─' * 85)
    print(f"{'J0':<5} {'—':>7} {price:>8.2f} {'—':>7} {'État initial':<35} {level:>4} {ep:>8.2f}")

    for i, ret in enumerate(sequence):
        price = price * (1 + ret)
        cost = (price - ep) / ep
        old = level
        action = ''

        neg_thresh = -0.02

        if mode == 'current':
            if ret < 0:
                if level < 2:
                    level += 1
                    action = f'jour négatif → MONTE Niv {level}'
                else:
                    action = f'jour négatif, plafond Niv 2'
            elif ret > 0 and abs(cost) >= 0.02:
                if level > 0:
                    level -= 1
                    action = f'|cost|={abs(cost):.1%}≥2% + positif → DESCEND Niv {level}'
                else:
                    action = f'plancher Niv 0'
            else:
                action = f'pas de signal (cost={cost:+.1%})'

        elif mode == 'hybrid':
            if ret < 0:
                if cost <= neg_thresh and level > 0:
                    level -= 1
                    action = f'⚠️ CRASH PROTECT: cost={cost:+.1%}≤-2% → DESCEND Niv {level}'
                elif level < 2:
                    level += 1
                    action = f'jour négatif → MONTE Niv {level}'
                else:
                    action = f'jour négatif, plafond Niv 2'
            elif ret > 0 and abs(cost) >= 0.02:
                if level > 0:
                    level -= 1
                    action = f'|cost|={abs(cost):.1%}≥2% + positif → DESCEND Niv {level}'
                else:
                    action = f'plancher Niv 0'
            else:
                action = f'pas de signal (cost={cost:+.1%})'

        if level != old:
            ep = price

        print(f"J{i+1:<4} {ret:>+6.1%} {price:>8.2f} {cost:>+6.1%} {action:<35} {level:>4} {ep:>8.2f}")


if __name__ == '__main__':
    csv_path = os.path.join(os.path.dirname(__file__), '..', 'data', 'daily', 'qqq_daily.csv')
    prices = load_prices(csv_path)
    returns = compute_returns(prices)
    print(f"═══ BACKTEST 10 ANS ═══")
    print(f"Données: {returns[0][0]} → {returns[-1][0]} ({len(returns)} jours)\n")

    variants = [
        ('B&H LQQ',                        0, 'bh_lqq'),
        ('Actuel: |cost|≥2% pos · FREE ↑', 0, 'current'),
        ('Hybrid: + crash ≤-1% neg',        0, 'hybrid_1'),
        ('Hybrid: + crash ≤-2% neg',        0, 'hybrid'),
        ('Hybrid: + crash ≤-3% neg',        0, 'hybrid_3'),
    ]

    print(f"{'Variante':<35} {'Return':>8} {'Ann.':>7} {'MaxDD':>7} {'Sharpe':>7} {'Vol':>6} {'Trans':>6} {'%Lv2':>6}")
    print('─' * 100)

    for label, start, mode in variants:
        r = simulate(returns, start_level=start, mode=mode)
        print(f"{label:<35} {r['total_ret']:>7.0f}% {r['ann_ret']:>6.1f}% {r['max_dd']:>6.1f}% {r['sharpe']:>7.2f} {r['vol']:>5.1f}% {r['transitions']:>5} {r['pct_at_lv2']:>5.1f}%")

    # ═══ SEQUENCE SIMULATIONS ═══
    print(f"\n\n═══ SCÉNARIO: 3 jours -1%, 1 jour +1%, 3 jours -1% ═══")
    seq = [-0.01, -0.01, -0.01, +0.01, -0.01, -0.01, -0.01]
    print("\n▸ Règle ACTUELLE:")
    simulate_sequence(seq, start_level=1, mode='current')
    print("\n▸ Règle HYBRIDE (crash protect ≤-2%):")
    simulate_sequence(seq, start_level=1, mode='hybrid')

    print(f"\n\n═══ SCÉNARIO: 5 jours -1% (crash linéaire) ═══")
    seq2 = [-0.01, -0.01, -0.01, -0.01, -0.01]
    print("\n▸ Règle ACTUELLE:")
    simulate_sequence(seq2, start_level=1, mode='current')
    print("\n▸ Règle HYBRIDE (crash protect ≤-2%):")
    simulate_sequence(seq2, start_level=1, mode='hybrid')

    print(f"\n\n═══ SCÉNARIO: -3% crash day puis rebond +2% ═══")
    seq3 = [-0.03, +0.02, -0.005, -0.01]
    print("\n▸ Règle ACTUELLE:")
    simulate_sequence(seq3, start_level=2, entry_price=667.39, mode='current')
    print("\n▸ Règle HYBRIDE (crash protect ≤-2%):")
    simulate_sequence(seq3, start_level=2, entry_price=667.39, mode='hybrid')
