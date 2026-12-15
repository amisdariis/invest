#!/usr/bin/env python3
"""
compute_position.py — Calcule PRU, gains et bilan à partir des trades bruts.

Lit swings.json (trades bruts) et produit :
  - swings.json mis à jour avec PRU, gains recalculés
  - position.json avec statut courant, bilan, PRU correct

Formules :
  - Vente partielle : PRU inchangé pour les parts restantes
  - Rachat après vente partielle : PRU = (restant × old_PRU + achat × buy_price) / total
  - Vente totale + rachat : PRU = buy_price (position entièrement renouvelée)
  - Cash gain = sell_shares × sell_price - buy_shares × buy_price - fees
  - Bonus parts = buy_shares - sell_shares

Usage :
  python3 scripts/compute_position.py [--dry-run]
  python3 scripts/compute_position.py --initial-shares 700.4 --initial-pru 46.08
"""

import json
import argparse
import sys
import os
from pathlib import Path

# --- Config ---
REPO_ROOT = Path(__file__).resolve().parent.parent
SWINGS_PATH = REPO_ROOT / "docs" / "data" / "swings.json"
POSITION_PATH = REPO_ROOT / "docs" / "data" / "position.json"

# Position initiale (avant le premier swing)
# Doit être fournie par l'utilisateur ou déduite des données.
# 888 parts actuelles - 187.6 bonus cumulés = 700.4 parts initiales
DEFAULT_INITIAL_SHARES = 700.4
DEFAULT_INITIAL_PRU = None  # Calculé à partir du premier swing si non fourni


def load_json(path):
    with open(path, "r") as f:
        return json.load(f)


def save_json(path, data):
    with open(path, "w") as f:
        json.dump(data, f, indent=2, ensure_ascii=False)
    print(f"  ✅ Écrit : {path}")


def compute_initial_pru(swings, initial_shares):
    """
    Tente de déduire le PRU initial en utilisant le premier swing.

    Si le premier swing est une vente partielle, on peut calculer le PRU initial
    si on connaît le PRU après le premier swing. Mais comme ces PRU sont potentiellement
    faux, on utilise une autre approche :

    On remonte à partir des swings "sell-all" (S#4+) où PRU = buy_price,
    puis on vérifie la cohérence.
    """
    # Approche : on trace les parts pour trouver le premier "sell-all"
    shares = initial_shares
    for i, s in enumerate(swings):
        sold = s["shares_sold"]
        remaining = shares - sold
        if remaining <= 0.01:  # sell-all (tolérance pour flottants)
            # Après ce swing, PRU = buy_price, indépendant du PRU initial
            # On ne peut pas déduire le PRU initial à partir de ça
            break
        bought = s["shares_bought"]
        shares = remaining + bought

    # Fallback : on ne peut pas déduire avec certitude → on demande
    print("  ⚠️  PRU initial non fourni et non déductible automatiquement.")
    print(f"     Position initiale : {initial_shares} parts")
    print("     Utilisez --initial-pru pour le spécifier.")
    print("     Le PRU initial n'affecte que les swings partiels (S#1-S#3).")
    print("     Les swings 'sell-all' (S#4+) auront PRU = buy_price dans tous les cas.")
    return None


