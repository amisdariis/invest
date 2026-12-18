#!/usr/bin/env python3
"""
Deep analysis of ladder levels:
1. Days spent at each level
2. Cumulative gain at each level
3. Descent→re-ascent cycles: gain vs B&H during the cycle
"""
import csv, math, os, json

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

def analyze(returns):
    level = 0
    pv = CAPITAL
    entry_price = returns[0][2]
    bh2 = CAPITAL

    # Per-level tracking
    days_at = {0: 0, 1: 0, 2: 0}
    gain_at = {0: 0.0, 1: 0.0, 2: 0.0}  # cumulative portfolio return earned at each level
    daily_gains_at = {0: [], 1: [], 2: []}  # daily returns while at each level

    # Descent cycle tracking
    # A cycle starts when we descend from level 2, ends when we return to level 2
    cycles = []
    in_cycle = False
    cycle_start_pv = 0
    cycle_start_bh2 = 0
    cycle_start_date = ''
    cycle_days = 0
    cycle_min_level = 2

    transitions = []

    for date, nasdaq_ret, price in returns:
        x1_pct, x2_pct = LEVELS[level]
        ret_x1 = nasdaq_ret - TER_X1
        ret_x2 = 2.0 * nasdaq_ret - TER_X2
        port_ret = x1_pct * ret_x1 + x2_pct * ret_x2
        bh2_ret = 2.0 * nasdaq_ret - TER_X2

        old_pv = pv
        pv *= (1 + port_ret)
        bh2 *= (1 + bh2_ret)

        days_at[level] += 1
        gain_at[level] += (pv - old_pv)
        daily_gains_at[level].append(port_ret * 100)

        # Cycle tracking
        if in_cycle:
            cycle_days += 1

        old = level
        cost = (price - entry_price) / entry_price if entry_price > 0 else 0

        if nasdaq_ret < 0:
            level = min(level + 1, 2)
        elif nasdaq_ret > 0 and abs(cost) >= DESCENT_THRESHOLD:
            level = max(level - 1, 0)

        if level != old:
            entry_price = price
            transitions.append({
                'date': date,
                'from': old,
                'to': level,
                'direction': 'down' if level < old else 'up',
            })

            # Cycle detection: descent from Lv2
            if old == 2 and level < 2 and not in_cycle:
                in_cycle = True
                cycle_start_pv = pv
                cycle_start_bh2 = bh2
                cycle_start_date = date
                cycle_days = 0
                cycle_min_level = level

            # Track min level during cycle
            if in_cycle and level < cycle_min_level:
                cycle_min_level = level

            # Cycle ends: return to Lv2
            if level == 2 and in_cycle:
                cycle_ret = (pv - cycle_start_pv) / cycle_start_pv * 100
                bh2_cycle_ret = (bh2 - cycle_start_bh2) / cycle_start_bh2 * 100
                alpha = cycle_ret - bh2_cycle_ret
                cycles.append({
                    'start': cycle_start_date,
                    'end': date,
                    'days': cycle_days,
                    'min_level': cycle_min_level,
                    'ladder_ret': round(cycle_ret, 2),
                    'bh2_ret': round(bh2_cycle_ret, 2),
                    'alpha': round(alpha, 2),
                })
                in_cycle = False

    return days_at, gain_at, daily_gains_at, cycles, transitions

