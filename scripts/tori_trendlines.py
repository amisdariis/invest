#!/usr/bin/env python3
"""
Tori Trendline Detection — Méthode rigoureuse
==============================================
Règles de qualification d'une trendline (Tori Trades) :
1. ≥2 touches (points de contact avec la ligne)
2. ≥6 bougies entre chaque paire de touches
3. ≥3 semaines de durée totale (≥15 trading days)
4. Pente < 45° (pas trop raide)
5. Pas de cut-through significatif (mèche OK, clôture NON)

Algorithme :
- Zigzag pour trouver les swing highs/lows
- Pour chaque paire de pivots de même type, tracer une droite candidate
- Vérifier les 5 règles
- Chercher des touches supplémentaires (3+ = A+ setup)
- Classer par nombre de touches et durée
"""

import csv
import json
import sys
import math
from datetime import datetime

def load_ohlcv(path):
    rows = []
    with open(path) as f:
        reader = csv.DictReader(f)
        for r in reader:
            rows.append({
                'date': r['Date'],
                'open': float(r['Open']),
                'high': float(r['High']),
                'low': float(r['Low']),
                'close': float(r['Close']),
                'volume': int(r['Volume'])
            })
    return rows

def zigzag(data, threshold_pct=8.0):
    """
    Zigzag avec seuil en % — identifie les swing highs et lows significatifs.
    threshold_pct: mouvement minimum en % pour confirmer un pivot.
    """
    if len(data) < 3:
        return [], []

    highs = []
    lows = []

    # Phase 1: find local extremes with lookback/lookforward
    lookback = 5
    for i in range(lookback, len(data) - lookback):
        # Check if local high
        is_high = True
        for j in range(i - lookback, i + lookback + 1):
            if j != i and data[j]['high'] > data[i]['high']:
                is_high = False
                break
        if is_high:
            highs.append({'idx': i, 'price': data[i]['high'], 'date': data[i]['date']})

        # Check if local low
        is_low = True
        for j in range(i - lookback, i + lookback + 1):
            if j != i and data[j]['low'] < data[i]['low']:
                is_low = False
                break
        if is_low:
            lows.append({'idx': i, 'price': data[i]['low'], 'date': data[i]['date']})

    # Phase 2: filter by significance (threshold)
    def filter_significant(pivots, all_data, is_high):
        if len(pivots) < 2:
            return pivots
        filtered = [pivots[0]]
        for i in range(1, len(pivots)):
            prev = filtered[-1]
            curr = pivots[i]
            # Check if the move between pivots is significant
            if is_high:
                # Between two highs, there should be a significant drop
                min_between = min(d['low'] for d in all_data[prev['idx']:curr['idx']+1])
                drop_pct = (prev['price'] - min_between) / prev['price'] * 100
                if drop_pct >= threshold_pct / 2:
                    filtered.append(curr)
                elif curr['price'] > prev['price']:
                    filtered[-1] = curr  # Replace with higher high
            else:
                # Between two lows, there should be a significant rise
                max_between = max(d['high'] for d in all_data[prev['idx']:curr['idx']+1])
                rise_pct = (max_between - prev['price']) / prev['price'] * 100
                if rise_pct >= threshold_pct / 2:
                    filtered.append(curr)
                elif curr['price'] < prev['price']:
                    filtered[-1] = curr  # Replace with lower low
        return filtered

    highs = filter_significant(highs, data, True)
    lows = filter_significant(lows, data, False)

    return highs, lows

def line_price_at(p1_idx, p1_price, p2_idx, p2_price, target_idx):
    """Interpolate/extrapolate the trendline price at a given index."""
    if p2_idx == p1_idx:
        return p1_price
    slope = (p2_price - p1_price) / (p2_idx - p1_idx)
    return p1_price + slope * (target_idx - p1_idx)

