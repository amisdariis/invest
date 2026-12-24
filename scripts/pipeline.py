#!/usr/bin/env -S python3 -I
"""
pipeline.py — Pipeline automatique de signaux trading
=====================================================
Toutes les heures pendant les market hours :
  1. Fetch les prix RKLB + QQQ via yfinance
  2. Met à jour rklb_daily.csv
  3. Calcule les indicateurs (BB, RSI, %B)
  4. Génère les signaux Mean Reversion + Swing Sell
  5. Met à jour algo.json + meta.json + market.json
  6. Envoie une alerte Telegram si signal fort

Usage local  : python scripts/pipeline.py
GitHub Action: lancé automatiquement toutes les heures (market hours)

Variables d'environnement :
  TELEGRAM_BOT_TOKEN  — token du bot Telegram (@BotFather)
  TELEGRAM_CHAT_ID    — ID du chat/groupe cible
  DRY_RUN             — si "true", affiche les alertes sans les envoyer
"""
import numpy as np
import pandas as pd
import json
import os
import sys
import time
from datetime import datetime, timezone, timedelta
from pathlib import Path

# Optional: yfinance for data fetching
try:
    import yfinance as yf
    HAS_YFINANCE = True
except ImportError:
    HAS_YFINANCE = False

# Optional: requests for Telegram
try:
    import requests
    HAS_REQUESTS = True
except ImportError:
    HAS_REQUESTS = False

# Optional: Supabase DB
try:
    from db import TradingDB
    HAS_DB = True
except ImportError:
    HAS_DB = False


# ─── Paths ─────────────────────────────────────────────────
SCRIPT_DIR = Path(__file__).resolve().parent
ROOT_DIR = SCRIPT_DIR.parent
CSV_PATH = ROOT_DIR / "data" / "daily" / "rklb_daily.csv"
ALGO_JSON = ROOT_DIR / "docs" / "data" / "algo.json"
META_JSON = ROOT_DIR / "docs" / "data" / "meta.json"
MARKET_JSON = ROOT_DIR / "docs" / "data" / "market.json"


# ─── Config ────────────────────────────────────────────────
EUR_USD_FALLBACK = 1.04  # fallback if fetch fails

# Signal thresholds
MR_PCT_B_STRONG = 0.15
MR_PCT_B_WATCH = 0.20
MR_RSI_CONFIRM = 30
MR_TARGET_PCT = 0.03

SS_PCT_B_STRONG = 0.80
SS_PCT_B_WATCH = 0.70
SS_RSI_CONFIRM = 70
SS_RACHAT_PCT = 0.03

# Alert threshold — only send Telegram for signals with strength >= this
ALERT_MIN_STRENGTH = 2


# ─── Market Hours Check ───────────────────────────────────
def is_market_hours() -> bool:
    """Check if US market is currently open (roughly)."""
    now_utc = datetime.now(timezone.utc)
    # US market: 9:30 AM - 4:00 PM ET (UTC-5 winter, UTC-4 summer)
    # Approximate: 14:00 - 21:30 UTC covers both DST cases
    hour_utc = now_utc.hour + now_utc.minute / 60
    weekday = now_utc.weekday()  # 0=Mon, 6=Sun

    if weekday >= 5:  # Weekend
        return False
    if hour_utc < 13.5 or hour_utc > 21.5:
        return False
    return True


