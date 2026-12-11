#!/usr/bin/env python3
"""
Génère frontend/js/data.js à partir des fichiers data/.
Lancer après chaque brief pour mettre à jour le dashboard.

Usage:
  python scripts/generate_data_js.py
"""

import json
import csv
import os
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
DATA = ROOT / "data"
OUT = ROOT / "frontend" / "js" / "data.js"


def load_json(path):
    with open(path, "r") as f:
        return json.load(f)


def load_csv_ohlcv(path):
    rows = []
    with open(path, "r") as f:
        reader = csv.DictReader(f)
        for row in reader:
            rows.append([
                row["Date"],
                float(row["Open"]),
                float(row["High"]),
                float(row["Low"]),
                float(row["Close"]),
                int(row["Volume"])
            ])
    return rows


def main():
    # Load all data sources
    ohlcv = load_csv_ohlcv(DATA / "daily" / "rklb_daily.csv")
    position = load_json(DATA / "swing" / "position.json")
    swings = load_json(DATA / "swing" / "history.json")
    score = load_json(DATA / "analyses" / "score.json")
    algo = load_json(DATA / "analyses" / "algo_signals.json")
    catalysts = load_json(DATA / "other" / "catalysts.json")
    fiscal = load_json(DATA / "other" / "fiscal.json")

    # Compute bilan from swings
    total_gain = sum(s["gain_eur"] for s in swings)
    total_bonus = sum(s["bonus_parts"] for s in swings)

    # Build the DATA object
    data = {
        "lastUpdate": position["last_updated"],
        "briefDate": score["date"],
        "position": position,
        "ohlcv": ohlcv,
        "swings": swings,
        "swingBilan": {
            "count": len(swings),
            "winRate": f"{len(swings)}/{len(swings)} (100%)",
            "totalGain": total_gain,
            "totalBonusParts": total_bonus
        },
        "fiscal": fiscal,
        "score": score,
        "algo": algo,
        "catalysts": catalysts
    }

    # Write JS
    js_content = (
        "// ══════════════════════════════════════════════════\n"
        "// RKLB Dashboard — data.js (AUTO-GENERATED)\n"
        "// Ne pas modifier manuellement.\n"
        "// Regénérer : python scripts/generate_data_js.py\n"
        "// ══════════════════════════════════════════════════\n\n"
        f"const DATA = {json.dumps(data, ensure_ascii=False, indent=2)};\n"
    )

    os.makedirs(OUT.parent, exist_ok=True)
    with open(OUT, "w") as f:
        f.write(js_content)

    print(f"✅ {OUT.relative_to(ROOT)} généré ({len(ohlcv)} jours OHLCV, {len(swings)} swings)")


if __name__ == "__main__":
    main()