def check_trendline_validity(data, p1_idx, p1_price, p2_idx, p2_price, is_resistance, tolerance_pct=1.5):
    """
    Check if a trendline is valid (no significant cut-through between pivots).
    tolerance_pct: how close a price must be to count as a "touch" (% of price).
    Returns: (valid, touches, violations)
    """
    touches = []
    violations = 0

    for i in range(p1_idx + 1, min(p2_idx, len(data))):
        line_val = line_price_at(p1_idx, p1_price, p2_idx, p2_price, i)

        if is_resistance:
            # For resistance: close above line = violation, high near line = touch
            if data[i]['close'] > line_val * 1.005:  # 0.5% above = cut-through
                violations += 1
            elif abs(data[i]['high'] - line_val) / line_val * 100 < tolerance_pct:
                touches.append({'idx': i, 'price': data[i]['high'], 'date': data[i]['date']})
        else:
            # For support: close below line = violation, low near line = touch
            if data[i]['close'] < line_val * 0.995:  # 0.5% below = cut-through
                violations += 1
            elif abs(data[i]['low'] - line_val) / line_val * 100 < tolerance_pct:
                touches.append({'idx': i, 'price': data[i]['low'], 'date': data[i]['date']})

    return violations <= 2, touches, violations  # Allow up to 2 minor violations

def find_additional_touches(data, p1_idx, p1_price, p2_idx, p2_price, is_resistance, tolerance_pct=2.0):
    """
    Find additional touches AFTER p2 (extension of the line).
    """
    touches = []
    for i in range(p2_idx + 1, len(data)):
        line_val = line_price_at(p1_idx, p1_price, p2_idx, p2_price, i)

        if is_resistance:
            if abs(data[i]['high'] - line_val) / line_val * 100 < tolerance_pct:
                touches.append({'idx': i, 'price': data[i]['high'], 'date': data[i]['date']})
        else:
            if abs(data[i]['low'] - line_val) / line_val * 100 < tolerance_pct:
                touches.append({'idx': i, 'price': data[i]['low'], 'date': data[i]['date']})

    return touches

def check_broken(data, p1_idx, p1_price, p2_idx, p2_price, is_resistance):
    """Check if the trendline has been broken (close through it)."""
    for i in range(p2_idx + 1, len(data)):
        line_val = line_price_at(p1_idx, p1_price, p2_idx, p2_price, i)
        if is_resistance and data[i]['close'] > line_val * 1.01:
            return True, i, data[i]['close']
        if not is_resistance and data[i]['close'] < line_val * 0.99:
            return True, i, data[i]['close']
    return False, -1, 0

def slope_angle_degrees(p1_idx, p1_price, p2_idx, p2_price, avg_price, n_bars):
    """
    Calculate approximate visual slope angle.
    Normalize: X axis = bar index / total bars, Y axis = price / avg_price.
    """
    if p2_idx == p1_idx:
        return 90
    dx = (p2_idx - p1_idx) / n_bars
    dy = (p2_price - p1_price) / avg_price
    angle = abs(math.degrees(math.atan2(dy, dx)))
    return angle