# ─── Data Fetching ─────────────────────────────────────────
def fetch_latest_prices():
    """Fetch latest RKLB and QQQ data via yfinance."""
    if not HAS_YFINANCE:
        print("⚠️  yfinance non installé — pip install yfinance")
        return None, None

    try:
        rklb = yf.Ticker("RKLB")
        qqq = yf.Ticker("QQQ")

        # Get last 5 days to handle weekends/holidays
        rklb_hist = rklb.history(period="5d")
        qqq_hist = qqq.history(period="5d")

        if rklb_hist.empty or qqq_hist.empty:
            print("⚠️  Pas de données yfinance")
            return None, None

        rklb_latest = rklb_hist.iloc[-1]
        qqq_latest = qqq_hist.iloc[-1]

        rklb_data = {
            "date": str(rklb_hist.index[-1].date()),
            "open": round(float(rklb_latest["Open"]), 2),
            "high": round(float(rklb_latest["High"]), 2),
            "low": round(float(rklb_latest["Low"]), 2),
            "close": round(float(rklb_latest["Close"]), 2),
            "volume": int(rklb_latest["Volume"]),
        }

        qqq_data = {
            "date": str(qqq_hist.index[-1].date()),
            "close": round(float(qqq_latest["Close"]), 2),
            "change_pct": round(
                (float(qqq_latest["Close"]) / float(qqq_hist.iloc[-2]["Close"]) - 1) * 100, 2
            ) if len(qqq_hist) >= 2 else 0.0,
        }

        # Also fetch intraday quote for pre/post market
        rklb_info = rklb.fast_info
        rklb_data["market_price"] = round(float(rklb_info.last_price), 2) if hasattr(rklb_info, 'last_price') else rklb_data["close"]

        return rklb_data, qqq_data

    except Exception as e:
        print(f"⚠️  Erreur yfinance: {e}")
        return None, None


def fetch_eur_usd():
    """Fetch EUR/USD rate."""
    if not HAS_YFINANCE:
        return EUR_USD_FALLBACK
    try:
        eurusd = yf.Ticker("EURUSD=X")
        hist = eurusd.history(period="1d")
        if not hist.empty:
            return round(float(hist.iloc[-1]["Close"]), 4)
    except Exception:
        pass
    return EUR_USD_FALLBACK


def fetch_index_data():
    """Fetch major index data for market.json."""
    if not HAS_YFINANCE:
        return {}

    tickers = {
        "sp500": "^GSPC",
        "nasdaq": "^IXIC",
        "dow": "^DJI",
        "vix": "^VIX",
    }

    result = {}
    for name, symbol in tickers.items():
        try:
            t = yf.Ticker(symbol)
            hist = t.history(period="5d")
            if len(hist) >= 2:
                latest = hist.iloc[-1]
                prev = hist.iloc[-2]
                result[name] = {
                    "close": round(float(latest["Close"]), 2),
                    "change_pct": round(
                        (float(latest["Close"]) / float(prev["Close"]) - 1) * 100, 2
                    ),
                }
        except Exception:
            pass

    return result


# ─── CSV Update ────────────────────────────────────────────
def update_csv(rklb_data: dict):
    """Add today's RKLB data to rklb_daily.csv if not already present."""
    df = pd.read_csv(CSV_PATH, parse_dates=["Date"])

    today_str = rklb_data["date"]
    if today_str in df["Date"].astype(str).values:
        # Update existing row (intraday update)
        mask = df["Date"].astype(str) == today_str
        df.loc[mask, "Open"] = rklb_data["open"]
        df.loc[mask, "High"] = rklb_data["high"]
        df.loc[mask, "Low"] = rklb_data["low"]
        df.loc[mask, "Close"] = rklb_data["close"]
        df.loc[mask, "Volume"] = rklb_data["volume"]
        df.to_csv(CSV_PATH, index=False)
        print(f"📊 CSV mis à jour pour {today_str} (intraday)")
    else:
        # Append new row
        new_row = pd.DataFrame([{
            "Date": today_str,
            "Open": rklb_data["open"],
            "High": rklb_data["high"],
            "Low": rklb_data["low"],
            "Close": rklb_data["close"],
            "Volume": rklb_data["volume"],
        }])
        df = pd.concat([df, new_row], ignore_index=True)
        df.to_csv(CSV_PATH, index=False)
        print(f"📊 Nouvelle ligne CSV ajoutée pour {today_str}")


