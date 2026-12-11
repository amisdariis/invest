"""
Mean Reversion Swing Strategy
==============================
Exploite les excès statistiques de prix pour jouer le retour à la moyenne.

Logique :
  1. Bollinger Bands (20, 2σ) définissent les bandes de volatilité
  2. RSI(14) confirme les conditions oversold / overbought
  3. %B (position dans les Bandes) mesure l'extrême
  4. Keltner Channel squeeze détecte les compressions de volatilité
  5. Volume spike confirme le climax de vente/achat

Entrées :
  LONG  — Close sous BB lower OU %B < 0.05, RSI < 35, volume spike optionnel
  SHORT — Close au-dessus BB upper OU %B > 0.95, RSI > 65, volume spike optionnel

Sorties :
  - Target : retour à la SMA20 (mean) ou bande opposée (agressif)
  - Stop loss : au-delà de l'extrême récent + buffer
  - Max hold : configurable (défaut 15 bars)
  - Trailing stop optionnel après 50% du target atteint

Swing-Optimisé :
  - Paramètres adaptés pour des swings de 3-15 jours
  - Filtres de tendance pour éviter les mean-reversion contre-tendance
  - Score de conviction basé sur la confluence des signaux

Usage :
    python mean_reversion_strategy.py --ticker RKLB --csv rklb_data.csv
    python mean_reversion_strategy.py --ticker RKLB --period 6mo --interval 1d
    python mean_reversion_strategy.py --ticker RKLB --csv data.csv --mode aggressive
"""

import numpy as np
import pandas as pd
import matplotlib
matplotlib.use("Agg")
import matplotlib.pyplot as plt
import matplotlib.dates as mdates
from dataclasses import dataclass, field
from typing import Optional
from datetime import datetime
import argparse
import sys


# ───────────────────────────────────────────────────────────────
# 1. DATA
# ───────────────────────────────────────────────────────────────

def fetch_data(ticker: str, period: str = "6mo", interval: str = "1d",
               csv_path: Optional[str] = None) -> pd.DataFrame:
    if csv_path:
        df = pd.read_csv(csv_path, parse_dates=["Date"], index_col="Date")
        col_map = {c: c.strip().title() for c in df.columns}
        df.rename(columns=col_map, inplace=True)
        required = {"Open", "High", "Low", "Close", "Volume"}
        if not required.issubset(set(df.columns)):
            raise ValueError(f"CSV must have columns: {required}. Found: {set(df.columns)}")
        df.sort_index(inplace=True)
        return df
    try:
        import yfinance as yf
        df = yf.download(ticker, period=period, interval=interval, progress=False)
        if df.empty:
            raise ValueError(f"No data returned for {ticker}")
        if isinstance(df.columns, pd.MultiIndex):
            df.columns = df.columns.get_level_values(0)
        df.index = pd.to_datetime(df.index)
        return df
    except ImportError:
        print("yfinance not installed. Install with: pip install yfinance")
        sys.exit(1)


# ───────────────────────────────────────────────────────────────
# 2. INDICATORS
# ───────────────────────────────────────────────────────────────