def compute_all(swings, initial_shares, initial_pru):
    """
    Calcule PRU, gains et bilan pour chaque swing.

    Returns:
        list of dicts avec champs calculés ajoutés
        dict bilan global
    """
    shares = initial_shares
    pru = initial_pru  # Peut être None si inconnu

    results = []
    total_cash_gain = 0.0
    total_bonus_parts = 0.0
    total_fiscal_gain = 0.0

    for s in swings:
        swing_id = s["id"]
        sell_shares = s["shares_sold"]
        buy_shares = s["shares_bought"]
        sell_price = s["sell_price_eur"]
        buy_price = s["buy_price_eur"]
        fees = s.get("fees", 1.0)  # Par défaut 1€ Trade Republic

        # --- Avant le swing ---
        shares_before = shares
        pru_before = pru

        # --- Vente ---
        remaining = shares_before - sell_shares
        is_full_sell = remaining < 0.01  # Tolérance flottant

        # Gain fiscal = (sell_price - PRU) × sell_shares
        if pru_before is not None:
            fiscal_gain = sell_shares * (sell_price - pru_before)
        else:
            fiscal_gain = None

        # --- Rachat ---
        if is_full_sell:
            # Vente totale → nouveau PRU = buy_price
            new_pru = buy_price
            new_shares = buy_shares
        else:
            # Vente partielle → PRU inchangé pour les parts restantes
            # Rachat → moyenne pondérée
            if pru_before is not None:
                new_pru = (remaining * pru_before + buy_shares * buy_price) / (remaining + buy_shares)
            else:
                new_pru = None  # On ne peut pas calculer sans PRU initial
            new_shares = remaining + buy_shares

        # --- Gains du swing ---
        sell_total = sell_shares * sell_price
        buy_total = buy_shares * buy_price
        cash_gain = sell_total - buy_total - fees

        bonus_parts = buy_shares - sell_shares

        # Gain économique = sell_shares × (sell_price - buy_price) - fees
        # = profit par part × parts vendues
        # = cash_gain + bonus_parts × buy_price
        gain_eur = round(sell_shares * (sell_price - buy_price) - fees, 2)

        total_cash_gain += gain_eur
        total_bonus_parts += bonus_parts
        if fiscal_gain is not None:
            total_fiscal_gain += fiscal_gain

        shares = new_shares
        pru = new_pru

        result = {
            # Données brutes (inchangées)
            "id": swing_id,
            "dates": s.get("dates", ""),
            "sell_date": s["sell_date"],
            "buy_date": s["buy_date"],
            "sell_price_eur": sell_price,
            "buy_price_eur": buy_price,
            "shares_sold": sell_shares,
            "shares_bought": buy_shares,
            "catalyst": s.get("catalyst", ""),
            "emoji": s.get("emoji", ""),
            "duration_days": s.get("duration_days", 0),
            # Calculés
            "fees": fees,
            "is_full_sell": is_full_sell,
            "shares_before": round(shares_before, 1),
            "remaining_after_sell": round(max(remaining, 0), 1),
            "pru_before": round(pru_before, 2) if pru_before else None,
            "pru_after": round(new_pru, 2) if new_pru else None,
            "sell_total": round(sell_total, 2),
            "buy_total": round(buy_total, 2),
            "cash_gain": round(cash_gain, 2),
            "bonus_parts": round(bonus_parts, 1),
            "gain_eur": gain_eur,
            "fiscal_gain": round(fiscal_gain, 2) if fiscal_gain is not None else None,
        }
        results.append(result)

        # --- Affichage ---
        full_tag = " [SELL-ALL]" if is_full_sell else f" [PARTIAL: {remaining:.1f} kept]"
        pru_str = f"€{new_pru:.2f}" if new_pru else "N/A"
        print(f"\n  S#{swing_id} {s.get('dates', '')}{full_tag}")
        print(f"    Sell {sell_shares} @ €{sell_price} = €{sell_total:.2f}")
        print(f"    Buy  {buy_shares} @ €{buy_price} = €{buy_total:.2f}")
        print(f"    Gain swing: €{gain_eur:.2f} (cash: €{cash_gain:.2f}) | Bonus: +{bonus_parts:.1f} parts")
        print(f"    PRU: {f'€{pru_before:.2f}' if pru_before else 'N/A'} → {pru_str}")
        if fiscal_gain is not None:
            print(f"    Plus-value fiscale: €{fiscal_gain:.2f}")

    bilan = {
        "swings_closed": len(results),
        "win_rate": f"{sum(1 for r in results if r['gain_eur'] > 0)}/{len(results)}",
        "total_gain_eur": round(total_cash_gain, 2),
        "total_bonus_parts": round(total_bonus_parts, 1),
        "total_fiscal_gain": round(total_fiscal_gain, 2) if initial_pru else None,
    }

    print(f"\n  === BILAN ===")
    print(f"  Swings clôturés: {bilan['swings_closed']}")
    print(f"  Win rate (cash): {bilan['win_rate']}")
    print(f"  Gains swing cumulés: €{bilan['total_gain_eur']:.2f}")
    print(f"  Bonus parts cumulés: +{bilan['total_bonus_parts']:.1f}")
    print(f"  Position finale: {shares:.1f} parts @ PRU {f'€{pru:.2f}' if pru else 'N/A'}")

    return results, bilan, shares, pru


def build_swings_json(results):
    """Reconstruit swings.json avec les données brutes + calculées."""
    output = []
    for r in results:
        entry = {
            "id": r["id"],
            "dates": r["dates"],
            "sell_date": r["sell_date"],
            "buy_date": r["buy_date"],
            "sell_price_eur": r["sell_price_eur"],
            "buy_price_eur": r["buy_price_eur"],
            "shares_sold": r["shares_sold"],
            "shares_bought": r["shares_bought"],
            "fees": r["fees"],
            # Calculés
            "gain_eur": r["gain_eur"],
            "bonus_parts": r["bonus_parts"],
            "pru_after": r["pru_after"],
            "duration_days": r["duration_days"],
            "catalyst": r["catalyst"],
        }
        if r.get("emoji"):
            entry["emoji"] = r["emoji"]
        output.append(entry)
    return output