# ─── Indicators ───────────────────────────────────────────
def compute_indicators(df: pd.DataFrame, bb_period=20, bb_std=2.0, rsi_period=14):
    df = df.copy()
    c = df["Close"]
    h = df["High"]
    l = df["Low"]

    # Bollinger Bands + %B
    df["SMA20"] = c.rolling(bb_period).mean()
    df["BB_std"] = c.rolling(bb_period).std()
    df["BB_upper"] = df["SMA20"] + bb_std * df["BB_std"]
    df["BB_lower"] = df["SMA20"] - bb_std * df["BB_std"]
    df["pctB"] = (c - df["BB_lower"]) / (df["BB_upper"] - df["BB_lower"])

    # RSI
    delta = c.diff()
    gain = delta.where(delta > 0, 0.0)
    loss = (-delta).where(delta < 0, 0.0)
    avg_gain = gain.ewm(span=rsi_period, adjust=False).mean()
    avg_loss = loss.ewm(span=rsi_period, adjust=False).mean()
    rs = avg_gain / (avg_loss + 1e-10)
    df["RSI"] = 100 - (100 / (1 + rs))

    # CCI
    tp = (h + l + c) / 3
    sma_tp = tp.rolling(20).mean()
    mad = tp.rolling(20).apply(lambda x: np.abs(x - x.mean()).mean(), raw=True)
    df["CCI"] = (tp - sma_tp) / (0.015 * mad + 1e-10)

    # Volume ratio
    df["vol_ratio"] = df["Volume"] / (df["Volume"].rolling(20).mean() + 1)

    return df


# ─── Signal Logic ─────────────────────────────────────────
def compute_mean_reversion_signal(row):
    pctB = row["pctB"]
    rsi = row["RSI"]
    close = row["Close"]

    signal = {
        "type": "none", "strength": 0, "text": "",
        "pctB": round(pctB, 3) if not pd.isna(pctB) else None,
        "rsi": round(rsi, 1) if not pd.isna(rsi) else None,
        "target_price": None, "rules_met": []
    }

    if pd.isna(pctB) or pd.isna(rsi):
        signal["text"] = "Donnees insuffisantes"
        return signal

    if pctB < MR_PCT_B_STRONG:
        signal["type"] = "buy"
        signal["strength"] = 3
        signal["target_price"] = round(close * (1 + MR_TARGET_PCT), 2)
        signal["rules_met"].append(f"%B < {MR_PCT_B_STRONG}")
        signal["text"] = f"ACHAT — %B={pctB:.3f} < {MR_PCT_B_STRONG} · Target +{MR_TARGET_PCT*100:.0f}% = ${signal['target_price']:.2f}"
        if rsi < MR_RSI_CONFIRM:
            signal["strength"] = 4
            signal["rules_met"].append(f"RSI < {MR_RSI_CONFIRM}")
            signal["text"] = f"ACHAT FORT — %B={pctB:.3f} + RSI={rsi:.0f} < {MR_RSI_CONFIRM} · Target +{MR_TARGET_PCT*100:.0f}% = ${signal['target_price']:.2f}"
    elif pctB < MR_PCT_B_WATCH and rsi < MR_RSI_CONFIRM:
        signal["type"] = "buy"
        signal["strength"] = 2
        signal["target_price"] = round(close * (1 + MR_TARGET_PCT), 2)
        signal["rules_met"].extend([f"%B < {MR_PCT_B_WATCH}", f"RSI < {MR_RSI_CONFIRM}"])
        signal["text"] = f"ACHAT (confirme) — %B={pctB:.3f} + RSI={rsi:.0f}"
    elif pctB < MR_PCT_B_WATCH:
        signal["type"] = "watch_buy"
        signal["strength"] = 1
        signal["rules_met"].append(f"%B < {MR_PCT_B_WATCH}")
        signal["text"] = f"ZONE ACHAT — %B={pctB:.3f} < {MR_PCT_B_WATCH} · RSI={rsi:.0f}"
    else:
        signal["text"] = f"Neutre — %B={pctB:.3f} · RSI={rsi:.0f}"

    return signal


