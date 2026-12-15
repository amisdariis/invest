#!/usr/bin/env python3
"""
compute_position.py — Calcule PRU et bilan à partir des transactions réelles Trade Republic.

Formule PRU :
  PRU = (Σ achats - Σ ventes) / nombre de parts actuelles
  = cash net investi / parts détenues

Lit transactions.json (montants réels TR) et produit :
  - position.json avec PRU, bilan, statut

Usage :
  python3 scripts/compute_position.py --shares 888
  python3 scripts/compute_position.py --shares 888 --dry-run
"""

import json
import argparse
import sys
from pathlib import Path

REPO_ROOT = Path(__file__).resolve().parent.parent
TX_PATH = REPO_ROOT / "docs" / "data" / "transactions.json"
POSITION_PATH = REPO_ROOT / "docs" / "data" / "position.json"
SWINGS_PATH = REPO_ROOT / "docs" / "data" / "swings.json"


def load_json(path):
    with open(path, "r") as f:
        return json.load(f)


def save_json(path, data):
    with open(path, "w") as f:
        json.dump(data, f, indent=2, ensure_ascii=False)
    print(f"  ✅ Écrit : {path}")


def compute_from_transactions(transactions, current_shares):
    """
    Calcule le PRU et le bilan à partir des transactions réelles.

    PRU = (total achats - total ventes) / nombre de parts
    """
    total_buys = 0.0
    total_sells = 0.0
    swing_sells = {}  # swing_id → total sell amount
    swing_buys = {}   # swing_id → total buy amount

    print(f"\n  {'Date':<12} {'Type':<6} {'Montant':>12}  {'Label'}")
    print(f"  {'─'*12} {'─'*6} {'─'*12}  {'─'*30}")

    for tx in transactions:
        date = tx["date"]
        typ = tx["type"]
        amount = tx["amount"]
        label = tx.get("label", "")
        swing = tx.get("swing")

        if typ == "buy":
            total_buys += amount
            sign = "-"
            if swing:
                swing_buys[swing] = swing_buys.get(swing, 0) + amount
        else:
            total_sells += amount
            sign = "+"
            if swing:
                swing_sells[swing] = swing_sells.get(swing, 0) + amount

        print(f"  {date:<12} {typ:<6} {sign}€{amount:>10,.2f}  {label}")

    cash_net = total_buys - total_sells

    # PRU = cash net investi / parts
    # Quand swing ouvert (0 parts) : exclure la vente ouverte, PRU = cash avant vente / parts avant vente
    if current_shares > 0:
        pru = cash_net / current_shares
        pru_shares = current_shares
    else:
        # Trouver le swing ouvert (vente sans rachat)
        open_ids = [sid for sid in swing_sells if sid not in swing_buys or swing_buys[sid] == 0]
        if open_ids:
            last_open = max(open_ids)
            open_sell_amount = swing_sells[last_open]
            cash_net_before = total_buys - (total_sells - open_sell_amount)
            # Lire le nombre de parts vendues depuis swings.json
            swings_data = []
            if SWINGS_PATH.exists():
                swings_data = load_json(SWINGS_PATH)
            shares_before = 0
            for s in swings_data:
                if s.get("id") == last_open:
                    shares_before = s.get("shares_sold", 0)
                    break
            pru = cash_net_before / shares_before if shares_before > 0 else 0
            pru_shares = shares_before
            print(f"\n  ⚠️  Swing #{last_open} ouvert — PRU calculé avant vente : €{cash_net_before:,.2f} / {shares_before} = €{pru:.2f}")
        else:
            pru = 0
            pru_shares = 0

    print(f"\n  {'═'*55}")
    print(f"  Total achats:  €{total_buys:>12,.2f}")
    print(f"  Total ventes:  €{total_sells:>12,.2f}")
    print(f"  Cash net:      €{cash_net:>12,.2f}")
    print(f"  Parts:         {current_shares:>12}")
    print(f"  PRU:           €{pru:>12.2f}")

    # Bilan swings
    all_swing_ids = sorted(set(list(swing_sells.keys()) + list(swing_buys.keys())))
    total_swing_gain = 0.0
    swing_details = []

    print(f"\n  Bilan par swing:")
    for sid in all_swing_ids:
        s_sell = swing_sells.get(sid, 0)
        s_buy = swing_buys.get(sid, 0)
        gain = s_sell - s_buy
        status = "closed" if s_buy > 0 else "OPEN"
        total_swing_gain += gain if status == "closed" else 0

        print(f"    S#{sid}: vente €{s_sell:,.2f} - rachat €{s_buy:,.2f} = {'+' if gain >= 0 else ''}€{gain:,.2f} [{status}]")

        is_closed = s_buy > 0
        swing_details.append({
            "id": sid,
            "sell_total": round(s_sell, 2),
            "buy_total": round(s_buy, 2),
            "gain_eur": round(gain, 2) if is_closed else None,
            "status": "closed" if is_closed else "open",
        })

    closed_swings = [s for s in swing_details if s["status"] == "closed"]
    wins = sum(1 for s in closed_swings if s["gain_eur"] > 0)

    print(f"\n  Total gains swings (clôturés): €{total_swing_gain:,.2f}")
    print(f"  Win rate: {wins}/{len(closed_swings)}")

    return {
        "total_buys": round(total_buys, 2),
        "total_sells": round(total_sells, 2),
        "cash_net": round(cash_net, 2),
        "pru": round(pru, 2),
        "swing_details": swing_details,
        "total_swing_gain": round(total_swing_gain, 2),
        "wins": wins,
        "closed_count": len(closed_swings),
    }


