# Tori Trendline — Break & Retest

> Stratégie inspirée de Tori Trades. Mieux pour les cassures de niveaux clés.

## Logique

Identifie les trendlines via swing highs/lows, attend la cassure puis le retest comme point d'entrée.

## Indicateurs

| Indicateur | Paramètres | Rôle |
|---|---|---|
| Swing H/L | lookback 20 | Détection de trendlines |
| SMA20 | — | Filtre directionnel |
| SMA50 | — | Tendance LT |
| ATR(14) | — | Sizing du stop loss |

## Critères d'entrée

1. Trendline tracée sur ≥ 2 swing points
2. Cassure confirmée (close au-delà de la trendline)
3. Retest de la trendline (prix revient toucher)
4. Entry au retest, stop sous/dessus la trendline
5. Target : ratio R/R ≥ 1.5

## Critères de succès (backtest RKLB)

| Métrique | Résultat |
|---|---|
| Période | 71 jours (31 août – 9 déc 2026) |
| Trades | 4 |
| Win Rate | 25,0% |
| Profit Factor | 0,51 |
| Return total | −1,03% |
| Meilleur trade | SHORT $59,10→$55,31 (+6,41%) |

## Limites sur RKLB

- Peu de trendlines propres sur un titre aussi volatile
- Les retests sont souvent invalidés par des gaps
- Sous-performe en range, meilleur pour les breakouts de consolidation

## Script

```bash
python tori_trendline_strategy.py --csv data/daily/rklb_daily.csv --no-plot
```