def compute_swing_sell_signal(row):
    pctB = row["pctB"]
    rsi = row["RSI"]
    close = row["Close"]

    signal = {
        "type": "none", "strength": 0, "text": "",
        "pctB": round(pctB, 3) if not pd.isna(pctB) else None,
        "rsi": round(rsi, 1) if not pd.isna(rsi) else None,
        "target_price": None, "rules_met": []
    }

    if pd.isna(pctB) or pd.isna(rsi):
        signal["text"] = "Donnees insuffisantes"
        return signal

    if pctB > SS_PCT_B_STRONG and rsi > SS_RSI_CONFIRM:
        signal["type"] = "sell"
        signal["strength"] = 4
        signal["target_price"] = round(close * (1 - SS_RACHAT_PCT), 2)
        signal["rules_met"].extend([f"%B > {SS_PCT_B_STRONG}", f"RSI > {SS_RSI_CONFIRM}"])
        signal["text"] = f"VENTE SWING FORT — %B={pctB:.3f} + RSI={rsi:.0f} > {SS_RSI_CONFIRM} · Rachat -{SS_RACHAT_PCT*100:.0f}% = ${signal['target_price']:.2f}"
    elif pctB > SS_PCT_B_STRONG:
        signal["type"] = "sell"
        signal["strength"] = 3
        signal["target_price"] = round(close * (1 - SS_RACHAT_PCT), 2)
        signal["rules_met"].append(f"%B > {SS_PCT_B_STRONG}")
        signal["text"] = f"VENTE SWING — %B={pctB:.3f} > {SS_PCT_B_STRONG} · Rachat -{SS_RACHAT_PCT*100:.0f}% = ${signal['target_price']:.2f}"
    elif pctB > SS_PCT_B_WATCH:
        signal["type"] = "watch_sell"
        signal["strength"] = 1
        signal["rules_met"].append(f"%B > {SS_PCT_B_WATCH}")
        signal["text"] = f"ZONE VENTE — %B={pctB:.3f} > {SS_PCT_B_WATCH} · RSI={rsi:.0f}"
    else:
        signal["text"] = f"Neutre — %B={pctB:.3f} · RSI={rsi:.0f}"

    return signal