def compute_pru_history(transactions):
    """
    Calcule le PRU après chaque swing (pour swings.json).
    Nécessite de connaître le nombre de parts à chaque instant.
    On ne peut pas le faire avec seulement les montants EUR.
    → On calcule le PRU global à chaque swing close.
    """
    # On track le cash net running
    cash_net_running = 0.0
    pru_after_swing = {}

    # On ne peut pas calculer PRU par swing sans connaître le nb de parts
    # à chaque instant. On note juste les gains par swing.
    return pru_after_swing


def build_position_json(result, current_shares, swings_data, today=None):
    """Reconstruit position.json."""
    from datetime import date
    if today is None:
        today = date.today().isoformat()

    # Trouver le dernier swing
    swing_details = result["swing_details"]
    last_swing = swing_details[-1] if swing_details else None

    # Déterminer le statut
    if last_swing and last_swing["status"] == "open":
        status = "open"
    else:
        status = "holding"

    position = {
        "last_updated": today,
        "status": status,
        "shares": current_shares,
        "pru_eur": result["pru"],
        "cash_net_investi": result["cash_net"],
        "total_achats": result["total_buys"],
        "total_ventes": result["total_sells"],
        "last_swing": {
            "id": last_swing["id"] if last_swing else 0,
            "status": last_swing["status"] if last_swing else "none",
            "sell_total": last_swing["sell_total"] if last_swing else 0,
            "buy_total": last_swing["buy_total"] if last_swing else 0,
            "gain_eur": last_swing["gain_eur"] if last_swing else 0,
        },
        "bilan": {
            "swings_closed": result["closed_count"],
            "win_rate": f"{result['wins']}/{result['closed_count']}",
            "total_gain_eur": result["total_swing_gain"],
        },
    }

    # Ajouter les infos du dernier swing depuis swings.json si dispo
    if swings_data and last_swing:
        for s in swings_data:
            if s.get("id") == last_swing["id"]:
                for key in ["sell_date", "buy_date", "sell_price_eur", "buy_price_eur",
                            "shares_sold", "shares_bought", "bonus_parts", "catalyst"]:
                    if key in s:
                        position["last_swing"][key] = s[key]
                break

    return position


def main():
    parser = argparse.ArgumentParser(description="Calcul PRU & bilan RKLB depuis transactions réelles")
    parser.add_argument("--shares", type=float, required=True,
                        help="Nombre de parts actuellement détenues")
    parser.add_argument("--dry-run", action="store_true",
                        help="Afficher les résultats sans écrire les fichiers")
    parser.add_argument("--today", type=str, default=None,
                        help="Date du jour pour last_updated")
    parser.add_argument("--tx", type=str, default=str(TX_PATH),
                        help=f"Chemin du fichier transactions (défaut: {TX_PATH})")
    args = parser.parse_args()

    print(f"📊 Calcul PRU RKLB depuis transactions réelles")
    print(f"   Transactions: {args.tx}")
    print(f"   Parts actuelles: {args.shares}")

    transactions = load_json(args.tx)
    print(f"   {len(transactions)} transactions chargées")

    result = compute_from_transactions(transactions, args.shares)

    if not args.dry_run:
        print(f"\n📝 Écriture position.json...")

        # Charger swings.json pour enrichir position.json
        swings_data = []
        if SWINGS_PATH.exists():
            swings_data = load_json(SWINGS_PATH)

        position = build_position_json(result, args.shares, swings_data, args.today)
        save_json(POSITION_PATH, position)

        print(f"\n✅ Terminé.")
    else:
        print(f"\n🔍 Dry run — aucun fichier modifié.")


if __name__ == "__main__":
    main()
