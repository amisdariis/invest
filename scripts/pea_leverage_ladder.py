#!/usr/bin/env python3
"""
PEA Nasdaq Leverage Ladder Strategy — Backtest
===============================================
Stratégie d'escalade progressive du levier sur ETF Nasdaq éligible PEA.

Règles:
  - Niveau 0 (base):   100% PUST (Nasdaq ×1)
  - Niveau 1:          50% PUST + 50% LQQ (Nasdaq ×2) → levier effectif ~1.5×
  - Niveau 2:          100% LQQ (Nasdaq ×2) → levier effectif 2×

Transitions (variante Base — asymétrique):
  - Journée négative → monte d'un échelon (max niveau 2) — LIBRE
  - Journée positive → descend d'un échelon SEULEMENT si |cost| ≥ 2%
    (cost = variation cumulée du Nasdaq depuis l'entrée au niveau actuel)
  - Journée flat (0%) → reste au même niveau

Hypothèses:
  - LQQ = 2× le rendement quotidien du Nasdaq (moins TER journalier)
  - TER PUST: 0.30% annuel → ~0.0012% / jour
  - TER LQQ:  0.60% annuel → ~0.0024% / jour
  - Pas de frais de transaction (courtier type Trade Republic / Boursorama)
  - Capital initial: 10 000 €
"""

import csv
import sys
import os
from datetime import datetime

# ─── Configuration ──────────────────────────────────────────────
CAPITAL_INITIAL = 10_000.0
TER_X1_ANNUAL = 0.0030   # PUST: 0.30%
TER_X2_ANNUAL = 0.0060   # LQQ:  0.60%
TRADING_DAYS_YEAR = 252
DESCENT_THRESHOLD = 0.02  # |cost| ≥ 2% pour descendre d'un cran

TER_X1_DAILY = TER_X1_ANNUAL / TRADING_DAYS_YEAR
TER_X2_DAILY = TER_X2_ANNUAL / TRADING_DAYS_YEAR

# Niveaux de levier
LEVELS = {
    0: {"name": "100% ×1 (PUST)",        "x1_pct": 1.00, "x2_pct": 0.00},
    1: {"name": "50% ×1 + 50% ×2 (LQQ)", "x1_pct": 0.50, "x2_pct": 0.50},
    2: {"name": "100% ×2 (LQQ)",          "x1_pct": 0.00, "x2_pct": 1.00},
}


def load_prices(csv_path):
    """Charge les prix de clôture QQQ depuis un CSV."""
    prices = []
    with open(csv_path, 'r') as f:
        reader = csv.DictReader(f)
        for row in reader:
            date = row['Date']
            close = float(row['Close'])
            prices.append((date, close))
    # Tri par date
    prices.sort(key=lambda x: x[0])
    return prices


def compute_daily_returns(prices):
    """Calcule les rendements quotidiens du Nasdaq (via QQQ)."""
    returns = []
    for i in range(1, len(prices)):
        date = prices[i][0]
        ret = (prices[i][1] - prices[i-1][1]) / prices[i-1][1]
        returns.append((date, ret, prices[i][1]))
    return returns