if __name__ == '__main__':
    csv_path = os.path.join(os.path.dirname(__file__), '..', 'data', 'daily', 'qqq_daily.csv')
    prices = load_prices(csv_path)
    returns = compute_returns(prices)
    print(f"Données: {returns[0][0]} → {returns[-1][0]} ({len(returns)} jours)\n")

    days_at, gain_at, daily_gains_at, cycles, transitions = analyze(returns)

    total_days = sum(days_at.values())
    total_gain = sum(gain_at.values())

    # ═══ 1. DAYS PER LEVEL ═══
    print("═══ JOURS PAR PALIER ═══")
    print(f"{'Niveau':<25} {'Jours':>6} {'%':>7} {'Gain cumulé':>14} {'% du gain':>10} {'Gain/jour':>10}")
    print('─' * 80)
    for lv in [0, 1, 2]:
        name = ['Niv 0 (100% L8IN ×1)', 'Niv 1 (50/50 ~×1.5)', 'Niv 2 (100% LQQ ×2)'][lv]
        d = days_at[lv]
        g = gain_at[lv]
        gpd = g / d if d > 0 else 0
        pct_days = d / total_days * 100
        pct_gain = g / total_gain * 100 if total_gain != 0 else 0
        print(f"{name:<25} {d:>6} {pct_days:>6.1f}% {g:>12,.0f} € {pct_gain:>8.1f}% {gpd:>9.1f} €")
    print(f"{'TOTAL':<25} {total_days:>6} {'100%':>7} {total_gain:>12,.0f} €")

    # ═══ 2. DAILY RETURN STATS PER LEVEL ═══
    print("\n═══ RENDEMENTS QUOTIDIENS PAR PALIER ═══")
    print(f"{'Niveau':<25} {'Moyenne':>8} {'Médiane':>8} {'Min':>8} {'Max':>8} {'Jours+':>7} {'Jours-':>7} {'Win%':>6}")
    print('─' * 85)
    for lv in [0, 1, 2]:
        name = ['Niv 0 (×1)', 'Niv 1 (~×1.5)', 'Niv 2 (×2)'][lv]
        rets = daily_gains_at[lv]
        if not rets:
            continue
        rets_sorted = sorted(rets)
        mean_r = sum(rets) / len(rets)
        median_r = rets_sorted[len(rets)//2]
        pos = sum(1 for r in rets if r > 0)
        neg = sum(1 for r in rets if r < 0)
        win_pct = pos / len(rets) * 100
        print(f"{name:<25} {mean_r:>+7.3f}% {median_r:>+7.3f}% {min(rets):>+7.2f}% {max(rets):>+7.2f}% {pos:>6} {neg:>6} {win_pct:>5.1f}%")

    # ═══ 3. DESCENT CYCLES ═══
    print(f"\n═══ CYCLES DESCENTE → RE-ASCENSION ({len(cycles)} cycles) ═══")
    print(f"{'Début':<12} {'Fin':<12} {'Jours':>6} {'Min Niv':>8} {'Ladder':>8} {'B&H LQQ':>8} {'Alpha':>8}")
    print('─' * 75)

    positive_alpha = 0
    negative_alpha = 0
    total_alpha = 0

    for c in cycles:
        flag = '✅' if c['alpha'] > 0 else '❌'
        print(f"{c['start']:<12} {c['end']:<12} {c['days']:>6} {c['min_level']:>8} {c['ladder_ret']:>+7.2f}% {c['bh2_ret']:>+7.2f}% {c['alpha']:>+7.2f}% {flag}")
        total_alpha += c['alpha']
        if c['alpha'] > 0:
            positive_alpha += 1
        else:
            negative_alpha += 1

    print('─' * 75)
    print(f"{'TOTAL':<12} {'':<12} {'':>6} {'':>8} {'':>8} {'':>8} {total_alpha:>+7.2f}%")
    print(f"\nCycles avec alpha positif: {positive_alpha}/{len(cycles)} ({positive_alpha/len(cycles)*100:.0f}%)")
    print(f"Cycles avec alpha négatif: {negative_alpha}/{len(cycles)} ({negative_alpha/len(cycles)*100:.0f}%)")

    # Binned alpha distribution
    print(f"\n═══ DISTRIBUTION DE L'ALPHA PAR CYCLE ═══")
    bins = [(-999, -2), (-2, -1), (-1, -0.5), (-0.5, 0), (0, 0.5), (0.5, 1), (1, 2), (2, 999)]
    bin_labels = ['< -2%', '-2% à -1%', '-1% à -0.5%', '-0.5% à 0%', '0% à +0.5%', '+0.5% à +1%', '+1% à +2%', '> +2%']
    for (lo, hi), label in zip(bins, bin_labels):
        count = sum(1 for c in cycles if lo <= c['alpha'] < hi)
        bar = '█' * count
        print(f"  {label:>14}: {count:>4} {bar}")

    # Summary by cycle duration
    print(f"\n═══ ALPHA MOYEN PAR DURÉE DE CYCLE ═══")
    dur_bins = [(1, 2, '1-2j'), (3, 5, '3-5j'), (6, 10, '6-10j'), (11, 20, '11-20j'), (21, 50, '21-50j'), (51, 999, '>50j')]
    print(f"{'Durée':<10} {'N cycles':>9} {'Alpha moy':>10} {'Alpha méd':>10} {'Alpha tot':>10}")
    print('─' * 55)
    for lo, hi, label in dur_bins:
        subset = [c for c in cycles if lo <= c['days'] <= hi]
        if not subset:
            continue
        alphas = [c['alpha'] for c in subset]
        alphas_sorted = sorted(alphas)
        mean_a = sum(alphas) / len(alphas)
        med_a = alphas_sorted[len(alphas)//2]
        tot_a = sum(alphas)
        print(f"{label:<10} {len(subset):>9} {mean_a:>+9.2f}% {med_a:>+9.2f}% {tot_a:>+9.2f}%")

    # Output JSON for dashboard charts
    chart_data = {
        'days_per_level': {str(k): v for k, v in days_at.items()},
        'gain_per_level': {str(k): round(v, 0) for k, v in gain_at.items()},
        'cycles_summary': {
            'total': len(cycles),
            'positive_alpha': positive_alpha,
            'negative_alpha': negative_alpha,
            'total_alpha': round(total_alpha, 2),
        }
    }
    out_path = os.path.join(os.path.dirname(__file__), '..', 'docs', 'data', 'level_analysis.json')
    with open(out_path, 'w') as f:
        json.dump(chart_data, f, indent=2)
    print(f"\n→ Données exportées dans {out_path}")
