# RKLB Dashboard

Dashboard de suivi de position swing trading RKLB (Rocket Lab) sur Trade Republic.

## Architecture

```
rklb-dashboard/
├── README.md                    ← Ce fichier
├── data/                        ← Source de vérité (JSON + CSV)
│   ├── daily/
│   │   └── rklb_daily.csv       ← OHLCV quotidien (USD)
│   ├── hourly/
│   │   └── .gitkeep             ← Données 1h (collect_1h.py)
│   ├── swing/
│   │   ├── position.json        ← Position courante (parts, PRU, PMP, dernier swing)
│   │   └── history.json         ← Historique des 6 swings clôturés
│   ├── analyses/
│   │   ├── score.json           ← Swing Score /20 (technique + sentiment)
│   │   └── algo_signals.json    ← Signaux des 3 stratégies algo + consensus
│   └── other/
│       ├── catalysts.json       ← Événements/catalyseurs à venir
│       └── fiscal.json          ← Impact fiscal PFU 30%
├── scripts/                     ← Scripts Python
│   ├── generate_data_js.py      ← Génère frontend/js/data.js depuis data/
│   ├── collect_1h.py            ← Collecteur données 1h (yfinance)
│   ├── tori_trendline_strategy.py
│   ├── mean_reversion_strategy.py
│   └── momentum_trend_strategy.py
├── strategies/                  ← Définitions des stratégies
│   ├── swing_playbook.md        ← Règles swing : scoring, sizing, paliers
│   ├── mean_reversion.md        ← Bollinger + RSI (meilleure sur RKLB)
│   ├── tori_trendline.md        ← Break & retest trendline
│   └── momentum_trend.md        ← EMA + ADX + MACD
├── checklists/                  ← Checklists des briefings
│   └── brief_quotidien.md       ← Checklist brief matinal RKLB
└── frontend/                    ← Interface dashboard
    ├── index.html               ← Page HTML + CSS
    └── js/
        ├── data.js              ← AUTO-GÉNÉRÉ par generate_data_js.py
        ├── indicators.js        ← Calcul SMA, EMA, RSI, ADX, MACD, Bollinger
        ├── charts.js            ← Dessin SVG des graphiques
        └── app.js               ← Logique UI, simulateur, tabs, rendu DOM
```

## Workflow de mise à jour

À chaque brief quotidien :

1. **Mettre à jour les fichiers `data/`** (JSON/CSV) avec les nouvelles données
2. **Lancer** `python scripts/generate_data_js.py` pour regénérer `frontend/js/data.js`
3. **Commit + push** — le dashboard se met à jour automatiquement via GitHub Pages

Le frontend (`index.html`, `indicators.js`, `charts.js`, `app.js`) ne change **jamais** lors d'un brief. Seules les données dans `data/` sont modifiées.

## Séparation des responsabilités

| Couche | Rôle | Modifié quand ? |
|--------|------|-----------------|
| `data/` | Source de vérité | À chaque brief |
| `scripts/generate_data_js.py` | Bridge data → frontend | Rarement (si nouveau champ) |
| `frontend/js/data.js` | Couche données JS (auto-généré) | Jamais manuellement |
| `frontend/js/indicators.js` | Calculs techniques | Rarement |
| `frontend/js/charts.js` | Rendu graphiques SVG | Rarement |
| `frontend/js/app.js` | UI, simulateur, tabs | Rarement |
| `frontend/index.html` | Structure + CSS | Rarement |

## Stratégies algo

| Stratégie | Win Rate | Profit Factor | Adaptée RKLB ? |
|-----------|----------|---------------|-----------------|
| Mean Reversion | 57,1% | 2,73 | ⭐ Oui (volatile) |
| Tori Trendline | 25,0% | 0,51 | Limitée |
| Momentum & Trend | 14,3% | 0,02 | Non (range/choppy) |

Backtest sur 71 jours (31 août – 9 déc 2026).

## Déploiement GitHub Pages

```bash
# Depuis la racine du repo
git add .
git commit -m "MAJ données brief du [date]"
git push
```

GitHub Pages sert `frontend/index.html` comme page principale.
Configurer dans Settings > Pages > Source : dossier `frontend/`.