# ─── JSON Updates ──────────────────────────────────────────
def update_algo_json(mr_signal, ss_signal, df):
    """Update algo.json with computed signals."""
    date_str = str(df.index[-1].date()) if hasattr(df.index[-1], 'date') else str(df.index[-1])

    # Build recent %B history
    recent_pctb = []
    for i in range(-min(10, len(df)), 0):
        r = df.iloc[i]
        d = str(df.index[i].date()) if hasattr(df.index[i], 'date') else str(df.index[i])
        if not pd.isna(r["pctB"]):
            recent_pctb.append({
                "date": d, "pctB": round(r["pctB"], 3),
                "rsi": round(r["RSI"], 1), "close": round(r["Close"], 2)
            })

    # Preserve tori_trendline
    existing = {}
    if ALGO_JSON.exists():
        with open(ALGO_JSON) as f:
            existing = json.load(f)
    tori = existing.get("strategies", {}).get("tori_trendline", {})

    # Consensus
    if mr_signal["type"] == "buy":
        consensus = {"bullish": 2, "total": 2, "verdict": "ACHAT", "verdict_emoji": "🟢"}
    elif ss_signal["type"] == "sell":
        consensus = {"bullish": 0, "total": 2, "verdict": "SWING SELL", "verdict_emoji": "🔴"}
    else:
        consensus = {"bullish": 1, "total": 2, "verdict": "NEUTRE", "verdict_emoji": "⏸️"}

    algo = {
        "date": date_str,
        "strategies": {
            "tori_trendline": tori,
            "mean_reversion": {
                "name": "Mean Reversion %B", "icon": "🔄",
                "backtest": {"period": "135 bars (jun-dec 2026)", "best_config": "%B < 0.15, target +3%",
                             "trades": 5, "win_rate": "100%", "total_pnl": "+36.30%"},
                "signal": mr_signal["type"], "signal_text": mr_signal["text"],
                "signal_strength": mr_signal["strength"],
                "target_price": mr_signal["target_price"],
                "rules_met": mr_signal["rules_met"],
                "indicators": {"pctB": mr_signal["pctB"], "rsi": mr_signal["rsi"]},
                "rules": {"primary": "%B < 0.15 → ACHAT (target +3%)",
                          "confirmed": "%B < 0.20 + RSI < 30 → ACHAT confirmé"},
                "checklist": [
                    {"text": f"BB(20, 2σ) — %B = {mr_signal['pctB']}", "status": "checked"},
                    {"text": f"RSI(14) = {mr_signal['rsi']}", "status": "checked"},
                    {"text": "Seuil achat : %B < 0.15",
                     "status": "checked" if mr_signal.get("pctB") and mr_signal["pctB"] < 0.15 else ""},
                    {"text": "Confirmation : RSI < 30",
                     "status": "checked" if mr_signal.get("rsi") and mr_signal["rsi"] < 30 else ""},
                ]
            },
            "swing_sell": {
                "name": "Swing Sell %B", "icon": "📉",
                "backtest": {"period": "135 bars (jun-dec 2026)", "best_config": "%B > 0.80, rachat -3%",
                             "trades": 5, "win_rate": "100%", "total_bonus": "+33.3 parts/100"},
                "signal": ss_signal["type"], "signal_text": ss_signal["text"],
                "signal_strength": ss_signal["strength"],
                "target_price": ss_signal["target_price"],
                "rules_met": ss_signal["rules_met"],
                "indicators": {"pctB": ss_signal["pctB"], "rsi": ss_signal["rsi"]},
                "rules": {"primary": "%B > 0.80 → VENTE swing (rachat -3%)",
                          "confirmed": "%B > 0.80 + RSI > 70 → VENTE FORTE"},
                "checklist": [
                    {"text": f"BB(20, 2σ) — %B = {ss_signal['pctB']}", "status": "checked"},
                    {"text": f"RSI(14) = {ss_signal['rsi']}", "status": "checked"},
                    {"text": "Seuil vente : %B > 0.80",
                     "status": "checked" if ss_signal.get("pctB") and ss_signal["pctB"] > 0.80 else ""},
                    {"text": "Confirmation : RSI > 70",
                     "status": "checked" if ss_signal.get("rsi") and ss_signal["rsi"] > 70 else ""},
                ]
            }
        },
        "signals_summary": {
            "mean_reversion": mr_signal["type"], "swing_sell": ss_signal["type"],
            "pctB": mr_signal["pctB"], "rsi": mr_signal["rsi"]
        },
        "recent_pctb": recent_pctb,
        "consensus": consensus,
    }

    with open(ALGO_JSON, "w") as f:
        json.dump(algo, f, indent=2, ensure_ascii=False)
    print(f"✅ algo.json mis à jour")


def update_meta_json(rklb_data, eur_usd):
    """Update meta.json with latest timestamp and EUR/USD."""
    meta = {}
    if META_JSON.exists():
        with open(META_JSON) as f:
            meta = json.load(f)

    paris_tz = timezone(timedelta(hours=1))
    now_paris = datetime.now(paris_tz)

    meta["lastUpdate"] = now_paris.strftime("%Y-%m-%d %H:%M")
    meta["eurUsd"] = eur_usd
    meta["source"] = "pipeline-auto"

    with open(META_JSON, "w") as f:
        json.dump(meta, f, indent=2, ensure_ascii=False)
    print(f"✅ meta.json mis à jour — {meta['lastUpdate']}")


def update_market_json(index_data, qqq_data):
    """Update market.json with latest index data."""
    market = {}
    if MARKET_JSON.exists():
        with open(MARKET_JSON) as f:
            market = json.load(f)

    if qqq_data:
        market["qqq"] = {"close": qqq_data["close"], "change_pct": qqq_data["change_pct"]}
    for name, data in index_data.items():
        market[name] = data

    with open(MARKET_JSON, "w") as f:
        json.dump(market, f, indent=2, ensure_ascii=False)
    print(f"✅ market.json mis à jour")


