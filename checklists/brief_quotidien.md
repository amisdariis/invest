# Checklist Brief Quotidien RKLB

## PARTIE 1 — MORNING MARKET BRIEFING

### 1.1 Synthèse des marchés
- [ ] S&P 500 (niveau + %)
- [ ] Nasdaq Composite (niveau + %)
- [ ] Dow Jones (niveau + %)
- [ ] EUR/USD (taux + %)
- [ ] Sentiment global + narratif macro
- [ ] Futures / pré-market si disponible

### 1.2 Top 3 Tech/IA du jour
Pour chaque (3 valeurs tech/IA, hors-tech uniquement si ⚡ EXCEPTIONNEL) :
- [ ] Ticker + nom + action (Renforcer/Surveiller/Alléger/Éviter)
- [ ] Thèse + zone d'entrée + catalyseur + risque
- [ ] Consensus analystes si disponible

### 1.3 Analyse approfondie (1 valeur chaude)
- [ ] KPIs : CA, BPA, surprise, marges
- [ ] Thèse haussière + risques
- [ ] Consensus + verdict

### 1.4 Agenda catalyseurs tech
- [ ] 4-6 événements (FOMC, CPI, NFP, earnings tech, conférences, régulation)

---

## PARTIE 2 — BRIEF SWING RKLB

### 2.1 Prix & Position
- [ ] RKLB close USD + EUR/USD + RKLB en EUR
- [ ] Position : parts × prix = valeur
- [ ] P&L vs PRU (€43,79) et PMP (€50,50)
- [ ] Gains swing cumulés + bonus parts

### 2.2 Analyse Technique
- [ ] Oscillateurs (RSI, Stoch, MACD, CCI, Momentum, Williams %R)
- [ ] Moyennes mobiles (SMA/EMA : 10, 20, 30, 50, 100, 200)
- [ ] Pivots classiques (S1-S3, R1-R3)
- [ ] Bollinger Bands (%b, bandwidth)
- [ ] Patterns actifs + Setup Rating ChartMill

### 2.3 Swing Score /20
- [ ] Technique /10 (Volume, RSI, BB, S/R, Patterns)
- [ ] Sentiment /10 (News, Analystes, Macro, Post-Earnings)
- [ ] Signal + probabilité + action recommandée

### 2.4 Swing Ouvert (si applicable)
- [ ] Thèse valide ? + P&L + paliers + stop + deadline

### 2.5 Événements Détectés
- [ ] Scan drops ≥5% + recovery <10j

### 2.6 Catalyseurs RKLB
- [ ] Lancements Electron, Neutron, contrats, M&A, insider trades

### 2.7 Niveaux Clés
- [ ] Zones vente (R1, R2, SMA20/50) en USD et EUR
- [ ] Zones rachat (S1, S2, S3, PRU, PMP) en USD et EUR

### 2.8 Signaux Algo (3 stratégies)
- [ ] Tori Trendline : signal + backtest summary
- [ ] Mean Reversion : setup + conviction + backtest summary
- [ ] Momentum & Trend : setup + momentum score + backtest summary
- [ ] Consensus multi-strat (0/3 à 3/3)

---

## PARTIE 3 — SORTIES

### 3.1 Mise à jour des données
- [ ] `data/daily/rklb_daily.csv` — ajouter ligne du jour
- [ ] `data/analyses/score.json` — nouveau score
- [ ] `data/analyses/algo_signals.json` — nouveaux signaux
- [ ] `data/other/catalysts.json` — MAJ catalyseurs
- [ ] `data/swing/position.json` — si changement de position
- [ ] `data/swing/history.json` — si nouveau swing clôturé

### 3.2 Frontend
- [ ] `frontend/js/data.js` — regénérer depuis les fichiers data/

---

## SOURCES FIABLES ✅

| Donnée | Source |
|---|---|
| Prix RKLB | Fox Business, stockanalysis.com |
| Pré-market | Public.com |
| Intraday | uk.investing.com |
| Indices/EUR-USD | TradingEconomics |
| Oscillateurs/MAs/Pivots | FXEmpire |
| Bollinger/Patterns | SwingTradeBot |
| Chart Patterns | ChartMill |

## SOURCES À ÉVITER ❌

FMP quote, SwingTradeBot (prix), ChartMill (prix), Yahoo Finance, Google Finance, MarketScreener, Trefis, FinancialContent, ECB direct