def find_trendlines(data, swing_highs, swing_lows):
    """
    Find all valid trendlines from swing pivots.
    """
    n = len(data)
    avg_price = sum(d['close'] for d in data) / n
    trendlines = []

    # === RESISTANCE TRENDLINES (connecting swing highs) ===
    for i in range(len(swing_highs)):
        for j in range(i + 1, len(swing_highs)):
            p1 = swing_highs[i]
            p2 = swing_highs[j]

            # Rule 2: ≥6 candles between touches
            if p2['idx'] - p1['idx'] < 6:
                continue

            # Rule 3: ≥15 trading days (≈3 weeks)
            if p2['idx'] - p1['idx'] < 15:
                continue

            # Rule 4: Slope < 45°
            angle = slope_angle_degrees(p1['idx'], p1['price'], p2['idx'], p2['price'], avg_price, n)
            if angle > 45:
                continue

            # Rule 5: No cut-through
            valid, mid_touches, violations = check_trendline_validity(
                data, p1['idx'], p1['price'], p2['idx'], p2['price'], True
            )
            if not valid:
                continue

            # Find additional touches after p2
            ext_touches = find_additional_touches(
                data, p1['idx'], p1['price'], p2['idx'], p2['price'], True
            )

            # Check if broken
            broken, break_idx, break_price = check_broken(
                data, p1['idx'], p1['price'], p2['idx'], p2['price'], True
            )

            total_touches = 2 + len(mid_touches) + len(ext_touches)
            all_touch_indices = [p1['idx'], p2['idx']] + [t['idx'] for t in mid_touches + ext_touches]

            # Current price relative to line
            current_line_val = line_price_at(p1['idx'], p1['price'], p2['idx'], p2['price'], n - 1)
            distance_pct = (data[n-1]['close'] - current_line_val) / current_line_val * 100

            trendlines.append({
                'type': 'resistance',
                'p1': p1,
                'p2': p2,
                'touches': total_touches,
                'touch_indices': sorted(all_touch_indices),
                'mid_touches': mid_touches,
                'ext_touches': ext_touches,
                'angle': round(angle, 1),
                'violations': violations,
                'broken': broken,
                'break_idx': break_idx,
                'slope_per_day': (p2['price'] - p1['price']) / (p2['idx'] - p1['idx']),
                'current_line_price': round(current_line_val, 2),
                'distance_pct': round(distance_pct, 2),
                'duration_bars': p2['idx'] - p1['idx'],
                'grade': 'A+' if total_touches >= 3 else 'A'
            })

    # === SUPPORT TRENDLINES (connecting swing lows) ===
    for i in range(len(swing_lows)):
        for j in range(i + 1, len(swing_lows)):
            p1 = swing_lows[i]
            p2 = swing_lows[j]

            # Rule 2: ≥6 candles between touches
            if p2['idx'] - p1['idx'] < 6:
                continue

            # Rule 3: ≥15 trading days (≈3 weeks)
            if p2['idx'] - p1['idx'] < 15:
                continue

            # Rule 4: Slope < 45°
            angle = slope_angle_degrees(p1['idx'], p1['price'], p2['idx'], p2['price'], avg_price, n)
            if angle > 45:
                continue

            # Rule 5: No cut-through
            valid, mid_touches, violations = check_trendline_validity(
                data, p1['idx'], p1['price'], p2['idx'], p2['price'], False
            )
            if not valid:
                continue

            # Find additional touches after p2
            ext_touches = find_additional_touches(
                data, p1['idx'], p1['price'], p2['idx'], p2['price'], False
            )

            # Check if broken
            broken, break_idx, break_price = check_broken(
                data, p1['idx'], p1['price'], p2['idx'], p2['price'], False
            )

            total_touches = 2 + len(mid_touches) + len(ext_touches)
            all_touch_indices = [p1['idx'], p2['idx']] + [t['idx'] for t in mid_touches + ext_touches]

            # Current price relative to line
            current_line_val = line_price_at(p1['idx'], p1['price'], p2['idx'], p2['price'], n - 1)
            distance_pct = (data[n-1]['close'] - current_line_val) / current_line_val * 100

            trendlines.append({
                'type': 'support',
                'p1': p1,
                'p2': p2,
                'touches': total_touches,
                'touch_indices': sorted(all_touch_indices),
                'mid_touches': mid_touches,
                'ext_touches': ext_touches,
                'angle': round(angle, 1),
                'violations': violations,
                'broken': broken,
                'break_idx': break_idx,
                'slope_per_day': (p2['price'] - p1['price']) / (p2['idx'] - p1['idx']),
                'current_line_price': round(current_line_val, 2),
                'distance_pct': round(distance_pct, 2),
                'duration_bars': p2['idx'] - p1['idx'],
                'grade': 'A+' if total_touches >= 3 else 'A'
            })

    # Sort by relevance: more touches first, then by most recent
    trendlines.sort(key=lambda t: (-t['touches'], -t['p2']['idx']))

    return trendlines