def build_position_json(results, bilan, final_shares, final_pru, today=None):
    """Reconstruit position.json à partir des résultats calculés."""
    from datetime import date
    if today is None:
        today = date.today().isoformat()

    last = results[-1]

    # Déterminer le statut : si le dernier swing a un buy_date → clôturé
    has_buy = bool(last.get("buy_date"))

    position = {
        "last_updated": today,
        "status": "holding" if has_buy else "open",
        "shares": round(final_shares, 1),
        "pru_eur": final_pru,
        "pmp_eur": 50.50,  # PMP fiscal fixe (à paramétrer si besoin)
        "last_swing": {
            "id": last["id"],
            "sell_date": last["sell_date"],
            "status": "closed" if has_buy else "open",
        },
        "bilan": {
            "swings_closed": bilan["swings_closed"],
            "win_rate": bilan["win_rate"],
            "total_gain_eur": bilan["total_gain_eur"],
            "total_bonus_parts": bilan["total_bonus_parts"],
        },
    }

    if has_buy:
        position["last_swing"]["buy_date"] = last["buy_date"]
        position["last_swing"]["buy_price_eur"] = last["buy_price_eur"]
        position["last_swing"]["sell_price_eur"] = last["sell_price_eur"]
        position["last_swing"]["sell_shares"] = last["shares_sold"]
        position["last_swing"]["buy_shares"] = last["shares_bought"]
        position["last_swing"]["gain_eur"] = last["gain_eur"]
        position["last_swing"]["bonus_parts"] = last["bonus_parts"]
        position["last_swing"]["catalyst"] = last["catalyst"]
    else:
        # Swing ouvert : ajouter paliers
        sell_price = last["sell_price_eur"]
        position["last_swing"]["sell_price_eur"] = sell_price
        position["last_swing"]["sell_shares"] = last["shares_sold"]
        position["last_swing"]["sell_total"] = last["sell_total"]
        position["last_swing"]["target_rebuy_eur"] = round(sell_price * 0.95, 2)
        position["last_swing"]["paliers"] = [
            {"label": "P1 (-7%)", "price_eur": round(sell_price * 0.93, 2)},
            {"label": "P2 (-10%)", "price_eur": round(sell_price * 0.90, 2)},
            {"label": "P3 (-13%)", "price_eur": round(sell_price * 0.87, 2)},
        ]
        position["last_swing"]["stop_rachat_eur"] = round(sell_price * 1.05, 2)

    return position


def main():
    parser = argparse.ArgumentParser(description="Calcul PRU & bilan swings RKLB")
    parser.add_argument("--initial-shares", type=float, default=DEFAULT_INITIAL_SHARES,
                        help=f"Parts initiales avant S#1 (défaut: {DEFAULT_INITIAL_SHARES})")
    parser.add_argument("--initial-pru", type=float, default=DEFAULT_INITIAL_PRU,
                        help="PRU initial avant S#1 (si non fourni, calculé seulement pour sell-all)")
    parser.add_argument("--dry-run", action="store_true",
                        help="Afficher les résultats sans écrire les fichiers")
    parser.add_argument("--today", type=str, default=None,
                        help="Date du jour pour last_updated (défaut: aujourd'hui)")
    args = parser.parse_args()

    print(f"📊 Calcul des positions RKLB")
    print(f"   Swings: {SWINGS_PATH}")
    print(f"   Position initiale: {args.initial_shares} parts", end="")

    if args.initial_pru:
        print(f" @ PRU €{args.initial_pru:.2f}")
    else:
        print(" (PRU initial non fourni — OK pour les sell-all S#4+)")

    # Charger les trades bruts
    swings_raw = load_json(SWINGS_PATH)
    print(f"   {len(swings_raw)} swings chargés")

    # Calculer
    initial_pru = args.initial_pru
    if initial_pru is None:
        # Vérifier si tous les swings après un certain point sont sell-all
        # Pour ceux-là, le PRU initial n'importe pas
        # On met un placeholder pour les partiels
        initial_pru = compute_initial_pru(swings_raw, args.initial_shares)

    results, bilan, final_shares, final_pru = compute_all(
        swings_raw, args.initial_shares, initial_pru
    )

    if not args.dry_run:
        print(f"\n📝 Écriture des fichiers...")

        # Écrire swings.json
        new_swings = build_swings_json(results)
        save_json(SWINGS_PATH, new_swings)

        # Écrire position.json
        new_position = build_position_json(results, bilan, final_shares, final_pru, args.today)
        save_json(POSITION_PATH, new_position)

        print(f"\n✅ Terminé. Vérifiez les fichiers et commitez.")
    else:
        print(f"\n🔍 Dry run — aucun fichier modifié.")


if __name__ == "__main__":
    main()