def simulate_leverage_ladder(returns, capital=CAPITAL_INITIAL):
    """
    Simule la stratégie Leverage Ladder.

    Returns:
        dict avec résultats détaillés
    """
    level = 0  # Commence au niveau 0
    portfolio_value = capital
    level_entry_price = returns[0][2] if returns else 1.0  # Prix d'entrée au niveau actuel

    # Tracking
    history = []
    level_changes = []
    max_value = capital
    max_drawdown = 0.0
    days_at_level = {0: 0, 1: 0, 2: 0}

    # Benchmark: buy & hold ×1
    bh_x1 = capital
    # Benchmark: buy & hold ×2 (LQQ)
    bh_x2 = capital

    for i, (date, nasdaq_ret, price) in enumerate(returns):
        # Rendements des ETFs (après TER journalier)
        ret_x1 = nasdaq_ret - TER_X1_DAILY        # PUST: ×1
        ret_x2 = 2.0 * nasdaq_ret - TER_X2_DAILY  # LQQ: ×2 daily

        # Allocation selon le niveau actuel
        cfg = LEVELS[level]
        portfolio_ret = cfg["x1_pct"] * ret_x1 + cfg["x2_pct"] * ret_x2

        # Mise à jour du portefeuille
        old_value = portfolio_value
        portfolio_value *= (1 + portfolio_ret)

        # Benchmarks
        bh_x1 *= (1 + ret_x1)
        bh_x2 *= (1 + ret_x2)

        # Drawdown
        if portfolio_value > max_value:
            max_value = portfolio_value
        dd = (max_value - portfolio_value) / max_value
        if dd > max_drawdown:
            max_drawdown = dd

        days_at_level[level] += 1

        # Enregistrer l'état AVANT le changement de niveau
        history.append({
            'date': date,
            'nasdaq_ret': nasdaq_ret,
            'level': level,
            'level_name': cfg["name"],
            'portfolio_ret': portfolio_ret,
            'portfolio_value': portfolio_value,
            'bh_x1': bh_x1,
            'bh_x2': bh_x2,
            'drawdown': dd,
        })

        # Transition de niveau — variante Base (asymétrique)
        # UP: libre (toute journée négative)
        # DOWN: seulement si |cost| ≥ seuil (cost = variation depuis entrée au niveau)
        old_level = level
        cost = (price - level_entry_price) / level_entry_price if level_entry_price > 0 else 0

        if nasdaq_ret < 0:
            level = min(level + 1, 2)  # Monte d'un échelon — LIBRE
        elif nasdaq_ret > 0 and abs(cost) >= DESCENT_THRESHOLD:
            level = max(level - 1, 0)  # Descend si |cost| ≥ 2%
        # Sinon → reste au même niveau

        if level != old_level:
            level_entry_price = price  # Reset du prix d'entrée au nouveau niveau
            level_changes.append({
                'date': date,
                'from': old_level,
                'to': level,
                'reason': 'NEG' if nasdaq_ret < 0 else f'POS (cost={cost:+.2%})',
                'nasdaq_ret': nasdaq_ret,
                'cost': cost,
            })

    # Calcul des métriques
    total_days = len(returns)
    total_ret = (portfolio_value - capital) / capital
    bh_x1_ret = (bh_x1 - capital) / capital
    bh_x2_ret = (bh_x2 - capital) / capital

    # Volatilité annualisée
    daily_rets = [h['portfolio_ret'] for h in history]
    if daily_rets:
        import math
        mean_ret = sum(daily_rets) / len(daily_rets)
        variance = sum((r - mean_ret)**2 for r in daily_rets) / len(daily_rets)
        daily_vol = math.sqrt(variance)
        annual_vol = daily_vol * math.sqrt(252)

        # Sharpe ratio (risk-free ~3% / 252)
        rf_daily = 0.03 / 252
        sharpe = (mean_ret - rf_daily) / daily_vol if daily_vol > 0 else 0
        sharpe_annual = sharpe * math.sqrt(252)
    else:
        annual_vol = 0
        sharpe_annual = 0

    # Jours positifs / négatifs
    pos_days = sum(1 for r in daily_rets if r > 0)
    neg_days = sum(1 for r in daily_rets if r < 0)

    return {
        'total_days': total_days,
        'total_ret': total_ret,
        'bh_x1_ret': bh_x1_ret,
        'bh_x2_ret': bh_x2_ret,
        'final_value': portfolio_value,
        'final_bh_x1': bh_x1,
        'final_bh_x2': bh_x2,
        'max_drawdown': max_drawdown,
        'annual_vol': annual_vol,
        'sharpe_annual': sharpe_annual,
        'days_at_level': days_at_level,
        'level_changes': len(level_changes),
        'pos_days': pos_days,
        'neg_days': neg_days,
        'history': history,
        'transitions': level_changes,
    }


def print_report(results, period_label=""):
    """Affiche le rapport de backtest."""
    r = results
    print(f"\n{'='*70}")
    print(f"  PEA NASDAQ LEVERAGE LADDER — BACKTEST {period_label}")
    print(f"{'='*70}")
    print(f"  Capital initial:  {CAPITAL_INITIAL:>12,.2f} €")
    print(f"  Jours de trading: {r['total_days']:>12d}")
    print(f"  Jours positifs:   {r['pos_days']:>12d}  ({r['pos_days']/r['total_days']*100:.1f}%)")
    print(f"  Jours négatifs:   {r['neg_days']:>12d}  ({r['neg_days']/r['total_days']*100:.1f}%)")
    print(f"  Changements lvl:  {r['level_changes']:>12d}")
    print()

    print(f"  {'':30s} {'Ladder':>12s} {'B&H ×1':>12s} {'B&H ×2':>12s}")
    print(f"  {'-'*30} {'-'*12} {'-'*12} {'-'*12}")
    print(f"  {'Valeur finale':30s} {r['final_value']:>12,.2f} {r['final_bh_x1']:>12,.2f} {r['final_bh_x2']:>12,.2f}")
    print(f"  {'Rendement total':30s} {r['total_ret']:>+11.2%}  {r['bh_x1_ret']:>+11.2%}  {r['bh_x2_ret']:>+11.2%} ")
    print()

    print(f"  Max Drawdown:     {r['max_drawdown']:>+11.2%}")
    print(f"  Volatilité ann.:  {r['annual_vol']:>11.2%}")
    print(f"  Sharpe (ann.):    {r['sharpe_annual']:>11.2f}")
    print()

    print(f"  Répartition du temps par niveau:")
    total = r['total_days']
    for lvl in sorted(r['days_at_level'].keys()):
        d = r['days_at_level'][lvl]
        pct = d / total * 100 if total > 0 else 0
        name = LEVELS[lvl]['name']
        bar = '█' * int(pct / 2)
        print(f"    Niveau {lvl} ({name:28s}): {d:4d}j ({pct:5.1f}%) {bar}")
    print()

    # Derniers 10 changements de niveau
    if r['transitions']:
        print(f"  Dernières transitions de niveau:")
        for t in r['transitions'][-15:]:
            arrow = '↑' if t['to'] > t['from'] else '↓'
            print(f"    {t['date']}  Lv{t['from']}→Lv{t['to']} {arrow}  Nasdaq {t['nasdaq_ret']:+.2%}  ({t['reason']})")

    print(f"\n{'='*70}")