def compute_indicators(df: pd.DataFrame, bb_period: int = 20, bb_std: float = 2.0,
                       rsi_period: int = 14, kc_period: int = 20,
                       kc_mult: float = 1.5, vol_lookback: int = 20) -> pd.DataFrame:
    """Compute all mean-reversion indicators."""
    df = df.copy()
    c = df["Close"]
    h = df["High"]
    l = df["Low"]

    # --- Bollinger Bands ---
    df["SMA20"] = c.rolling(bb_period).mean()
    df["BB_std"] = c.rolling(bb_period).std()
    df["BB_upper"] = df["SMA20"] + bb_std * df["BB_std"]
    df["BB_lower"] = df["SMA20"] - bb_std * df["BB_std"]
    df["BB_width"] = (df["BB_upper"] - df["BB_lower"]) / df["SMA20"] * 100
    df["BB_pctB"] = (c - df["BB_lower"]) / (df["BB_upper"] - df["BB_lower"])

    # --- RSI ---
    delta = c.diff()
    gain = delta.where(delta > 0, 0.0)
    loss = (-delta).where(delta < 0, 0.0)
    avg_gain = gain.ewm(span=rsi_period, adjust=False).mean()
    avg_loss = loss.ewm(span=rsi_period, adjust=False).mean()
    rs = avg_gain / (avg_loss + 1e-10)
    df["RSI"] = 100 - (100 / (1 + rs))

    # --- Keltner Channels (for squeeze detection) ---
    tr = pd.concat([
        h - l,
        (h - c.shift(1)).abs(),
        (l - c.shift(1)).abs()
    ], axis=1).max(axis=1)
    df["ATR"] = tr.rolling(kc_period).mean()
    ema_kc = c.ewm(span=kc_period, adjust=False).mean()
    df["KC_upper"] = ema_kc + kc_mult * df["ATR"]
    df["KC_lower"] = ema_kc - kc_mult * df["ATR"]
    df["squeeze"] = (df["BB_lower"] > df["KC_lower"]) & (df["BB_upper"] < df["KC_upper"])

    # --- Volume spike ---
    df["vol_sma"] = df["Volume"].rolling(vol_lookback).mean()
    df["vol_ratio"] = df["Volume"] / (df["vol_sma"] + 1)

    # --- Z-Score of price vs SMA20 ---
    df["z_score"] = (c - df["SMA20"]) / (df["BB_std"] + 1e-10)

    # --- ADX (regime filter — mean reversion only works in ranging markets) ---
    adx_period = 14
    plus_dm = h.diff()
    minus_dm = -l.diff()
    plus_dm = plus_dm.where((plus_dm > minus_dm) & (plus_dm > 0), 0.0)
    minus_dm = minus_dm.where((minus_dm > plus_dm) & (minus_dm > 0), 0.0)
    smoothed_plus_dm = plus_dm.ewm(span=adx_period, adjust=False).mean()
    smoothed_minus_dm = minus_dm.ewm(span=adx_period, adjust=False).mean()
    smoothed_tr = tr.ewm(span=adx_period, adjust=False).mean()
    di_plus = 100 * smoothed_plus_dm / (smoothed_tr + 1e-10)
    di_minus = 100 * smoothed_minus_dm / (smoothed_tr + 1e-10)
    dx = 100 * (di_plus - di_minus).abs() / (di_plus + di_minus + 1e-10)
    df["ADX"] = dx.ewm(span=adx_period, adjust=False).mean()

    # --- Rate of Change (momentum filter) ---
    df["ROC_10"] = c.pct_change(10) * 100

    # --- Stochastic RSI ---
    rsi = df["RSI"]
    rsi_min = rsi.rolling(14).min()
    rsi_max = rsi.rolling(14).max()
    df["StochRSI"] = (rsi - rsi_min) / (rsi_max - rsi_min + 1e-10)

    return df


# ───────────────────────────────────────────────────────────────
# 3. SIGNAL DETECTION
# ───────────────────────────────────────────────────────────────

@dataclass
class MRSignal:
    """Mean-reversion trade signal."""
    idx: int
    date: object
    entry_price: float
    direction: str          # "long" or "short"
    stop_loss: float
    target_mean: float      # SMA20 target
    target_band: float      # opposite band target
    conviction: int         # 1-5 score
    triggers: list = field(default_factory=list)
    exit_idx: Optional[int] = None
    exit_price: Optional[float] = None
    exit_reason: str = ""
    pnl_pct: float = 0.0


