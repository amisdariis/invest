# Momentum & Trend Continuation — EMA + ADX + MACD

> Suivi de tendance. Sous-performe sur RKLB en régime choppy.

## Logique

Détecte les tendances établies via EMA crossovers + ADX force et time les entrées avec MACD.

## Indicateurs

| Indicateur | Paramètres | Rôle |
|---|---|---|
| EMA9 / EMA21 | — | Crossover directionnel |
| ADX(14) | — | Force de la tendance (> 25 = trend) |
| +DI / -DI | — | Direction dominante |
| MACD(12,26,9) | — | Timing d'entrée |
| Supertrend | ATR(10), mult 3 | Trailing stop |

## Critères d'entrée

### Momentum Score /5
1. EMA9 > EMA21 (bullish) ou inverse (bearish)
2. ADX > 25 (trend en place)
3. +DI > -DI (direction confirmée)
4. MACD histogramme dans la direction du trade
5. Supertrend aligné

### Entry : momentum ≥ 2/5 + EMA primary crossover

## Trailing Stops
- **Supertrend** : ATR-based trailing (par défaut)
- **ATR** : 2× ATR(14) trailing
- **EMA** : EMA21 comme stop dynamique

## Critères de succès (backtest RKLB)

| Métrique | Résultat |
|---|---|
| Période | 71 jours (31 août – 9 déc 2026) |
| Trades | 7 |
| Win Rate | 14,3% |
| Profit Factor | 0,02 |
| Return total | −5,50% |
| Avg Hold | 7,6 jours |

## Limites sur RKLB

- RKLB passe la majorité du temps en range (ADX < 25)
- Les faux crossovers EMA génèrent beaucoup de whipsaws
- Utile uniquement quand un vrai trend s'installe (ex: rally post-earnings nov)
- À utiliser comme **confirmation**, pas comme signal primaire

## Script

```bash
python momentum_trend_strategy.py --csv data/daily/rklb_daily.csv --no-plot
```