# ─── Telegram ──────────────────────────────────────────────
def send_telegram(message: str):
    """Send a Telegram alert."""
    token = os.environ.get("TELEGRAM_BOT_TOKEN")
    chat_id = os.environ.get("TELEGRAM_CHAT_ID")
    dry_run = os.environ.get("DRY_RUN", "").lower() == "true"

    if dry_run:
        print(f"🔔 [DRY RUN] Telegram alert:\n{message}")
        return True

    if not token or not chat_id:
        print("⚠️  TELEGRAM_BOT_TOKEN ou TELEGRAM_CHAT_ID non configuré")
        return False

    if not HAS_REQUESTS:
        print("⚠️  requests non installé")
        return False

    url = f"https://api.telegram.org/bot{token}/sendMessage"
    payload = {
        "chat_id": chat_id,
        "text": message,
        "parse_mode": "Markdown",
        "disable_web_page_preview": True,
    }

    try:
        resp = requests.post(url, json=payload, timeout=10)
        if resp.status_code == 200:
            print("📲 Alerte Telegram envoyée !")
            return True
        else:
            print(f"⚠️  Telegram error {resp.status_code}: {resp.text}")
            return False
    except Exception as e:
        print(f"⚠️  Telegram exception: {e}")
        return False


def build_alert_message(mr_signal, ss_signal, rklb_data, eur_usd):
    """Build Telegram alert message."""
    close = rklb_data["close"]
    close_eur = round(close / eur_usd, 2)

    lines = [
        f"🚨 *SIGNAL RKLB*",
        f"📅 {rklb_data['date']}",
        f"💰 ${close} (€{close_eur})",
        "",
    ]

    if mr_signal["strength"] >= ALERT_MIN_STRENGTH:
        emoji = "🟢🟢" if mr_signal["strength"] >= 4 else "🟢"
        lines.append(f"{emoji} *Mean Reversion*: {mr_signal['text']}")
        if mr_signal["target_price"]:
            lines.append(f"   🎯 Target: ${mr_signal['target_price']}")

    if ss_signal["strength"] >= ALERT_MIN_STRENGTH:
        emoji = "🔴🔴" if ss_signal["strength"] >= 4 else "🔴"
        lines.append(f"{emoji} *Swing Sell*: {ss_signal['text']}")
        if ss_signal["target_price"]:
            lines.append(f"   🎯 Rachat: ${ss_signal['target_price']}")

    lines.extend([
        "",
        f"📊 %B = {mr_signal['pctB']} | RSI = {mr_signal['rsi']}",
        f"📈 [Dashboard](https://amisdariis.github.io/invest/)",
    ])

    return "\n".join(lines)