def detect_signals(df: pd.DataFrame, mode: str = "standard",
                   rsi_oversold: float = 30, rsi_overbought: float = 70,
                   pctb_low: float = 0.05, pctb_high: float = 0.95,
                   z_threshold: float = 2.0, min_conviction: int = 2,
                   cooldown: int = 3, adx_max: float = 30.0) -> list[MRSignal]:
    """
    Scan for mean-reversion entry signals.

    Modes:
      standard  — requires RSI + %B confluence (conservative)
      aggressive — any single extreme triggers (more trades, lower quality)
    """
    signals = []
    last_signal_idx = -cooldown - 1
    n = len(df)

    for i in range(25, n):  # Need warmup for indicators
        if i - last_signal_idx < cooldown:
            continue

        row = df.iloc[i]
        prev = df.iloc[i - 1]

        # Skip if squeeze active (volatility too compressed)
        if row.get("squeeze", False):
            continue

        # Skip NaN indicators
        if pd.isna(row["RSI"]) or pd.isna(row["BB_pctB"]) or pd.isna(row["SMA20"]):
            continue

        # ── REGIME FILTER: only trade in ranging markets (ADX < threshold) ──
        # Mean reversion fails in strong trends — this is the #1 failure mode
        adx = row.get("ADX", None)
        if adx is not None and not pd.isna(adx) and adx > adx_max:
            continue

        close = row["Close"]
        rsi = row["RSI"]
        pctb = row["BB_pctB"]
        z = row.get("z_score", 0)
        vol_r = row.get("vol_ratio", 1)
        stoch_rsi = row.get("StochRSI", 0.5)
        atr = row.get("ATR", close * 0.03)

        # ── LONG signals (oversold → mean reversion up) ──
        long_triggers = []
        conviction = 0

        if pctb < pctb_low:
            long_triggers.append(f"%B={pctb:.3f} < {pctb_low}")
            conviction += 1
        if rsi < rsi_oversold:
            long_triggers.append(f"RSI={rsi:.1f} < {rsi_oversold}")
            conviction += 1
        if z < -z_threshold:
            long_triggers.append(f"Z-Score={z:.2f} < -{z_threshold}")
            conviction += 1
        if vol_r > 1.5:
            long_triggers.append(f"Vol spike ×{vol_r:.1f}")
            conviction += 1
        if stoch_rsi < 0.1:
            long_triggers.append(f"StochRSI={stoch_rsi:.2f}")
            conviction += 1

        # Reversal candle confirmation (close > open after drop)
        if close > row["Open"] and prev["Close"] < prev["Open"]:
            long_triggers.append("Bullish reversal candle")
            conviction += 1

        min_req = min_conviction if mode == "standard" else 1
        if conviction >= min_req and long_triggers:
            stop = min(row["Low"], df["Low"].iloc[max(0, i-3):i+1].min()) - atr * 0.5
            signals.append(MRSignal(
                idx=i, date=df.index[i],
                entry_price=close, direction="long",
                stop_loss=stop,
                target_mean=row["SMA20"],
                target_band=row["BB_upper"],
                conviction=min(conviction, 5),
                triggers=long_triggers,
            ))
            last_signal_idx = i
            continue

        # ── SHORT signals (overbought → mean reversion down) ──
        short_triggers = []
        conviction = 0

        if pctb > pctb_high:
            short_triggers.append(f"%B={pctb:.3f} > {pctb_high}")
            conviction += 1
        if rsi > rsi_overbought:
            short_triggers.append(f"RSI={rsi:.1f} > {rsi_overbought}")
            conviction += 1
        if z > z_threshold:
            short_triggers.append(f"Z-Score={z:.2f} > +{z_threshold}")
            conviction += 1
        if vol_r > 1.5:
            short_triggers.append(f"Vol spike ×{vol_r:.1f}")
            conviction += 1
        if stoch_rsi > 0.9:
            short_triggers.append(f"StochRSI={stoch_rsi:.2f}")
            conviction += 1

        # Bearish reversal candle
        if close < row["Open"] and prev["Close"] > prev["Open"]:
            short_triggers.append("Bearish reversal candle")
            conviction += 1

        if conviction >= min_req and short_triggers:
            stop = max(row["High"], df["High"].iloc[max(0, i-3):i+1].max()) + atr * 0.5
            signals.append(MRSignal(
                idx=i, date=df.index[i],
                entry_price=close, direction="short",
                stop_loss=stop,
                target_mean=row["SMA20"],
                target_band=row["BB_lower"],
                conviction=min(conviction, 5),
                triggers=short_triggers,
            ))
            last_signal_idx = i

    return signals


# ───────────────────────────────────────────────────────────────
# 4. EXIT MANAGEMENT
# ───────────────────────────────────────────────────────────────