def run_segmented(prices):
    """
    Détecte les segments continus dans les données et backteste chacun.
    (Les données ont un gap entre Dec 2025 et Sep 2026.)
    """
    returns = compute_daily_returns(prices)
    if not returns:
        print("Pas assez de données pour le backtest.")
        return

    # Détecter les segments continus (gap > 10 jours ouvrés → nouveau segment)
    segments = []
    current_segment = [returns[0]]

    for i in range(1, len(returns)):
        d1 = datetime.strptime(returns[i-1][0], '%Y-%m-%d')
        d2 = datetime.strptime(returns[i][0], '%Y-%m-%d')
        gap = (d2 - d1).days
        if gap > 15:  # Plus de 2 semaines → nouveau segment
            segments.append(current_segment)
            current_segment = [returns[i]]
        else:
            current_segment.append(returns[i])
    segments.append(current_segment)

    print(f"\n{'#'*70}")
    print(f"#  PEA NASDAQ LEVERAGE LADDER STRATEGY")
    print(f"#  Données: {prices[0][0]} → {prices[-1][0]} ({len(prices)} bars)")
    print(f"#  Segments détectés: {len(segments)}")
    print(f"{'#'*70}")

    all_results = []

    for idx, seg in enumerate(segments):
        d_start = seg[0][0]
        d_end = seg[-1][0]
        label = f"Segment {idx+1}: {d_start} → {d_end}"
        result = simulate_leverage_ladder(seg)
        print_report(result, label)
        all_results.append(result)

    # Si plusieurs segments, run combiné (reset level entre segments)
    if len(segments) > 1:
        all_returns = []
        for seg in segments:
            all_returns.extend(seg)
        combined = simulate_leverage_ladder(all_returns)
        print_report(combined, "COMBINÉ (tous segments)")
    elif len(segments) == 1:
        combined = all_results[0]

    return combined


def main():
    csv_path = os.path.join(os.path.dirname(__file__), '..', 'data', 'daily', 'qqq_daily.csv')
    if len(sys.argv) > 1:
        csv_path = sys.argv[1]

    if not os.path.exists(csv_path):
        print(f"Fichier introuvable: {csv_path}")
        sys.exit(1)

    prices = load_prices(csv_path)
    print(f"Chargé {len(prices)} barres depuis {csv_path}")

    result = run_segmented(prices)

    # Exporter l'historique en CSV
    out_path = os.path.join(os.path.dirname(csv_path), '..', 'analyses', 'leverage_ladder_backtest.csv')
    os.makedirs(os.path.dirname(out_path), exist_ok=True)

    if result and result['history']:
        with open(out_path, 'w', newline='') as f:
            writer = csv.writer(f)
            writer.writerow(['Date', 'Nasdaq_Ret', 'Level', 'Portfolio_Ret',
                           'Portfolio_Value', 'BH_x1', 'BH_x2', 'Drawdown'])
            for h in result['history']:
                writer.writerow([
                    h['date'],
                    f"{h['nasdaq_ret']:.6f}",
                    h['level'],
                    f"{h['portfolio_ret']:.6f}",
                    f"{h['portfolio_value']:.2f}",
                    f"{h['bh_x1']:.2f}",
                    f"{h['bh_x2']:.2f}",
                    f"{h['drawdown']:.6f}",
                ])
        print(f"\nHistorique exporté → {out_path}")


if __name__ == '__main__':
    main()
