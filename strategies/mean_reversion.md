# Mean Reversion — Bollinger + RSI

> ⭐ **Meilleure stratégie sur RKLB** (profil volatile, range-bound)

## Logique

Détecte les excès statistiques (prix éloigné de la moyenne) et parie sur un retour à la SMA20.

## Indicateurs

| Indicateur | Paramètres | Rôle |
|---|---|---|
| Bollinger Bands | BB(20, 2σ) | Zone de surachat/survente |
| RSI | RSI(14) | Confirmation momentum |
| Z-Score | (Close - SMA20) / StdDev | Distance à la moyenne |
| Keltner Channel | KC(20, 1.5×ATR) | Squeeze detection |
| StochRSI | StochRSI(14) | Timing précis |
| Volume | Relatif | Confirmation du signal |

## Critères d'entrée

### Mode Standard (conviction ≥ 2/5)
- **LONG** : %B < 0.2 ET RSI < 35 ET au moins 2 triggers sur 5
- **SHORT** : %B > 0.8 ET RSI > 65 ET au moins 2 triggers sur 5

### 5 Triggers de conviction
1. Z-Score > 2.0 ou < -2.0
2. RSI en zone extrême (< 30 ou > 70)
3. %B hors bande (< 0 ou > 1)
4. Keltner Squeeze (BB inside KC)
5. Volume spike (> 2× moyenne 20j)

## Targets
- **Target 1** : SMA20 (mean reversion classique)
- **Target 2** : BB opposée (extension)
- **Stop** : Au-delà de la BB dans la direction du trade

## Critères de succès (backtest RKLB)

| Métrique | Résultat |
|---|---|
| Période | 71 jours (31 août – 9 déc 2026) |
| Trades | 7 |
| Win Rate | 57,1% |
| Profit Factor | 2,73 |
| Return total | +5,98% |
| Avg Hold | 3,7 jours |
| Max Drawdown | -1,8% |

## Pourquoi ça marche sur RKLB

RKLB oscille fréquemment entre des extrêmes (rallies +20% puis corrections -15%).
La mean reversion capture naturellement ces mouvements de retour à la moyenne.
En marché range/choppy (ADX < 25), c'est la stratégie dominante.

## Script

```bash
python mean_reversion_strategy.py --csv data/daily/rklb_daily.csv --no-plot
```