def manage_exits(df: pd.DataFrame, signals: list[MRSignal],
                 target_mode: str = "mean", max_hold: int = 15,
                 trail_after_pct: float = 50, trail_pct: float = 1.5) -> list[MRSignal]:
    """
    Exit logic with trailing stop.

    target_mode:
      "mean" — exit at SMA20 (conservative, higher win rate)
      "band" — exit at opposite Bollinger Band (aggressive, higher R:R)
      "hybrid" — exit 50% at mean, 50% at band
    """
    closes = df["Close"].values
    highs = df["High"].values
    lows = df["Low"].values
    n = len(df)

    for sig in signals:
        target = sig.target_mean if target_mode == "mean" else sig.target_band
        trail_activated = False
        trail_stop = sig.stop_loss
        best_price = sig.entry_price

        for i in range(sig.idx + 1, min(sig.idx + max_hold + 1, n)):
            # Update best price for trailing
            if sig.direction == "long":
                if highs[i] > best_price:
                    best_price = highs[i]
                # Check if trailing should activate
                move_pct = (best_price - sig.entry_price) / sig.entry_price * 100
                target_move = abs(target - sig.entry_price) / sig.entry_price * 100
                if move_pct > target_move * trail_after_pct / 100:
                    trail_activated = True
                    trail_stop = max(trail_stop, best_price * (1 - trail_pct / 100))

                # Stop loss
                if lows[i] <= (trail_stop if trail_activated else sig.stop_loss):
                    sig.exit_idx = i
                    sig.exit_price = trail_stop if trail_activated else sig.stop_loss
                    sig.exit_reason = "trail_stop" if trail_activated else "stop_loss"
                    break
                # Target
                if highs[i] >= target:
                    sig.exit_idx = i
                    sig.exit_price = target
                    sig.exit_reason = "target_mean" if target_mode == "mean" else "target_band"
                    break

            else:  # short
                if lows[i] < best_price:
                    best_price = lows[i]
                move_pct = (sig.entry_price - best_price) / sig.entry_price * 100
                target_move = abs(sig.entry_price - target) / sig.entry_price * 100
                if move_pct > target_move * trail_after_pct / 100:
                    trail_activated = True
                    trail_stop = min(trail_stop, best_price * (1 + trail_pct / 100))

                if highs[i] >= (trail_stop if trail_activated else sig.stop_loss):
                    sig.exit_idx = i
                    sig.exit_price = trail_stop if trail_activated else sig.stop_loss
                    sig.exit_reason = "trail_stop" if trail_activated else "stop_loss"
                    break
                if lows[i] <= target:
                    sig.exit_idx = i
                    sig.exit_price = target
                    sig.exit_reason = "target_mean" if target_mode == "mean" else "target_band"
                    break
        else:
            # Max hold exit
            exit_i = min(sig.idx + max_hold, n - 1)
            sig.exit_idx = exit_i
            sig.exit_price = closes[exit_i]
            sig.exit_reason = "max_hold"

        if sig.exit_price is not None:
            if sig.direction == "long":
                sig.pnl_pct = (sig.exit_price - sig.entry_price) / sig.entry_price * 100
            else:
                sig.pnl_pct = (sig.entry_price - sig.exit_price) / sig.entry_price * 100

    return signals


# ───────────────────────────────────────────────────────────────
# 5. BACKTEST
# ───────────────────────────────────────────────────────────────

@dataclass
class BacktestResult:
    signals: list
    total_trades: int = 0
    winners: int = 0
    losers: int = 0
    win_rate: float = 0.0
    avg_win_pct: float = 0.0
    avg_loss_pct: float = 0.0
    total_return_pct: float = 0.0
    max_drawdown_pct: float = 0.0
    profit_factor: float = 0.0
    expectancy: float = 0.0
    avg_conviction: float = 0.0
    avg_hold_days: float = 0.0


