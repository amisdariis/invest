# Setup Bot Trading Automatique

## Architecture

```
GitHub Actions (cron toutes les heures, lun-ven, market hours)
  └─ scripts/pipeline.py
       ├─ Fetch prix (yfinance) : RKLB, QQQ, indices, EUR/USD
       ├─ Mise à jour rklb_daily.csv
       ├─ Calcul indicateurs : BB(20,2), RSI(14), %B
       ├─ Signaux : Mean Reversion (achat) + Swing Sell (vente)
       ├─ Mise à jour JSON : algo.json, meta.json, market.json
       ├─ 🗄️ Persistence DB (Supabase) : prix, signaux, pipeline runs
       ├─ Alerte Telegram si signal strength ≥ 2
       └─ Git commit + push → Dashboard GitHub Pages auto-refresh
```

---

## Étape 1 : Créer un Bot Telegram (5 min)

1. Ouvre Telegram et cherche **@BotFather**
2. Envoie `/newbot`
3. Choisis un nom : ex. `RKLB Trading Bot`
4. Choisis un username : ex. `rklb_signals_bot`
5. **Copie le token** (format : `123456789:ABCdefGHIjklMNOpqrsTUVwxyz`)

### Obtenir ton Chat ID

1. Envoie un message à ton bot (n'importe quoi)
2. Ouvre cette URL dans un navigateur (remplace `<TOKEN>`) :
   ```
   https://api.telegram.org/bot<TOKEN>/getUpdates
   ```
3. Cherche `"chat":{"id":` → c'est ton **Chat ID** (un nombre)

---

## Étape 2 : Configurer les Secrets GitHub (2 min)

1. Va sur `https://github.com/amisdariis/invest/settings/secrets/actions`
2. Clique **"New repository secret"** et ajoute :

| Secret Name          | Value                                      |
|---------------------|-------------------------------------------|
| `TELEGRAM_BOT_TOKEN` | Le token du bot (étape 1)                  |
| `TELEGRAM_CHAT_ID`   | Ton Chat ID (étape 1)                     |
| `SUPABASE_URL`       | URL du projet Supabase (voir étape 2b)     |
| `SUPABASE_KEY`       | Service role key Supabase (voir étape 2b)  |

---

## Étape 2b : Configurer Supabase (optionnel, 10 min)

La base de données est **optionnelle** — le pipeline fonctionne sans elle. Mais elle apporte la persistance des prix, signaux, trades et leçons.

### 1. Créer un projet Supabase

1. Va sur [supabase.com](https://supabase.com) et crée un compte gratuit
2. Crée un nouveau projet (région : `eu-west-1` pour la France)
3. Note l'**URL** du projet : `https://xxxxxxxx.supabase.co`
4. Va dans **Settings → API** et copie la **service_role key** (⚠️ pas l'anon key)

### 2. Exécuter le schéma SQL

1. Dans Supabase, va dans **SQL Editor**
2. Copie-colle le contenu de `scripts/schema.sql`
3. Clique **Run** — les 8 tables + 2 vues sont créées

### 3. Ajouter les secrets GitHub

Retourne dans les secrets GitHub (étape 2) et ajoute :

| Secret Name     | Value                                       |
|----------------|---------------------------------------------|
| `SUPABASE_URL`  | `https://xxxxxxxx.supabase.co`             |
| `SUPABASE_KEY`  | La service_role key (commence par `eyJ...`) |

### 4. Test local

```bash
export SUPABASE_URL="https://xxxxxxxx.supabase.co"
export SUPABASE_KEY="eyJ..."
python -c "from scripts.db import TradingDB; db = TradingDB(); print('OK' if db.is_connected else 'FAIL')"
```

### Tables créées

| Table              | Rôle                                   |
|-------------------|----------------------------------------|
| `prices_daily`    | Historique prix journaliers            |
| `prices_intraday` | Prix intraday (futur)                  |
| `signals`         | Audit trail de tous les signaux        |
| `trades`          | Journal des trades (ouverts + fermés)  |
| `trade_lessons`   | Apprentissage sur les trades fermés    |
| `strategy_versions` | Versioning des paramètres stratégie  |
| `pipeline_runs`   | Traçabilité des exécutions pipeline    |
| `fx_rates`        | Historique EUR/USD                     |

---

## Étape 3 : Push le workflow

```bash
git add .github/workflows/signals.yml scripts/pipeline.py
git commit -m "🤖 add automated signals pipeline"
git push
```

---

## Étape 4 : Test

### Test manuel depuis GitHub
1. Va sur `https://github.com/amisdariis/invest/actions`
2. Clique sur "🤖 Trading Signals Pipeline"
3. Clique "Run workflow" → coche "dry_run" pour tester sans Telegram
4. Vérifie les logs

### Test local
```bash
# Sans Telegram (dry run)
DRY_RUN=true python scripts/pipeline.py

# Avec Telegram
export TELEGRAM_BOT_TOKEN="ton_token"
export TELEGRAM_CHAT_ID="ton_chat_id"
python scripts/pipeline.py
```

---

## Planning horaire

Le pipeline tourne automatiquement :
- **Lun-Ven uniquement** (pas de week-end)
- **Toutes les heures à :30** de 14h30 à 21h30 UTC
- = **15h30 à 22h30 heure de Paris** (hiver)
- = **16h30 à 23h30 heure de Paris** (été)

Soit ~8 runs par jour de bourse × ~252 jours/an ≈ 2016 runs/an.
Chaque run prend ~1-2 min → **~2000-4000 min/an** (GitHub free tier : 2000 min/mois → largement suffisant).

---

## Alertes Telegram

Le bot t'envoie un message uniquement quand un signal fort est détecté :

| Signal           | Strength | Alerte ? |
|-----------------|----------|----------|
| Neutre          | 0        | ❌        |
| Watch Buy/Sell  | 1        | ❌        |
| **Buy confirmé**| **2**    | **✅**    |
| **Buy / Sell**  | **3**    | **✅**    |
| **Buy/Sell Fort**| **4**   | **✅**    |

Format du message :
```
🚨 SIGNAL RKLB
📅 2026-12-24
💰 $57.40 (€55.19)

🟢 Mean Reversion: ACHAT — %B=0.142 < 0.15 · Target +3% = $59.12

📊 %B = 0.142 | RSI = 28.3
📈 Dashboard
```

---

## Phase 2 : IBKR (futur)

Quand tu seras prêt à automatiser l'exécution :
1. Ouvrir un compte IBKR
2. Installer `ib_insync` (Python wrapper pour l'API TWS)
3. Ajouter un module `scripts/executor.py` qui :
   - Reçoit les signaux de pipeline.py
   - Passe les ordres via IBKR API
   - Envoie la confirmation sur Telegram
4. Héberger sur un VPS (Hetzner ~€4/mois) ou Railway

Le pipeline actuel est déjà conçu pour cette extension : il suffit d'ajouter l'appel à l'executor après le calcul des signaux.