def main():
    data = load_ohlcv('/home/claude/invest/data/daily/rklb_daily.csv')
    n = len(data)
    print(f"Loaded {n} bars: {data[0]['date']} → {data[-1]['date']}")
    print(f"Price range: ${min(d['low'] for d in data):.2f} → ${max(d['high'] for d in data):.2f}")
    print(f"Last close: ${data[-1]['close']:.2f}")
    print()

    # Zigzag detection
    highs, lows = zigzag(data, threshold_pct=8.0)
    print(f"Zigzag pivots: {len(highs)} highs, {len(lows)} lows")
    print("\nSwing Highs:")
    for h in highs:
        print(f"  idx={h['idx']:3d}  ${h['price']:7.2f}  {h['date']}")
    print("\nSwing Lows:")
    for l in lows:
        print(f"  idx={l['idx']:3d}  ${l['price']:7.2f}  {l['date']}")
    print()

    # Find trendlines
    trendlines = find_trendlines(data, highs, lows)

    print(f"Found {len(trendlines)} valid trendlines:")
    print("=" * 90)

    active_lines = []
    for tl in trendlines:
        status = "BROKEN" if tl['broken'] else "ACTIVE"
        grade = tl['grade']
        touches = tl['touches']

        print(f"\n[{status}] {tl['type'].upper()} — {grade} ({touches} touches)")
        print(f"  From: idx={tl['p1']['idx']} ${tl['p1']['price']:.2f} ({tl['p1']['date']})")
        print(f"  To:   idx={tl['p2']['idx']} ${tl['p2']['price']:.2f} ({tl['p2']['date']})")
        print(f"  Slope: {tl['slope_per_day']:+.3f} $/bar, Angle: {tl['angle']}°")
        print(f"  Duration: {tl['duration_bars']} bars")
        print(f"  Current line price: ${tl['current_line_price']:.2f} (distance: {tl['distance_pct']:+.1f}%)")
        if tl['broken']:
            print(f"  Broken at idx={tl['break_idx']} ({data[tl['break_idx']]['date']})")
        if tl['mid_touches']:
            mid_str = ', '.join('idx=%d $%.2f' % (t['idx'], t['price']) for t in tl['mid_touches'])
            print(f"  Mid-touches: [{mid_str}]")
        if tl['ext_touches']:
            ext_str = ', '.join('idx=%d $%.2f' % (t['idx'], t['price']) for t in tl['ext_touches'])
            print(f"  Ext-touches: [{ext_str}]")

        if not tl['broken']:
            active_lines.append(tl)

    print(f"\n\n{'='*90}")
    print(f"ACTIVE TRENDLINES: {len(active_lines)}")
    for tl in active_lines:
        proximity = "NEAR" if abs(tl['distance_pct']) < 5 else "FAR"
        print(f"  {tl['type'].upper()} {tl['grade']} — {tl['touches']} touches — line@${tl['current_line_price']:.2f} ({tl['distance_pct']:+.1f}%) [{proximity}]")

    # Output JSON for dashboard
    dashboard_data = {
        'swing_highs': highs,
        'swing_lows': lows,
        'trendlines': []
    }

    for tl in trendlines:
        label_parts = []
        label_parts.append(tl['type'][0].upper())  # R or S
        label_parts.append(tl['grade'])
        label_parts.append(f"{tl['touches']}t")
        label = ' '.join(label_parts)

        dashboard_data['trendlines'].append({
            'type': tl['type'],
            'label': label,
            'from_idx': tl['p1']['idx'],
            'from_price': tl['p1']['price'],
            'from_date': tl['p1']['date'],
            'to_idx': tl['p2']['idx'],
            'to_price': tl['p2']['price'],
            'to_date': tl['p2']['date'],
            'touches': tl['touches'],
            'touch_indices': tl['touch_indices'],
            'grade': tl['grade'],
            'broken': tl['broken'],
            'break_idx': tl['break_idx'] if tl['broken'] else None,
            'current_line_price': tl['current_line_price'],
            'distance_pct': tl['distance_pct'],
            'slope_per_day': round(tl['slope_per_day'], 4),
            'angle': tl['angle'],
            'extend': not tl['broken']
        })

    with open('/home/claude/invest/data/analyses/tori_trendlines.json', 'w') as f:
        json.dump(dashboard_data, f, indent=2)
    print(f"\nSaved to data/analyses/tori_trendlines.json")

if __name__ == '__main__':
    main()