def run_backtest(df: pd.DataFrame, signals: list[MRSignal],
                 capital: float = 100_000, risk_pct: float = 1.0) -> BacktestResult:
    result = BacktestResult(signals=signals)
    result.total_trades = len(signals)
    if not signals:
        return result

    wins = [s for s in signals if s.pnl_pct > 0]
    losses = [s for s in signals if s.pnl_pct <= 0]
    result.winners = len(wins)
    result.losers = len(losses)
    result.win_rate = len(wins) / len(signals) * 100
    result.avg_win_pct = np.mean([s.pnl_pct for s in wins]) if wins else 0
    result.avg_loss_pct = np.mean([s.pnl_pct for s in losses]) if losses else 0
    result.avg_conviction = np.mean([s.conviction for s in signals])

    hold_days = [s.exit_idx - s.idx for s in signals if s.exit_idx is not None]
    result.avg_hold_days = np.mean(hold_days) if hold_days else 0

    # Equity simulation
    equity = capital
    equity_curve = [capital]
    for sig in sorted(signals, key=lambda s: s.idx):
        risk_amount = equity * risk_pct / 100
        risk_per_share = abs(sig.entry_price - sig.stop_loss)
        if risk_per_share == 0:
            continue
        shares = int(risk_amount / risk_per_share)
        if shares == 0:
            continue
        if sig.direction == "long":
            trade_pnl = (sig.exit_price - sig.entry_price) * shares
        else:
            trade_pnl = (sig.entry_price - sig.exit_price) * shares
        equity += trade_pnl
        equity_curve.append(equity)

    result.total_return_pct = (equity - capital) / capital * 100
    peaks = np.maximum.accumulate(equity_curve)
    drawdowns = (np.array(equity_curve) - peaks) / peaks * 100
    result.max_drawdown_pct = abs(min(drawdowns))

    gross_wins = sum(s.pnl_pct for s in wins) if wins else 0
    gross_losses = abs(sum(s.pnl_pct for s in losses)) if losses else 0.001
    result.profit_factor = gross_wins / gross_losses
    result.expectancy = (result.win_rate / 100 * result.avg_win_pct +
                         (1 - result.win_rate / 100) * result.avg_loss_pct)

    return result


# ───────────────────────────────────────────────────────────────
# 6. VISUALIZATION
# ───────────────────────────────────────────────────────────────