# ─── Main ─────────────────────────────────────────────────
def main():
    t0 = time.time()
    print("=" * 60)
    print(f"🤖 Pipeline Trading — {datetime.now(timezone.utc).strftime('%Y-%m-%d %H:%M UTC')}")
    print("=" * 60)

    # 0. Init DB (graceful — pipeline works without it)
    db = None
    run_id = None
    if HAS_DB:
        db = TradingDB()
        if db.is_connected:
            run_id = db.start_pipeline_run(tickers=["RKLB", "QQQ"], data_source="yfinance")
            print(f"🗄️  Pipeline run: {run_id}")
        else:
            db = None

    signals_count = 0
    alerts_count = 0

    try:
        # 1. Fetch latest prices
        print("\n📡 Fetching prices...")
        rklb_data, qqq_data = fetch_latest_prices()
        if not rklb_data:
            if db and run_id:
                db.end_pipeline_run(run_id, status="error", error_message="Impossible de récupérer les prix RKLB", duration=time.time() - t0)
            print("❌ Impossible de récupérer les prix RKLB — abandon")
            sys.exit(1)

        print(f"   RKLB: ${rklb_data['close']} (O:{rklb_data['open']} H:{rklb_data['high']} L:{rklb_data['low']})")
        if qqq_data:
            print(f"   QQQ:  ${qqq_data['close']} ({qqq_data['change_pct']:+.2f}%)")

        # 2. Fetch EUR/USD
        eur_usd = fetch_eur_usd()
        print(f"   EUR/USD: {eur_usd}")

        # 3. Fetch index data
        index_data = fetch_index_data()
        for name, data in index_data.items():
            print(f"   {name.upper()}: {data['close']} ({data['change_pct']:+.2f}%)")

        # ── DB: Store prices & FX ──
        if db:
            db.upsert_daily_price("RKLB", rklb_data["date"],
                                  rklb_data["open"], rklb_data["high"],
                                  rklb_data["low"], rklb_data["close"],
                                  rklb_data.get("volume", 0))
            if qqq_data:
                db.upsert_daily_price("QQQ", qqq_data.get("date", rklb_data["date"]),
                                      qqq_data.get("open", 0), qqq_data.get("high", 0),
                                      qqq_data.get("low", 0), qqq_data["close"],
                                      qqq_data.get("volume", 0))
            db.upsert_fx_rate("EUR/USD", rklb_data["date"], eur_usd)

        # 4. Update CSV
        print("\n📊 Mise à jour CSV...")
        update_csv(rklb_data)

        # 5. Compute indicators
        print("\n🧮 Calcul indicateurs...")
        df = pd.read_csv(CSV_PATH, parse_dates=["Date"], index_col="Date")
        df = df.sort_index()

        if len(df) < 25:
            if db and run_id:
                db.end_pipeline_run(run_id, status="error", error_message=f"Pas assez de données: {len(df)} bars", duration=time.time() - t0)
            print(f"❌ Pas assez de données : {len(df)} bars (min 25)")
            sys.exit(1)

        df = compute_indicators(df)

        # 6. Compute signals
        last = df.iloc[-1]
        mr_signal = compute_mean_reversion_signal(last)
        ss_signal = compute_swing_sell_signal(last)

        print(f"\n📊 Signaux :")
        print(f"   Mean Reversion : [{mr_signal['strength']}] {mr_signal['text']}")
        print(f"   Swing Sell     : [{ss_signal['strength']}] {ss_signal['text']}")

        # ── DB: Log signals ──
        if db:
            if mr_signal["strength"] >= 1:
                db.log_signal("RKLB", "mean_reversion", mr_signal["text"],
                              mr_signal["strength"],
                              pct_b=mr_signal.get("pctB"),
                              rsi=mr_signal.get("rsi"),
                              close=rklb_data["close"],
                              target_price=mr_signal.get("target_price"),
                              signal_text=mr_signal["text"],
                              pipeline_run_id=run_id)
                signals_count += 1
            if ss_signal["strength"] >= 1:
                db.log_signal("RKLB", "swing_sell", ss_signal["text"],
                              ss_signal["strength"],
                              pct_b=ss_signal.get("pctB"),
                              rsi=ss_signal.get("rsi"),
                              close=rklb_data["close"],
                              signal_text=ss_signal["text"],
                              pipeline_run_id=run_id)
                signals_count += 1

        # 7. Update JSON files
        print("\n📁 Mise à jour JSON...")
        update_algo_json(mr_signal, ss_signal, df)
        update_meta_json(rklb_data, eur_usd)
        if qqq_data or index_data:
            update_market_json(index_data, qqq_data)

        # 8. Send Telegram alert if needed
        max_strength = max(mr_signal["strength"], ss_signal["strength"])
        if max_strength >= ALERT_MIN_STRENGTH:
            print(f"\n🚨 Signal détecté (strength={max_strength}) — envoi alerte...")
            msg = build_alert_message(mr_signal, ss_signal, rklb_data, eur_usd)
            if send_telegram(msg):
                alerts_count += 1
        else:
            print(f"\n😴 Pas de signal fort (max strength={max_strength} < {ALERT_MIN_STRENGTH})")

        # ── DB: End pipeline run ──
        if db and run_id:
            db.end_pipeline_run(run_id, status="success",
                                signals_generated=signals_count,
                                alerts_sent=alerts_count,
                                duration=time.time() - t0)

        print("\n✅ Pipeline terminé !")
        return 0

    except Exception as e:
        if db and run_id:
            db.end_pipeline_run(run_id, status="error",
                                error_message=str(e),
                                duration=time.time() - t0)
        raise


if __name__ == "__main__":
    sys.exit(main() or 0)
