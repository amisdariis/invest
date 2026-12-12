#!/usr/bin/env python3
"""
Sélection des trendlines les plus pertinentes pour le dashboard.
Filtre les redondantes et ne garde que les actionnables.
"""

import json
import csv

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
            })
    return rows

def line_price_at(from_idx, from_price, to_idx, to_price, target_idx):
    if to_idx == from_idx:
        return from_price
    slope = (to_price - from_price) / (to_idx - from_idx)
    return from_price + slope * (target_idx - from_idx)

data = load_ohlcv('/home/claude/invest/data/daily/rklb_daily.csv')
n = len(data)
last_close = data[-1]['close']
print(f"Last close: ${last_close:.2f} ({data[-1]['date']})")

with open('/home/claude/invest/data/analyses/tori_trendlines.json') as f:
    raw = json.load(f)

trendlines = raw['trendlines']

# === SELECTION CRITERIA ===
# For the dashboard, keep:
# 1. The closest active resistance above price (Action Line for potential break)
# 2. The 2nd closest resistance (confluence)
# 3. The closest support below (Safety Line)
# 4. Any broken line that just broke (trade opportunity)

print("\n=== ALL TRENDLINES BY PROXIMITY ===")
active_res = [t for t in trendlines if t['type'] == 'resistance' and not t['broken']]
active_sup = [t for t in trendlines if t['type'] == 'support' and not t['broken']]

# Sort resistances by distance to current price (closest first)
active_res.sort(key=lambda t: abs(t['distance_pct']))
active_sup.sort(key=lambda t: abs(t['distance_pct']))

print(f"\nActive resistances (sorted by proximity):")
for i, t in enumerate(active_res):
    print(f"  {i+1}. {t['label']} — line@${t['current_line_price']:.2f} ({t['distance_pct']:+.1f}%) "
          f"from {t['from_date']}→{t['to_date']}, slope={t['slope_per_day']:+.3f}")

print(f"\nActive supports:")
for i, t in enumerate(active_sup):
    print(f"  {i+1}. {t['label']} — line@${t['current_line_price']:.2f} ({t['distance_pct']:+.1f}%)")

# === DEDUP: Remove lines that are within 2% of each other at current date ===
def dedup_lines(lines, threshold_pct=3.0):
    kept = []
    for line in lines:
        is_dup = False
        for k in kept:
            price_diff = abs(line['current_line_price'] - k['current_line_price']) / k['current_line_price'] * 100
            if price_diff < threshold_pct:
                # Keep the one with more touches
                if line['touches'] > k['touches']:
                    kept.remove(k)
                    kept.append(line)
                is_dup = True
                break
        if not is_dup:
            kept.append(line)
    return kept

deduped_res = dedup_lines(active_res)
deduped_sup = dedup_lines(active_sup)

print(f"\nAfter dedup: {len(deduped_res)} resistances, {len(deduped_sup)} supports")

# === SELECT FOR DASHBOARD ===
selected = []

# Top 3 resistances (closest)
for i, t in enumerate(deduped_res[:3]):
    name = f"R{i+1}"
    if i == 0:
        name = "R1 Action"
    t['dashboard_label'] = name
    selected.append(t)
    print(f"\nSELECTED: {name} — {t['type']} {t['grade']} ({t['touches']}t)")
    print(f"  {t['from_date']} ${t['from_price']:.2f} → {t['to_date']} ${t['to_price']:.2f}")
    print(f"  Current: ${t['current_line_price']:.2f} ({t['distance_pct']:+.1f}% from close)")

# Top support (closest)
for i, t in enumerate(deduped_sup[:1]):
    name = "S1 Safety"
    t['dashboard_label'] = name
    selected.append(t)
    print(f"\nSELECTED: {name} — {t['type']} {t['grade']} ({t['touches']}t)")
    print(f"  {t['from_date']} ${t['from_price']:.2f} → {t['to_date']} ${t['to_price']:.2f}")
    print(f"  Current: ${t['current_line_price']:.2f} ({t['distance_pct']:+.1f}% from close)")

# === TORI SETUP ANALYSIS ===
print("\n\n=== TORI SETUP ANALYSIS ===")
if deduped_res:
    action_line = deduped_res[0]
    print(f"Action Line (R1): ${action_line['current_line_price']:.2f}")
    print(f"  Price is {action_line['distance_pct']:+.1f}% from line")

    if action_line['distance_pct'] > -3:
        # Price near or above resistance
        print(f"  → POTENTIAL BREAK setup (price testing resistance)")
        setup = "break_test"
    elif action_line['distance_pct'] > -10:
        # Price approaching resistance
        print(f"  → APPROACHING resistance — watch for bounce or break")
        setup = "approaching"
    else:
        print(f"  → Price far from Action Line — no immediate setup")
        setup = "none"

    # Safety line
    if deduped_sup:
        safety = deduped_sup[0]
        print(f"\nSafety Line (S1): ${safety['current_line_price']:.2f}")
        print(f"  Distance from close: {safety['distance_pct']:+.1f}%")

        # Risk/reward for a break trade
        entry = action_line['current_line_price']
        stop = safety['current_line_price']
        risk = entry - stop
        target = entry + 2 * risk  # 2R target
        print(f"\n  Break trade analysis:")
        print(f"    Entry (above R1): ~${entry:.2f}")
        print(f"    Stop (Safety): ~${stop:.2f}")
        print(f"    Risk: ${risk:.2f}")
        print(f"    Target 2R: ${target:.2f}")
        print(f"    R:R = 1:2")

# === OUTPUT FOR DASHBOARD ===
dashboard_output = {
    'swing_highs': raw['swing_highs'],
    'swing_lows': raw['swing_lows'],
    'trendlines': [],
    'setup': {
        'type': setup if deduped_res else 'none',
        'action_line_price': deduped_res[0]['current_line_price'] if deduped_res else None,
        'safety_line_price': deduped_sup[0]['current_line_price'] if deduped_sup else None,
    }
}

for t in selected:
    dashboard_output['trendlines'].append({
        'type': t['type'],
        'label': t['dashboard_label'],
        'from_idx': t['from_idx'],
        'from_price': t['from_price'],
        'to_idx': t['to_idx'],
        'to_price': t['to_price'],
        'touches': t['touches'],
        'touch_indices': t['touch_indices'],
        'grade': t['grade'],
        'broken': t['broken'],
        'extend': True,
        'current_line_price': t['current_line_price'],
        'distance_pct': t['distance_pct']
    })

with open('/home/claude/invest/data/analyses/tori_selected.json', 'w') as f:
    json.dump(dashboard_output, f, indent=2)

print(f"\nSaved selected trendlines to data/analyses/tori_selected.json")
print(f"Dashboard: {len(dashboard_output['trendlines'])} lines to draw")