def plot_strategy(df: pd.DataFrame, signals: list[MRSignal], ticker: str = ""):
    fig, axes = plt.subplots(3, 1, figsize=(16, 12), height_ratios=[4, 1.2, 1],
                              sharex=True, gridspec_kw={"hspace": 0.08})
    ax1, ax2, ax3 = axes
    dates = df.index
    c = df["Close"].values

    # ── Price + Bollinger Bands ──
    ax1.plot(dates, c, color="#aab", linewidth=1.2, zorder=3, label="Close")
    ax1.plot(dates, df["SMA20"], color="#5b8def", linewidth=1.5, alpha=0.8, label="SMA20 (Mean)")
    ax1.plot(dates, df["BB_upper"], color="#e74c3c", linewidth=1, alpha=0.5, linestyle="--", label="BB Upper (2σ)")
    ax1.plot(dates, df["BB_lower"], color="#2ecc71", linewidth=1, alpha=0.5, linestyle="--", label="BB Lower (2σ)")
    ax1.fill_between(dates, df["BB_lower"], df["BB_upper"], alpha=0.04, color="#5b8def")

    # Keltner channels
    if "KC_upper" in df.columns:
        ax1.plot(dates, df["KC_upper"], color="#fbbf24", linewidth=0.6, alpha=0.3, linestyle=":")
        ax1.plot(dates, df["KC_lower"], color="#fbbf24", linewidth=0.6, alpha=0.3, linestyle=":")

    # Squeeze zones
    if "squeeze" in df.columns:
        sq = df["squeeze"].values
        for i in range(len(sq)):
            if sq[i]:
                ax1.axvspan(dates[max(0, i-1)], dates[min(i+1, len(dates)-1)],
                            alpha=0.08, color="#fbbf24", zorder=0)

    # Signals
    for sig in signals:
        marker = "^" if sig.direction == "long" else "v"
        mcolor = "#2ecc71" if sig.direction == "long" else "#e74c3c"
        size = 100 + sig.conviction * 30

        ax1.scatter(dates[sig.idx], sig.entry_price, marker=marker,
                   color=mcolor, s=size, zorder=10, edgecolors="black", linewidths=1.2)

        # Conviction label
        ax1.annotate(f"C{sig.conviction}", xy=(dates[sig.idx], sig.entry_price),
                     xytext=(5, 10 if sig.direction == "long" else -15),
                     textcoords="offset points", fontsize=7, fontweight="bold",
                     color=mcolor)

        if sig.exit_idx is not None:
            exit_color = "#2ecc71" if sig.pnl_pct > 0 else "#e74c3c"
            ax1.scatter(dates[sig.exit_idx], sig.exit_price, marker="x",
                       color=exit_color, s=100, zorder=10, linewidths=2)
            ax1.annotate(f"{sig.pnl_pct:+.1f}%",
                         xy=(dates[(sig.idx + sig.exit_idx) // 2],
                             (sig.entry_price + sig.exit_price) / 2),
                         fontsize=8, fontweight="bold", color=exit_color,
                         ha="center")

        # Stop loss line
        end_i = min(sig.exit_idx or sig.idx + 10, len(dates) - 1)
        ax1.hlines(sig.stop_loss, dates[sig.idx], dates[end_i],
                  colors="orange", linestyles=":", linewidths=0.8, alpha=0.5)

    ax1.set_title(f"Mean Reversion Strategy — {ticker}", fontsize=14, fontweight="bold", pad=10)
    ax1.set_ylabel("Price ($)")
    ax1.legend(loc="upper left", fontsize=8, ncol=2)
    ax1.grid(True, alpha=0.12)

    # ── RSI ──
    ax2.plot(dates, df["RSI"], color="#a78bfa", linewidth=1.2)
    ax2.axhline(70, color="#e74c3c", linewidth=0.8, linestyle="--", alpha=0.5)
    ax2.axhline(30, color="#2ecc71", linewidth=0.8, linestyle="--", alpha=0.5)
    ax2.axhline(50, color="#888", linewidth=0.5, linestyle=":", alpha=0.3)
    ax2.fill_between(dates, 70, df["RSI"].values, where=df["RSI"].values > 70,
                     alpha=0.2, color="#e74c3c")
    ax2.fill_between(dates, 30, df["RSI"].values, where=df["RSI"].values < 30,
                     alpha=0.2, color="#2ecc71")
    ax2.set_ylabel("RSI(14)")
    ax2.set_ylim(10, 90)
    ax2.grid(True, alpha=0.12)

    # ── %B ──
    ax3.plot(dates, df["BB_pctB"], color="#22d3ee", linewidth=1.2)
    ax3.axhline(1, color="#e74c3c", linewidth=0.8, linestyle="--", alpha=0.5)
    ax3.axhline(0, color="#2ecc71", linewidth=0.8, linestyle="--", alpha=0.5)
    ax3.axhline(0.5, color="#888", linewidth=0.5, linestyle=":", alpha=0.3)
    ax3.fill_between(dates, 1, df["BB_pctB"].values,
                     where=df["BB_pctB"].values > 0.95, alpha=0.2, color="#e74c3c")
    ax3.fill_between(dates, 0, df["BB_pctB"].values,
                     where=df["BB_pctB"].values < 0.05, alpha=0.2, color="#2ecc71")
    ax3.set_ylabel("%B")
    ax3.set_ylim(-0.3, 1.3)
    ax3.grid(True, alpha=0.12)

    ax3.xaxis.set_major_formatter(mdates.DateFormatter("%b %d"))
    ax3.xaxis.set_major_locator(mdates.WeekdayLocator(interval=2))
    plt.xticks(rotation=45)
    plt.tight_layout()

    fname = f"mean_reversion_{ticker}_{datetime.now().strftime('%Y%m%d_%H%M%S')}.png"
    plt.savefig(fname, dpi=150, bbox_inches="tight")
    print(f"\n📊 Chart saved: {fname}")
    return fname


# ───────────────────────────────────────────────────────────────
# 7. REPORT
# ───────────────────────────────────────────────────────────────

def print_report(result: BacktestResult, ticker: str, capital: float,
                 risk_pct: float, mode: str, target_mode: str):
    print("\n" + "=" * 70)
    print(f"  MEAN REVERSION STRATEGY — BACKTEST REPORT")
    print(f"  Ticker: {ticker}  |  Mode: {mode}  |  Target: {target_mode}")
    print(f"  Capital: ${capital:,.0f}  |  Risk: {risk_pct}%/trade")
    print("=" * 70)

    r = result
    print(f"\n  Total Trades:     {r.total_trades}")
    print(f"  Winners:          {r.winners}  ({r.win_rate:.1f}%)")
    print(f"  Losers:           {r.losers}")
    print(f"  Avg Win:          +{r.avg_win_pct:.2f}%")
    print(f"  Avg Loss:         {r.avg_loss_pct:.2f}%")
    print(f"  Profit Factor:    {r.profit_factor:.2f}")
    print(f"  Expectancy:       {r.expectancy:.2f}%")
    print(f"  Avg Conviction:   {r.avg_conviction:.1f}/5")
    print(f"  Avg Hold:         {r.avg_hold_days:.1f} days")
    print(f"\n  Total Return:     {r.total_return_pct:+.2f}%")
    print(f"  Max Drawdown:     {r.max_drawdown_pct:.2f}%")

    if r.signals:
        print(f"\n  {'─' * 66}")
        print(f"  {'#':>3}  {'Dir':>5}  {'Entry':>8}  {'Exit':>8}  {'SL':>8}  {'P&L%':>7}  {'C':>2}  {'Reason'}")
        print(f"  {'─' * 66}")
        for i, s in enumerate(r.signals, 1):
            arrow = "▲" if s.direction == "long" else "▼"
            ex = f"${s.exit_price:>7.2f}" if s.exit_price else "   open"
            pnl = f"{s.pnl_pct:>+6.2f}%" if s.exit_price else "    —"
            print(f"  {i:>3}  {arrow} {s.direction:>4}  ${s.entry_price:>7.2f}  "
                  f"{ex}  ${s.stop_loss:>7.2f}  {pnl}  {s.conviction}  {s.exit_reason}")
            if len(s.triggers) > 0:
                print(f"       Triggers: {' · '.join(s.triggers[:3])}")

    print("\n" + "=" * 70)
    print("  ⚠️  Backtests don't guarantee future results.")
    print("  Mean reversion works best in ranging markets, poorly in strong trends.")
    print("=" * 70 + "\n")


# ───────────────────────────────────────────────────────────────
# 8. CURRENT SIGNAL SCANNER
# ───────────────────────────────────────────────────────────────

def scan_current(df: pd.DataFrame) -> dict:
    """Check if current bar has a mean-reversion setup forming."""
    last = df.iloc[-1]
    prev = df.iloc[-2] if len(df) > 1 else last

    result = {
        "date": df.index[-1],
        "close": last["Close"],
        "rsi": last.get("RSI", None),
        "pctb": last.get("BB_pctB", None),
        "z_score": last.get("z_score", None),
        "bb_width": last.get("BB_width", None),
        "squeeze": last.get("squeeze", False),
        "vol_ratio": last.get("vol_ratio", None),
        "sma20": last.get("SMA20", None),
        "bb_upper": last.get("BB_upper", None),
        "bb_lower": last.get("BB_lower", None),
        "setup": "none",
        "conviction": 0,
        "triggers": [],
    }

    if pd.isna(result["rsi"]) or pd.isna(result["pctb"]):
        return result

    # Check oversold
    conv = 0
    triggers = []
    if result["pctb"] < 0.1:
        conv += 1; triggers.append(f"%B={result['pctb']:.3f}")
    if result["rsi"] < 35:
        conv += 1; triggers.append(f"RSI={result['rsi']:.1f}")
    if result["z_score"] and result["z_score"] < -1.8:
        conv += 1; triggers.append(f"Z={result['z_score']:.2f}")
    if result["vol_ratio"] and result["vol_ratio"] > 1.5:
        conv += 1; triggers.append(f"Vol×{result['vol_ratio']:.1f}")

    if conv >= 2:
        result["setup"] = "LONG (oversold)"
        result["conviction"] = conv
        result["triggers"] = triggers
        return result

    # Check overbought
    conv = 0
    triggers = []
    if result["pctb"] > 0.9:
        conv += 1; triggers.append(f"%B={result['pctb']:.3f}")
    if result["rsi"] > 65:
        conv += 1; triggers.append(f"RSI={result['rsi']:.1f}")
    if result["z_score"] and result["z_score"] > 1.8:
        conv += 1; triggers.append(f"Z={result['z_score']:.2f}")
    if result["vol_ratio"] and result["vol_ratio"] > 1.5:
        conv += 1; triggers.append(f"Vol×{result['vol_ratio']:.1f}")

    if conv >= 2:
        result["setup"] = "SHORT (overbought)"
        result["conviction"] = conv
        result["triggers"] = triggers

    return result


# ───────────────────────────────────────────────────────────────
# 9. MAIN
# ───────────────────────────────────────────────────────────────

def run_strategy(ticker: str, period: str = "6mo", interval: str = "1d",
                 capital: float = 100_000, risk_pct: float = 1.0,
                 mode: str = "standard", target_mode: str = "mean",
                 max_hold: int = 15, plot: bool = True,
                 csv_path: Optional[str] = None) -> BacktestResult:
    src = f"CSV: {csv_path}" if csv_path else f"{period}, {interval}"
    print(f"\n🔄 Mean Reversion Strategy — {ticker} ({src})")
    df = fetch_data(ticker, period, interval, csv_path=csv_path)
    print(f"   {len(df)} bars: {df.index[0].date()} → {df.index[-1].date()}")

    print("📊 Computing indicators (BB, RSI, KC, Z-Score)...")
    df = compute_indicators(df)

    print(f"🔍 Scanning for signals (mode={mode})...")
    signals = detect_signals(df, mode=mode)
    print(f"   {len(signals)} signals found")

    print(f"🎯 Managing exits (target={target_mode}, max_hold={max_hold})...")
    signals = manage_exits(df, signals, target_mode=target_mode, max_hold=max_hold)

    print("📈 Running backtest...")
    result = run_backtest(df, signals, capital=capital, risk_pct=risk_pct)
    print_report(result, ticker, capital, risk_pct, mode, target_mode)

    # Current setup scan
    scan = scan_current(df)
    print(f"\n  🔎 Current Setup Scan ({scan['date'].date()}):")
    print(f"     Close: ${scan['close']:.2f}")
    print(f"     RSI: {scan['rsi']:.1f}  |  %B: {scan['pctb']:.3f}  |  Z: {scan['z_score']:.2f}")
    print(f"     BB: [{scan['bb_lower']:.2f} — {scan['sma20']:.2f} — {scan['bb_upper']:.2f}]")
    print(f"     Width: {scan['bb_width']:.1f}%  |  Squeeze: {scan['squeeze']}")
    print(f"     Setup: {scan['setup']}  (Conviction: {scan['conviction']}/5)")
    if scan["triggers"]:
        print(f"     Triggers: {' · '.join(scan['triggers'])}")

    if plot:
        try:
            plot_strategy(df, signals, ticker)
        except Exception as e:
            print(f"⚠️  Plot failed: {e}")

    return result


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description="Mean Reversion Swing Strategy")
    parser.add_argument("--ticker", type=str, default="RKLB")
    parser.add_argument("--period", type=str, default="6mo")
    parser.add_argument("--interval", type=str, default="1d")
    parser.add_argument("--capital", type=float, default=100_000)
    parser.add_argument("--risk", type=float, default=1.0)
    parser.add_argument("--mode", type=str, default="standard",
                        choices=["standard", "aggressive"])
    parser.add_argument("--target", type=str, default="mean",
                        choices=["mean", "band"])
    parser.add_argument("--max-hold", type=int, default=15)
    parser.add_argument("--csv", type=str, default=None)
    parser.add_argument("--no-plot", action="store_true")
    args = parser.parse_args()

    run_strategy(
        ticker=args.ticker, period=args.period, interval=args.interval,
        capital=args.capital, risk_pct=args.risk, mode=args.mode,
        target_mode=args.target, max_hold=args.max_hold,
        plot=not args.no_plot, csv_path=args.csv,
    )
