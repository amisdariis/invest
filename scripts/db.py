#!/usr/bin/env python3
"""
db.py — Module d'accès à la base de données Supabase PostgreSQL
================================================================
Fournit les fonctions CRUD pour le pipeline trading.

Usage:
    from db import TradingDB
    db = TradingDB()  # lit SUPABASE_URL + SUPABASE_KEY depuis env
    db.upsert_daily_price("RKLB", "2026-12-24", 57.40, ...)
    db.log_signal("RKLB", "mean_reversion", "buy", 3, ...)
    db.log_trade("RKLB", "mean_reversion", "buy", "2026-12-24", 57.40, 100)

Variables d'environnement :
    SUPABASE_URL    — URL du projet Supabase (ex: https://xxx.supabase.co)
    SUPABASE_KEY    — Service role key (pas l'anon key !)
"""
import os
import json
import uuid
from datetime import datetime, timezone, timedelta
from typing import Optional

try:
    from supabase import create_client, Client
    HAS_SUPABASE = True
except ImportError:
    HAS_SUPABASE = False

try:
    import requests as _requests
    HAS_REQUESTS = True
except ImportError:
    HAS_REQUESTS = False


class TradingDB:
    """Interface with Supabase PostgreSQL for the trading pipeline."""

    def __init__(self):
        self.url = os.environ.get("SUPABASE_URL", "")
        self.key = os.environ.get("SUPABASE_KEY", "")
        self.client: Optional[Client] = None
        self._connected = False

        if not self.url or not self.key:
            print("⚠️  SUPABASE_URL ou SUPABASE_KEY non configuré — mode offline")
            return

        if HAS_SUPABASE:
            try:
                self.client = create_client(self.url, self.key)
                self._connected = True
                print("✅ Connecté à Supabase")
            except Exception as e:
                print(f"⚠️  Erreur connexion Supabase: {e}")
        elif HAS_REQUESTS:
            # Fallback: use REST API directly
            self._connected = True
            print("✅ Supabase via REST API (sans SDK)")
        else:
            print("⚠️  Ni supabase-py ni requests disponible")

    @property
    def is_connected(self) -> bool:
        return self._connected

    # ─── REST API fallback ─────────────────────────────────
    def _rest_call(self, table: str, method: str = "GET",
                   data: dict = None, params: dict = None) -> dict:
        """Direct REST API call to Supabase PostgREST."""
        url = f"{self.url}/rest/v1/{table}"
        headers = {
            "apikey": self.key,
            "Authorization": f"Bearer {self.key}",
            "Content-Type": "application/json",
            "Prefer": "return=representation",
        }
        if method == "POST":
            headers["Prefer"] = "return=representation,resolution=merge-duplicates"

        resp = _requests.request(method, url, headers=headers,
                                 json=data, params=params, timeout=15)
        resp.raise_for_status()
        return resp.json() if resp.text else {}

    def _upsert(self, table: str, data: dict):
        """Insert or update a row."""
        if self.client:
            return self.client.table(table).upsert(data).execute()
        elif HAS_REQUESTS:
            return self._rest_call(table, "POST", data)

    def _insert(self, table: str, data: dict):
        """Insert a new row."""
        if self.client:
            return self.client.table(table).insert(data).execute()
        elif HAS_REQUESTS:
            headers = {
                "apikey": self.key,
                "Authorization": f"Bearer {self.key}",
                "Content-Type": "application/json",
                "Prefer": "return=representation",
            }
            resp = _requests.post(f"{self.url}/rest/v1/{table}",
                                  headers=headers, json=data, timeout=15)
            resp.raise_for_status()
            return resp.json()

    def _select(self, table: str, params: dict = None):
        """Select rows."""
        if self.client:
            query = self.client.table(table).select("*")
            # Simple filter support
            if params:
                for key, val in params.items():
                    query = query.eq(key, val)
            return query.execute().data
        elif HAS_REQUESTS:
            return self._rest_call(table, "GET", params=params)

    # ─── Prix Daily ────────────────────────────────────────
    def upsert_daily_price(self, ticker: str, date: str, open_: float,
                           high: float, low: float, close: float,
                           volume: int, source: str = "yfinance"):
        """Insert or update a daily price bar."""
        if not self._connected:
            return
        try:
            self._upsert("prices_daily", {
                "ticker": ticker,
                "date": date,
                "open": open_,
                "high": high,
                "low": low,
                "close": close,
                "volume": volume,
                "source": source,
            })
        except Exception as e:
            print(f"⚠️  DB upsert_daily_price error: {e}")

    def upsert_intraday_price(self, ticker: str, timestamp: str,
                               open_: float, high: float, low: float,
                               close: float, volume: int,
                               source: str = "yfinance"):
        """Insert or update an intraday price bar."""
        if not self._connected:
            return
        try:
            self._upsert("prices_intraday", {
                "ticker": ticker,
                "timestamp": timestamp,
                "open": open_,
                "high": high,
                "low": low,
                "close": close,
                "volume": volume,
                "source": source,
            })
        except Exception as e:
            print(f"⚠️  DB upsert_intraday_price error: {e}")

    # ─── Signaux ───────────────────────────────────────────
    def log_signal(self, ticker: str, strategy: str, signal_type: str,
                   strength: int, pct_b: float = None, rsi: float = None,
                   close: float = None, target_price: float = None,
                   rules_met: list = None, signal_text: str = None,
                   pipeline_run_id: str = None, cci: float = None) -> Optional[int]:
        """Log a signal to the database. Returns signal ID."""
        if not self._connected:
            return None
        try:
            data = {
                "ticker": ticker,
                "strategy": strategy,
                "signal_type": signal_type,
                "strength": strength,
                "pct_b": pct_b,
                "rsi": rsi,
                "cci": cci,
                "close": close,
                "target_price": target_price,
                "rules_met": rules_met or [],
                "signal_text": signal_text,
                "pipeline_run_id": pipeline_run_id,
            }
            result = self._insert("signals", data)
            if isinstance(result, list) and result:
                return result[0].get("id")
            elif hasattr(result, 'data') and result.data:
                return result.data[0].get("id")
        except Exception as e:
            print(f"⚠️  DB log_signal error: {e}")
        return None

    # ─── Trades ────────────────────────────────────────────
    def open_trade(self, ticker: str, strategy: str, side: str,
                   entry_date: str, entry_price: float,
                   shares: int, entry_price_eur: float = None,
                   entry_signal_id: int = None,
                   entry_reason: str = None,
                   broker: str = "trade_republic",
                   notes: str = None) -> Optional[int]:
        """Log a new trade (open). Returns trade ID."""
        if not self._connected:
            return None
        try:
            data = {
                "ticker": ticker, "strategy": strategy, "side": side,
                "entry_date": entry_date, "entry_price": entry_price,
                "entry_price_eur": entry_price_eur, "shares": shares,
                "entry_signal_id": entry_signal_id,
                "entry_reason": entry_reason,
                "status": "open", "broker": broker, "notes": notes,
            }
            result = self._insert("trades", data)
            if isinstance(result, list) and result:
                trade_id = result[0].get("id")
                print(f"📝 Trade #{trade_id} ouvert : {side} {shares}× {ticker} @ ${entry_price}")
                return trade_id
            elif hasattr(result, 'data') and result.data:
                trade_id = result.data[0].get("id")
                print(f"📝 Trade #{trade_id} ouvert : {side} {shares}× {ticker} @ ${entry_price}")
                return trade_id
        except Exception as e:
            print(f"⚠️  DB open_trade error: {e}")
        return None

    def close_trade(self, trade_id: int, exit_date: str, exit_price: float,
                    exit_price_eur: float = None, exit_signal_id: int = None,
                    exit_reason: str = None, bonus_parts: float = None):
        """Close a trade and compute PnL."""
        if not self._connected:
            return
        try:
            # Fetch the trade to compute PnL
            if self.client:
                result = self.client.table("trades").select("*").eq("id", trade_id).execute()
                trade = result.data[0] if result.data else None
            else:
                trades = self._rest_call("trades", params={"id": f"eq.{trade_id}"})
                trade = trades[0] if trades else None

            if not trade:
                print(f"⚠️  Trade #{trade_id} non trouvé")
                return

            entry_price = float(trade["entry_price"])
            shares = int(trade["shares"])
            side = trade["side"]

            # Compute PnL
            if side == "buy":
                pnl_usd = (exit_price - entry_price) * shares
            else:  # sell (swing sell)
                pnl_usd = (entry_price - exit_price) * shares

            pnl_pct = ((exit_price / entry_price) - 1) * 100 if side == "buy" else ((entry_price / exit_price) - 1) * 100

            entry_date = trade["entry_date"]
            hold_days = (datetime.strptime(exit_date, "%Y-%m-%d") - datetime.strptime(entry_date, "%Y-%m-%d")).days

            # Compute EUR PnL if we have rates
            pnl_eur = None
            if exit_price_eur and trade.get("entry_price_eur"):
                entry_eur = float(trade["entry_price_eur"])
                if side == "buy":
                    pnl_eur = (exit_price_eur - entry_eur) * shares
                else:
                    pnl_eur = (entry_eur - exit_price_eur) * shares

            update_data = {
                "exit_date": exit_date,
                "exit_price": exit_price,
                "exit_price_eur": exit_price_eur,
                "exit_signal_id": exit_signal_id,
                "exit_reason": exit_reason,
                "pnl_usd": round(pnl_usd, 2),
                "pnl_eur": round(pnl_eur, 2) if pnl_eur else None,
                "pnl_pct": round(pnl_pct, 3),
                "hold_days": hold_days,
                "bonus_parts": bonus_parts,
                "status": "closed",
                "updated_at": datetime.now(timezone.utc).isoformat(),
            }

            if self.client:
                self.client.table("trades").update(update_data).eq("id", trade_id).execute()
            else:
                headers = {
                    "apikey": self.key,
                    "Authorization": f"Bearer {self.key}",
                    "Content-Type": "application/json",
                    "Prefer": "return=representation",
                }
                _requests.patch(
                    f"{self.url}/rest/v1/trades?id=eq.{trade_id}",
                    headers=headers, json=update_data, timeout=15
                )

            print(f"✅ Trade #{trade_id} fermé : PnL ${pnl_usd:+.2f} ({pnl_pct:+.2f}%) en {hold_days}j")
            return update_data

        except Exception as e:
            print(f"⚠️  DB close_trade error: {e}")

    # ─── Leçons ────────────────────────────────────────────
    def log_lesson(self, trade_id: int, outcome: str,
                   expected_pnl_pct: float = None,
                   actual_pnl_pct: float = None,
                   market_regime: str = None,
                   vix_at_entry: float = None,
                   qqq_change_pct: float = None,
                   volume_ratio: float = None,
                   lesson_text: str = None,
                   param_adjustment: str = None,
                   should_adjust: bool = False):
        """Log a lesson from a closed trade."""
        if not self._connected:
            return
        try:
            data = {
                "trade_id": trade_id,
                "outcome": outcome,
                "expected_pnl_pct": expected_pnl_pct,
                "actual_pnl_pct": actual_pnl_pct,
                "deviation_pct": round(actual_pnl_pct - expected_pnl_pct, 3) if expected_pnl_pct and actual_pnl_pct else None,
                "expected_hold_days": None,  # from backtest avg
                "actual_hold_days": None,
                "market_regime": market_regime,
                "vix_at_entry": vix_at_entry,
                "qqq_change_pct": qqq_change_pct,
                "volume_ratio": volume_ratio,
                "lesson_text": lesson_text,
                "param_adjustment": param_adjustment,
                "should_adjust": should_adjust,
            }
            self._insert("trade_lessons", data)
            print(f"📚 Leçon enregistrée pour trade #{trade_id}: {outcome}")
        except Exception as e:
            print(f"⚠️  DB log_lesson error: {e}")

    # ─── Pipeline Runs ─────────────────────────────────────
    def start_pipeline_run(self, tickers: list = None,
                           data_source: str = "yfinance") -> str:
        """Start a new pipeline run. Returns run_id."""
        run_id = datetime.now(timezone.utc).strftime("%Y%m%d_%H%M%S_") + uuid.uuid4().hex[:6]
        if not self._connected:
            return run_id
        try:
            self._insert("pipeline_runs", {
                "id": run_id,
                "tickers_processed": tickers or ["RKLB"],
                "data_source": data_source,
                "status": "running",
            })
        except Exception as e:
            print(f"⚠️  DB start_pipeline_run error: {e}")
        return run_id

    def end_pipeline_run(self, run_id: str, status: str = "success",
                         signals_generated: int = 0, alerts_sent: int = 0,
                         error_message: str = None, duration: float = None):
        """End a pipeline run."""
        if not self._connected:
            return
        try:
            update_data = {
                "finished_at": datetime.now(timezone.utc).isoformat(),
                "status": status,
                "signals_generated": signals_generated,
                "alerts_sent": alerts_sent,
                "error_message": error_message,
                "duration_seconds": round(duration, 2) if duration else None,
            }
            if self.client:
                self.client.table("pipeline_runs").update(update_data).eq("id", run_id).execute()
            else:
                headers = {
                    "apikey": self.key,
                    "Authorization": f"Bearer {self.key}",
                    "Content-Type": "application/json",
                }
                _requests.patch(
                    f"{self.url}/rest/v1/pipeline_runs?id=eq.{run_id}",
                    headers=headers, json=update_data, timeout=15
                )
        except Exception as e:
            print(f"⚠️  DB end_pipeline_run error: {e}")

    # ─── FX Rates ──────────────────────────────────────────
    def upsert_fx_rate(self, pair: str, date: str, rate: float,
                       source: str = "yfinance"):
        """Store a FX rate."""
        if not self._connected:
            return
        try:
            self._upsert("fx_rates", {
                "pair": pair, "date": date, "rate": rate, "source": source,
            })
        except Exception as e:
            print(f"⚠️  DB upsert_fx_rate error: {e}")

    # ─── Queries d'analyse ─────────────────────────────────
    def get_strategy_performance(self):
        """Get strategy performance summary."""
        if not self._connected:
            return []
        try:
            if self.client:
                return self.client.rpc("", {}).execute().data  # Use the view
            else:
                return self._rest_call("strategy_performance")
        except Exception:
            return []

    def get_recent_signals(self, ticker: str = "RKLB", days: int = 30,
                           min_strength: int = 0):
        """Get recent signals."""
        if not self._connected:
            return []
        try:
            if self.client:
                query = (self.client.table("signals")
                         .select("*")
                         .eq("ticker", ticker)
                         .gte("strength", min_strength)
                         .order("timestamp", desc=True)
                         .limit(100))
                return query.execute().data
            else:
                params = {
                    "ticker": f"eq.{ticker}",
                    "strength": f"gte.{min_strength}",
                    "order": "timestamp.desc",
                    "limit": "100",
                }
                return self._rest_call("signals", params=params)
        except Exception:
            return []

    def get_open_trades(self, ticker: str = None):
        """Get all open trades."""
        if not self._connected:
            return []
        try:
            if self.client:
                query = self.client.table("trades").select("*").eq("status", "open")
                if ticker:
                    query = query.eq("ticker", ticker)
                return query.execute().data
            else:
                params = {"status": "eq.open"}
                if ticker:
                    params["ticker"] = f"eq.{ticker}"
                return self._rest_call("trades", params=params)
        except Exception:
            return []

    def get_trade_history(self, ticker: str = None, limit: int = 50):
        """Get trade history."""
        if not self._connected:
            return []
        try:
            if self.client:
                query = (self.client.table("trades")
                         .select("*")
                         .order("entry_date", desc=True)
                         .limit(limit))
                if ticker:
                    query = query.eq("ticker", ticker)
                return query.execute().data
            else:
                params = {"order": "entry_date.desc", "limit": str(limit)}
                if ticker:
                    params["ticker"] = f"eq.{ticker}"
                return self._rest_call("trades", params=params)
        except Exception:
            return []

    def get_lessons(self, strategy: str = None, limit: int = 20):
        """Get recent lessons."""
        if not self._connected:
            return []
        try:
            if self.client:
                query = (self.client.table("trade_lessons")
                         .select("*, trades(*)")
                         .order("created_at", desc=True)
                         .limit(limit))
                return query.execute().data
            else:
                params = {"order": "created_at.desc", "limit": str(limit)}
                return self._rest_call("trade_lessons", params=params)
        except Exception:
            return []


# ─── Convenience: standalone usage ─────────────────────────
if __name__ == "__main__":
    db = TradingDB()
    if db.is_connected:
        print("🗄️  Base de données connectée")
        print(f"   URL: {db.url[:40]}...")
    else:
        print("❌ Non connecté — vérifier SUPABASE_URL et SUPABASE_KEY")
