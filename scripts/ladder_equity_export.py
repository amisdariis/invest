#!/usr/bin/env python3
"""Export equity curve for the asymmetric ladder (UP free, DOWN cost≥2%) for data.js."""

import csv, json
from datetime import datetime

rows = []
with open("data/daily/qqq_daily.csv") as f:
    reader = csv.DictReader(f)
    for r in reader:
        dt = datetime.strptime(r["Date"], "%Y-%m-%d")
        if dt.weekday() >= 5:
            continue
        rows.append({"date": dt, "close": float(r["Close"])})

def daily_ret(i):
    if i == 0: return 0.0
    return rows[i]["close"] / rows[i-1]["close"] - 1.0

# Run ladder: 3 levels, UP free, DOWN cost≥2%
capital_ladder = 10000.0
capital_bh1 = 10000.0
capital_bh2 = 10000.0
level = 0
entry_price = rows[0]["close"]
equity = []

# Sample every ~2 weeks (every 10 trading days)
sample_interval = 10

for i in range(1, len(rows)):
    r = daily_ret(i)

    leverage = [1.0, 1.5, 2.0][level]
    capital_ladder *= (1.0 + leverage * r)
    capital_bh1 *= (1.0 + r)
    capital_bh2 *= (1.0 + 2.0 * r)

    cost_change = abs((rows[i]["close"] - entry_price) / entry_price)
    old_level = level
    if r < 0:
        level = min(2, level + 1)
    elif r > 0:
        if cost_change >= 0.02:
            level = max(0, level - 1)
    if level != old_level:
        entry_price = rows[i]["close"]

    if i % sample_interval == 0 or i == len(rows) - 1:
        equity.append([
            rows[i]["date"].strftime("%Y-%m-%d"),
            round(capital_ladder),
            round(capital_bh1),
            round(capital_bh2),
            level,
            round(r * 100, 2)
        ])

# Output as JS array
print(f"// Equity curve: {len(equity)} points")
print(f"// Format: [date, ladder, bh_x1, bh_x2, level, daily_ret_pct]")
lines = []
for e in equity:
    lines.append(json.dumps(e))
print("[\n  " + ",\n  ".join(lines) + "\n]")
print(f"\n// Total: ladder +{(capital_ladder/10000-1)*100:.0f}%, B&H x1 +{(capital_bh1/10000-1)*100:.0f}%, B&H x2 +{(capital_bh2/10000-1)*100:.0f}%")
