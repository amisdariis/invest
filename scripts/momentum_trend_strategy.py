"""
Momentum & Trend Continuation Swing Strategy
==============================================
Capture les tendances établies et ride le momentum.

Logique :
  1. EMA crossover (rapide 9 / lent 21) pour la direction
  2. ADX(14) > 25 confirme la force de la tendance
  3. Volume au-dessus de la moyenne confirme l'engagement
  4. MACD histogram pour le timing d'entrée
  5. Supertrend pour le trailing stop

Entrées :
  LONG  — EMA9 croise au-dessus EMA21 + ADX > 25 + volume spike + MACD positif
  SHORT — EMA9 croise en-dessous EMA21 + ADX > 25 + volume spike + MACD négatif

Sorties :
  - Trailing stop basé sur Supertrend ou ATR
  - Crossover inverse des EMA
  - ADX tombe sous 20 (tendance s'affaiblit)
  - Max hold configurable (défaut 25 bars)

Swing-Optimisé :
  - Paramètres adaptés pour des swings de 5-25 jours
  - Filtres de ranging market via ADX
  - Score de momentum basé sur la confluence des signaux

Usage :
    python momentum_trend_strategy.py --ticker RKLB --csv rklb_data.csv
    python momentum_trend_strategy.py --ticker RKLB --period 6mo --interval 1d
    python momentum_trend_strategy.py --ticker RKLB --csv data.csv --mode aggressive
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

def compute_indicators(df: pd.DataFrame, ema_fast: int = 9, ema_slow: int = 21,
                       adx_period: int = 14, macd_fast: int = 12, macd_slow: int = 26,
                       macd_signal: int = 9, supertrend_period: int = 10,
                       supertrend_mult: float = 3.0, vol_lookback: int = 20) -> pd.DataFrame:
    """Compute all momentum/trend indicators."""
    df = df.copy()
    c = df["Close"]
    h = df["High"]
    l = df["Low"]

    # --- EMA Crossover ---
    df["EMA_fast"] = c.ewm(span=ema_fast, adjust=False).mean()
    df["EMA_slow"] = c.ewm(span=ema_slow, adjust=False).mean()
    df["EMA_trend"] = c.ewm(span=50, adjust=False).mean()  # Long-term trend filter
    df["EMA_diff"] = df["EMA_fast"] - df["EMA_slow"]
    df["EMA_diff_prev"] = df["EMA_diff"].shift(1)

    # EMA crossover detection
    df["EMA_cross_up"] = (df["EMA_diff"] > 0) & (df["EMA_diff_prev"] <= 0)
    df["EMA_cross_down"] = (df["EMA_diff"] < 0) & (df["EMA_diff_prev"] >= 0)

    # --- ADX (Average Directional Index) ---
    tr = pd.concat([
        h - l,
        (h - c.shift(1)).abs(),
        (l - c.shift(1)).abs()
    ], axis=1).max(axis=1)
    df["ATR"] = tr.rolling(adx_period).mean()

    plus_dm = h.diff()
    minus_dm = -l.diff()
    plus_dm = plus_dm.where((plus_dm > minus_dm) & (plus_dm > 0), 0.0)
    minus_dm = minus_dm.where((minus_dm > plus_dm) & (minus_dm > 0), 0.0)

    smoothed_plus_dm = plus_dm.ewm(span=adx_period, adjust=False).mean()
    smoothed_minus_dm = minus_dm.ewm(span=adx_period, adjust=False).mean()
    smoothed_tr = tr.ewm(span=adx_period, adjust=False).mean()

    df["DI_plus"] = 100 * smoothed_plus_dm / (smoothed_tr + 1e-10)
    df["DI_minus"] = 100 * smoothed_minus_dm / (smoothed_tr + 1e-10)
    dx = 100 * (df["DI_plus"] - df["DI_minus"]).abs() / (df["DI_plus"] + df["DI_minus"] + 1e-10)
    df["ADX"] = dx.ewm(span=adx_period, adjust=False).mean()

    # --- MACD ---
    ema_macd_f = c.ewm(span=macd_fast, adjust=False).mean()
    ema_macd_s = c.ewm(span=macd_slow, adjust=False).mean()
    df["MACD"] = ema_macd_f - ema_macd_s
    df["MACD_signal"] = df["MACD"].ewm(span=macd_signal, adjust=False).mean()
    df["MACD_hist"] = df["MACD"] - df["MACD_signal"]
    df["MACD_hist_prev"] = df["MACD_hist"].shift(1)

    # --- RSI ---
    delta = c.diff()
    gain = delta.where(delta > 0, 0.0)
    loss = (-delta).where(delta < 0, 0.0)
    avg_gain = gain.ewm(span=14, adjust=False).mean()
    avg_loss = loss.ewm(span=14, adjust=False).mean()
    rs = avg_gain / (avg_loss + 1e-10)
    df["RSI"] = 100 - (100 / (1 + rs))

    # --- Supertrend ---
    hl2 = (h + l) / 2
    atr_st = tr.rolling(supertrend_period).mean()
    upper_band = hl2 + supertrend_mult * atr_st
    lower_band = hl2 - supertrend_mult * atr_st

    supertrend = pd.Series(np.nan, index=df.index)
    direction = pd.Series(1, index=df.index)  # 1 = up, -1 = down

    for i in range(supertrend_period, len(df)):
        if pd.isna(upper_band.iloc[i]) or pd.isna(lower_band.iloc[i]):
            continue

        # Adjust bands
        if i > supertrend_period:
            prev_lb = lower_band.iloc[i - 1] if not pd.isna(lower_band.iloc[i - 1]) else 0
            prev_ub = upper_band.iloc[i - 1] if not pd.isna(upper_band.iloc[i - 1]) else float('inf')

            if lower_band.iloc[i] > prev_lb or c.iloc[i - 1] < prev_lb:
                pass
            else:
                lower_band.iloc[i] = prev_lb

            if upper_band.iloc[i] < prev_ub or c.iloc[i - 1] > prev_ub:
                pass
            else:
                upper_band.iloc[i] = prev_ub

        # Direction logic
        if i > supertrend_period:
            prev_st = supertrend.iloc[i - 1]
            if not pd.isna(prev_st):
                if prev_st == upper_band.iloc[i - 1]:
                    direction.iloc[i] = -1 if c.iloc[i] > upper_band.iloc[i] else 1
                    if direction.iloc[i] == -1:
                        supertrend.iloc[i] = lower_band.iloc[i]
                    else:
                        supertrend.iloc[i] = upper_band.iloc[i]
                else:
                    direction.iloc[i] = 1 if c.iloc[i] < lower_band.iloc[i] else -1
                    if direction.iloc[i] == 1:
                        supertrend.iloc[i] = upper_band.iloc[i]
                    else:
                        supertrend.iloc[i] = lower_band.iloc[i]
            else:
                supertrend.iloc[i] = upper_band.iloc[i] if c.iloc[i] <= upper_band.iloc[i] else lower_band.iloc[i]
                direction.iloc[i] = 1 if supertrend.iloc[i] == upper_band.iloc[i] else -1
        else:
            supertrend.iloc[i] = upper_band.iloc[i] if c.iloc[i] <= upper_band.iloc[i] else lower_band.iloc[i]
            direction.iloc[i] = 1 if supertrend.iloc[i] == upper_band.iloc[i] else -1

    df["Supertrend"] = supertrend
    df["ST_direction"] = direction  # 1 = bearish (price below), -1 = bullish (price above)

    # --- Volume ---
    df["vol_sma"] = df["Volume"].rolling(vol_lookback).mean()
    df["vol_ratio"] = df["Volume"] / (df["vol_sma"] + 1)

    # --- Momentum (ROC) ---
    df["ROC_5"] = c.pct_change(5) * 100
    df["ROC_10"] = c.pct_change(10) * 100

    # --- Trend Strength composite ---
    df["trend_strength"] = (
        (df["ADX"] / 50).clip(0, 1) * 40 +
        (df["EMA_diff"].abs() / (df["ATR"] + 1e-10)).clip(0, 2) / 2 * 30 +
        (df["MACD_hist"].abs() / (df["ATR"] + 1e-10)).clip(0, 1) * 30
    )

    return df


# ───────────────────────────────────────────────────────────────
# 3. SIGNAL DETECTION
# ───────────────────────────────────────────────────────────────

@dataclass
class MTSignal:
    """Momentum & trend continuation trade signal."""
    idx: int
    date: object
    entry_price: float
    direction: str          # "long" or "short"
    stop_loss: float
    supertrend_stop: float
    momentum_score: int     # 1-5 score
    triggers: list = field(default_factory=list)
    exit_idx: Optional[int] = None
    exit_price: Optional[float] = None
    exit_reason: str = ""
    pnl_pct: float = 0.0


def detect_signals(df: pd.DataFrame, mode: str = "standard",
                   adx_threshold: float = 25, vol_threshold: float = 1.3,
                   adx_min_rising: bool = True, min_momentum: int = 2,
                   cooldown: int = 5) -> list[MTSignal]:
    """
    Scan for momentum/trend continuation entry signals.

    Modes:
      standard  — requires EMA cross + ADX + volume (conservative)
      aggressive — EMA cross + any one confirmation (more trades)
    """
    signals = []
    last_signal_idx = -cooldown - 1
    n = len(df)

    for i in range(30, n):  # Need warmup for all indicators
        if i - last_signal_idx < cooldown:
            continue

        row = df.iloc[i]
        prev = df.iloc[i - 1]

        # Skip NaN indicators
        if pd.isna(row["ADX"]) or pd.isna(row["EMA_fast"]) or pd.isna(row["Supertrend"]):
            continue

        close = row["Close"]
        adx = row["ADX"]
        di_plus = row["DI_plus"]
        di_minus = row["DI_minus"]
        macd_hist = row["MACD_hist"]
        macd_hist_prev = row.get("MACD_hist_prev", 0)
        vol_r = row.get("vol_ratio", 1)
        rsi = row.get("RSI", 50)
        atr = row.get("ATR", close * 0.03)
        st_dir = row.get("ST_direction", 0)
        roc_5 = row.get("ROC_5", 0)
        ema_trend = row.get("EMA_trend", close)
        ema_fast = row["EMA_fast"]
        ema_slow = row["EMA_slow"]

        min_req = min_momentum if mode == "standard" else 2

        # ── LONG signals (bullish momentum) ──
        # FILTERS: Price > EMA50 (trend) + RSI > 50 (momentum) + ADX > threshold
        long_ok = (close > ema_trend) and (rsi > 50) and (adx > adx_threshold)

        if long_ok:
            long_triggers = []
            momentum = 0

            # Primary: EMA crossover (today or within last 5 bars)
            if row["EMA_cross_up"]:
                long_triggers.append("EMA9 ↑ EMA21 crossover")
                momentum += 2
            else:
                # Check if crossover happened within last 5 bars (continuation entry)
                recent_cross = False
                for lookback in range(1, min(6, i + 1)):
                    if df.iloc[i - lookback].get("EMA_cross_up", False):
                        recent_cross = True
                        break
                if recent_cross and ema_fast > ema_slow:
                    long_triggers.append(f"EMA9 ↑ EMA21 crossover récent ({lookback}j)")
                    momentum += 1  # less weight than fresh crossover

            # ADX trend strength (already filtered > threshold, but score it)
            long_triggers.append(f"ADX={adx:.1f} > {adx_threshold}")
            momentum += 1
            if di_plus > di_minus:
                long_triggers.append(f"+DI={di_plus:.1f} > -DI={di_minus:.1f}")
                momentum += 1

            # Price above EMA50 trend filter
            long_triggers.append(f"Close > EMA50 (${ema_trend:.2f})")

            # MACD histogram momentum
            if macd_hist > 0 and macd_hist > macd_hist_prev:
                long_triggers.append("MACD histogram rising")
                momentum += 1

            # Volume confirmation
            if vol_r > vol_threshold:
                long_triggers.append(f"Vol spike ×{vol_r:.1f}")
                momentum += 1

            # Supertrend bullish
            if st_dir == -1:
                long_triggers.append("Supertrend bullish")
                momentum += 1

            # ROC positive
            if roc_5 > 3:
                long_triggers.append(f"ROC(5)={roc_5:.1f}%")
                momentum += 1

            # RSI confirmation
            long_triggers.append(f"RSI={rsi:.1f} > 50")

            # Must have EMA crossover (fresh or recent) as primary trigger
            has_primary = any("crossover" in t for t in long_triggers)
            if momentum >= min_req and has_primary:
                st_stop = row["Supertrend"] if not pd.isna(row["Supertrend"]) else close - 2 * atr
                stop = max(st_stop, close - 2.5 * atr)
                stop = min(stop, close * 0.95)

                signals.append(MTSignal(
                    idx=i, date=df.index[i],
                    entry_price=close, direction="long",
                    stop_loss=stop,
                    supertrend_stop=st_stop,
                    momentum_score=min(momentum, 5),
                    triggers=long_triggers,
                ))
                last_signal_idx = i
                continue

        # ── SHORT signals (bearish momentum) ──
        # FILTERS: Price < EMA50 (trend) + RSI < 50 (momentum) + ADX > threshold
        short_ok = (close < ema_trend) and (rsi < 50) and (adx > adx_threshold)

        if short_ok:
            short_triggers = []
            momentum = 0

            # Primary: EMA crossover (today or within last 5 bars)
            if row["EMA_cross_down"]:
                short_triggers.append("EMA9 ↓ EMA21 crossover")
                momentum += 2
            else:
                recent_cross = False
                for lookback in range(1, min(6, i + 1)):
                    if df.iloc[i - lookback].get("EMA_cross_down", False):
                        recent_cross = True
                        break
                if recent_cross and ema_fast < ema_slow:
                    short_triggers.append(f"EMA9 ↓ EMA21 crossover récent ({lookback}j)")
                    momentum += 1

            short_triggers.append(f"ADX={adx:.1f} > {adx_threshold}")
            momentum += 1
            if di_minus > di_plus:
                short_triggers.append(f"-DI={di_minus:.1f} > +DI={di_plus:.1f}")
                momentum += 1

            short_triggers.append(f"Close < EMA50 (${ema_trend:.2f})")

            if macd_hist < 0 and macd_hist < macd_hist_prev:
                short_triggers.append("MACD histogram falling")
                momentum += 1

            if vol_r > vol_threshold:
                short_triggers.append(f"Vol spike ×{vol_r:.1f}")
                momentum += 1

            if st_dir == 1:
                short_triggers.append("Supertrend bearish")
                momentum += 1

            if roc_5 < -3:
                short_triggers.append(f"ROC(5)={roc_5:.1f}%")
                momentum += 1

            short_triggers.append(f"RSI={rsi:.1f} < 50")

            has_primary = any("crossover" in t for t in short_triggers)
            if momentum >= min_req and has_primary:
                st_stop = row["Supertrend"] if not pd.isna(row["Supertrend"]) else close + 2 * atr
                stop = min(st_stop, close + 2.5 * atr)
                stop = max(stop, close * 1.05)

                signals.append(MTSignal(
                    idx=i, date=df.index[i],
                    entry_price=close, direction="short",
                    stop_loss=stop,
                    supertrend_stop=st_stop,
                    momentum_score=min(momentum, 5),
                    triggers=short_triggers,
                ))
                last_signal_idx = i

    return signals


# ───────────────────────────────────────────────────────────────
# 4. EXIT MANAGEMENT
# ───────────────────────────────────────────────────────────────

def manage_exits(df: pd.DataFrame, signals: list[MTSignal],
                 max_hold: int = 25, trail_method: str = "supertrend",
                 atr_trail_mult: float = 2.0) -> list[MTSignal]:
    """
    Exit logic — trend following with trailing stops.

    trail_method:
      "supertrend" — use Supertrend indicator as trailing stop
      "atr"        — use ATR-based trailing stop
      "ema"        — exit on EMA crossover reversal
    """
    closes = df["Close"].values
    highs = df["High"].values
    lows = df["Low"].values
    n = len(df)

    for sig in signals:
        trail_stop = sig.stop_loss
        best_price = sig.entry_price

        for i in range(sig.idx + 1, min(sig.idx + max_hold + 1, n)):
            row = df.iloc[i]
            atr = row.get("ATR", sig.entry_price * 0.03)

            if sig.direction == "long":
                # Update best price
                if highs[i] > best_price:
                    best_price = highs[i]

                # Update trailing stop
                if trail_method == "supertrend":
                    st = row.get("Supertrend", None)
                    if st is not None and not pd.isna(st) and row.get("ST_direction", 0) == -1:
                        trail_stop = max(trail_stop, st)
                    else:
                        # Supertrend flipped bearish → exit signal
                        if row.get("ST_direction", 0) == 1 and i > sig.idx + 2:
                            sig.exit_idx = i
                            sig.exit_price = closes[i]
                            sig.exit_reason = "supertrend_flip"
                            break
                elif trail_method == "atr":
                    new_stop = best_price - atr_trail_mult * atr
                    trail_stop = max(trail_stop, new_stop)
                elif trail_method == "ema":
                    if row.get("EMA_cross_down", False) and i > sig.idx + 3:
                        sig.exit_idx = i
                        sig.exit_price = closes[i]
                        sig.exit_reason = "ema_cross_exit"
                        break

                # ADX weakness exit
                adx = row.get("ADX", 30)
                if adx < 18 and i > sig.idx + 5:
                    sig.exit_idx = i
                    sig.exit_price = closes[i]
                    sig.exit_reason = "adx_weak"
                    break

                # Stop loss check
                if lows[i] <= trail_stop:
                    sig.exit_idx = i
                    sig.exit_price = trail_stop
                    sig.exit_reason = "trail_stop"
                    break

            else:  # short
                if lows[i] < best_price:
                    best_price = lows[i]

                if trail_method == "supertrend":
                    st = row.get("Supertrend", None)
                    if st is not None and not pd.isna(st) and row.get("ST_direction", 0) == 1:
                        trail_stop = min(trail_stop, st)
                    else:
                        if row.get("ST_direction", 0) == -1 and i > sig.idx + 2:
                            sig.exit_idx = i
                            sig.exit_price = closes[i]
                            sig.exit_reason = "supertrend_flip"
                            break
                elif trail_method == "atr":
                    new_stop = best_price + atr_trail_mult * atr
                    trail_stop = min(trail_stop, new_stop)
                elif trail_method == "ema":
                    if row.get("EMA_cross_up", False) and i > sig.idx + 3:
                        sig.exit_idx = i
                        sig.exit_price = closes[i]
                        sig.exit_reason = "ema_cross_exit"
                        break

                adx = row.get("ADX", 30)
                if adx < 18 and i > sig.idx + 5:
                    sig.exit_idx = i
                    sig.exit_price = closes[i]
                    sig.exit_reason = "adx_weak"
                    break

                if highs[i] >= trail_stop:
                    sig.exit_idx = i
                    sig.exit_price = trail_stop
                    sig.exit_reason = "trail_stop"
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
    avg_momentum: float = 0.0
    avg_hold_days: float = 0.0


def run_backtest(df: pd.DataFrame, signals: list[MTSignal],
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
    result.avg_momentum = np.mean([s.momentum_score for s in signals])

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

def plot_strategy(df: pd.DataFrame, signals: list[MTSignal], ticker: str = ""):
    fig, axes = plt.subplots(4, 1, figsize=(16, 14),
                              height_ratios=[4, 1, 1, 0.8],
                              sharex=True, gridspec_kw={"hspace": 0.08})
    ax1, ax2, ax3, ax4 = axes
    dates = df.index
    c = df["Close"].values

    # ── Price + EMAs + Supertrend ──
    ax1.plot(dates, c, color="#aab", linewidth=1.2, zorder=3, label="Close")
    ax1.plot(dates, df["EMA_fast"], color="#22d3ee", linewidth=1.5, alpha=0.8, label="EMA9")
    ax1.plot(dates, df["EMA_slow"], color="#f97316", linewidth=1.5, alpha=0.8, label="EMA21")

    # Supertrend coloring
    for i in range(1, len(df)):
        st_val = df["Supertrend"].iloc[i]
        if pd.isna(st_val):
            continue
        st_dir = df["ST_direction"].iloc[i]
        color = "#2ecc71" if st_dir == -1 else "#e74c3c"
        ax1.plot([dates[i-1], dates[i]], [df["Supertrend"].iloc[i-1], st_val],
                color=color, linewidth=1.5, alpha=0.5)

    # EMA fill between
    ax1.fill_between(dates, df["EMA_fast"], df["EMA_slow"],
                     where=df["EMA_fast"] > df["EMA_slow"],
                     alpha=0.06, color="#22d3ee", interpolate=True)
    ax1.fill_between(dates, df["EMA_fast"], df["EMA_slow"],
                     where=df["EMA_fast"] < df["EMA_slow"],
                     alpha=0.06, color="#f97316", interpolate=True)

    # Signals
    for sig in signals:
        marker = "^" if sig.direction == "long" else "v"
        mcolor = "#2ecc71" if sig.direction == "long" else "#e74c3c"
        size = 100 + sig.momentum_score * 30

        ax1.scatter(dates[sig.idx], sig.entry_price, marker=marker,
                   color=mcolor, s=size, zorder=10, edgecolors="black", linewidths=1.2)

        ax1.annotate(f"M{sig.momentum_score}", xy=(dates[sig.idx], sig.entry_price),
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

    ax1.set_title(f"Momentum & Trend Strategy — {ticker}", fontsize=14, fontweight="bold", pad=10)
    ax1.set_ylabel("Price ($)")
    ax1.legend(loc="upper left", fontsize=8, ncol=2)
    ax1.grid(True, alpha=0.12)

    # ── ADX + DI ──
    ax2.plot(dates, df["ADX"], color="#a78bfa", linewidth=1.5, label="ADX")
    ax2.plot(dates, df["DI_plus"], color="#2ecc71", linewidth=0.8, alpha=0.6, label="+DI")
    ax2.plot(dates, df["DI_minus"], color="#e74c3c", linewidth=0.8, alpha=0.6, label="-DI")
    ax2.axhline(25, color="#888", linewidth=0.8, linestyle="--", alpha=0.5)
    ax2.fill_between(dates, 0, df["ADX"].values, where=df["ADX"].values > 25,
                     alpha=0.1, color="#a78bfa")
    ax2.set_ylabel("ADX / DI")
    ax2.set_ylim(0, 60)
    ax2.legend(loc="upper left", fontsize=7, ncol=3)
    ax2.grid(True, alpha=0.12)

    # ── MACD ──
    ax3.plot(dates, df["MACD"], color="#22d3ee", linewidth=1.2, label="MACD")
    ax3.plot(dates, df["MACD_signal"], color="#f97316", linewidth=1, label="Signal")
    colors_hist = ["#2ecc71" if v > 0 else "#e74c3c" for v in df["MACD_hist"].values]
    ax3.bar(dates, df["MACD_hist"].values, color=colors_hist, alpha=0.5, width=0.8)
    ax3.axhline(0, color="#888", linewidth=0.5)
    ax3.set_ylabel("MACD")
    ax3.legend(loc="upper left", fontsize=7, ncol=2)
    ax3.grid(True, alpha=0.12)

    # ── Volume ──
    colors_vol = ["#2ecc71" if df["Close"].iloc[i] >= df["Open"].iloc[i] else "#e74c3c"
                  for i in range(len(df))]
    ax4.bar(dates, df["Volume"].values, color=colors_vol, alpha=0.4, width=0.8)
    ax4.plot(dates, df["vol_sma"], color="#888", linewidth=1, linestyle="--", alpha=0.5)
    ax4.set_ylabel("Volume")
    ax4.grid(True, alpha=0.12)

    ax4.xaxis.set_major_formatter(mdates.DateFormatter("%b %d"))
    ax4.xaxis.set_major_locator(mdates.WeekdayLocator(interval=2))
    plt.xticks(rotation=45)
    plt.tight_layout()

    fname = f"momentum_trend_{ticker}_{datetime.now().strftime('%Y%m%d_%H%M%S')}.png"
    plt.savefig(fname, dpi=150, bbox_inches="tight")
    print(f"\n📊 Chart saved: {fname}")
    return fname


# ───────────────────────────────────────────────────────────────
# 7. REPORT
# ───────────────────────────────────────────────────────────────

def print_report(result: BacktestResult, ticker: str, capital: float,
                 risk_pct: float, mode: str, trail_method: str):
    print("\n" + "=" * 70)
    print(f"  MOMENTUM & TREND CONTINUATION — BACKTEST REPORT")
    print(f"  Ticker: {ticker}  |  Mode: {mode}  |  Trail: {trail_method}")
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
    print(f"  Avg Momentum:     {r.avg_momentum:.1f}/5")
    print(f"  Avg Hold:         {r.avg_hold_days:.1f} days")
    print(f"\n  Total Return:     {r.total_return_pct:+.2f}%")
    print(f"  Max Drawdown:     {r.max_drawdown_pct:.2f}%")

    if r.signals:
        print(f"\n  {'─' * 70}")
        print(f"  {'#':>3}  {'Dir':>5}  {'Entry':>8}  {'Exit':>8}  {'SL':>8}  {'P&L%':>7}  {'M':>2}  {'Reason'}")
        print(f"  {'─' * 70}")
        for i, s in enumerate(r.signals, 1):
            arrow = "▲" if s.direction == "long" else "▼"
            ex = f"${s.exit_price:>7.2f}" if s.exit_price else "   open"
            pnl = f"{s.pnl_pct:>+6.2f}%" if s.exit_price else "    —"
            print(f"  {i:>3}  {arrow} {s.direction:>4}  ${s.entry_price:>7.2f}  "
                  f"{ex}  ${s.stop_loss:>7.2f}  {pnl}  {s.momentum_score}  {s.exit_reason}")
            if len(s.triggers) > 0:
                print(f"       Triggers: {' · '.join(s.triggers[:3])}")

    print("\n" + "=" * 70)
    print("  ⚠️  Backtests don't guarantee future results.")
    print("  Momentum works best in trending markets, poorly in choppy ranges.")
    print("=" * 70 + "\n")


# ───────────────────────────────────────────────────────────────
# 8. CURRENT SIGNAL SCANNER
# ───────────────────────────────────────────────────────────────

def scan_current(df: pd.DataFrame) -> dict:
    """Check if current bar has a momentum/trend setup forming."""
    last = df.iloc[-1]

    result = {
        "date": df.index[-1],
        "close": last["Close"],
        "ema_fast": last.get("EMA_fast", None),
        "ema_slow": last.get("EMA_slow", None),
        "ema_diff": last.get("EMA_diff", None),
        "adx": last.get("ADX", None),
        "di_plus": last.get("DI_plus", None),
        "di_minus": last.get("DI_minus", None),
        "macd_hist": last.get("MACD_hist", None),
        "rsi": last.get("RSI", None),
        "supertrend": last.get("Supertrend", None),
        "st_direction": last.get("ST_direction", None),
        "vol_ratio": last.get("vol_ratio", None),
        "trend_strength": last.get("trend_strength", None),
        "setup": "none",
        "momentum": 0,
        "triggers": [],
    }

    if pd.isna(result["adx"]):
        return result

    # Check bullish momentum
    bull_m = 0
    bull_t = []
    if result["ema_diff"] and result["ema_diff"] > 0:
        bull_m += 1; bull_t.append("EMA bullish")
    if result["adx"] and result["adx"] > 25:
        bull_m += 1; bull_t.append(f"ADX={result['adx']:.1f}")
    if result["di_plus"] and result["di_minus"] and result["di_plus"] > result["di_minus"]:
        bull_m += 1; bull_t.append("+DI dominant")
    if result["macd_hist"] and result["macd_hist"] > 0:
        bull_m += 1; bull_t.append("MACD+ histogram")
    if result["st_direction"] == -1:
        bull_m += 1; bull_t.append("Supertrend bullish")
    if result["vol_ratio"] and result["vol_ratio"] > 1.3:
        bull_m += 1; bull_t.append(f"Vol×{result['vol_ratio']:.1f}")

    # Check bearish
    bear_m = 0
    bear_t = []
    if result["ema_diff"] and result["ema_diff"] < 0:
        bear_m += 1; bear_t.append("EMA bearish")
    if result["adx"] and result["adx"] > 25:
        bear_m += 1; bear_t.append(f"ADX={result['adx']:.1f}")
    if result["di_plus"] and result["di_minus"] and result["di_minus"] > result["di_plus"]:
        bear_m += 1; bear_t.append("-DI dominant")
    if result["macd_hist"] and result["macd_hist"] < 0:
        bear_m += 1; bear_t.append("MACD- histogram")
    if result["st_direction"] == 1:
        bear_m += 1; bear_t.append("Supertrend bearish")
    if result["vol_ratio"] and result["vol_ratio"] > 1.3:
        bear_m += 1; bear_t.append(f"Vol×{result['vol_ratio']:.1f}")

    if bull_m >= 3:
        result["setup"] = "LONG (bullish momentum)"
        result["momentum"] = bull_m
        result["triggers"] = bull_t
    elif bear_m >= 3:
        result["setup"] = "SHORT (bearish momentum)"
        result["momentum"] = bear_m
        result["triggers"] = bear_t
    else:
        result["setup"] = "RANGE (no clear trend)"

    return result


# ───────────────────────────────────────────────────────────────
# 9. MAIN
# ───────────────────────────────────────────────────────────────

def run_strategy(ticker: str, period: str = "6mo", interval: str = "1d",
                 capital: float = 100_000, risk_pct: float = 1.0,
                 mode: str = "standard", trail_method: str = "supertrend",
                 max_hold: int = 25, plot: bool = True,
                 csv_path: Optional[str] = None) -> BacktestResult:
    src = f"CSV: {csv_path}" if csv_path else f"{period}, {interval}"
    print(f"\n🔄 Momentum & Trend Strategy — {ticker} ({src})")
    df = fetch_data(ticker, period, interval, csv_path=csv_path)
    print(f"   {len(df)} bars: {df.index[0].date()} → {df.index[-1].date()}")

    print("📊 Computing indicators (EMA, ADX, MACD, Supertrend)...")
    df = compute_indicators(df)

    print(f"🔍 Scanning for signals (mode={mode})...")
    signals = detect_signals(df, mode=mode)
    print(f"   {len(signals)} signals found")

    print(f"🎯 Managing exits (trail={trail_method}, max_hold={max_hold})...")
    signals = manage_exits(df, signals, max_hold=max_hold, trail_method=trail_method)

    print("📈 Running backtest...")
    result = run_backtest(df, signals, capital=capital, risk_pct=risk_pct)
    print_report(result, ticker, capital, risk_pct, mode, trail_method)

    # Current setup scan
    scan = scan_current(df)
    print(f"\n  🔎 Current Setup Scan ({scan['date'].date()}):")
    print(f"     Close: ${scan['close']:.2f}")
    print(f"     EMA9: ${scan['ema_fast']:.2f}  |  EMA21: ${scan['ema_slow']:.2f}  |  Diff: {scan['ema_diff']:.3f}")
    print(f"     ADX: {scan['adx']:.1f}  |  +DI: {scan['di_plus']:.1f}  |  -DI: {scan['di_minus']:.1f}")
    print(f"     MACD Hist: {scan['macd_hist']:.3f}  |  RSI: {scan['rsi']:.1f}")
    print(f"     Supertrend: ${scan['supertrend']:.2f} ({'▲ Bull' if scan['st_direction'] == -1 else '▼ Bear'})")
    print(f"     Trend Strength: {scan['trend_strength']:.1f}/100")
    print(f"     Setup: {scan['setup']}  (Momentum: {scan['momentum']}/5)")
    if scan["triggers"]:
        print(f"     Triggers: {' · '.join(scan['triggers'])}")

    if plot:
        try:
            plot_strategy(df, signals, ticker)
        except Exception as e:
            print(f"⚠️  Plot failed: {e}")

    return result


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description="Momentum & Trend Continuation Strategy")
    parser.add_argument("--ticker", type=str, default="RKLB")
    parser.add_argument("--period", type=str, default="6mo")
    parser.add_argument("--interval", type=str, default="1d")
    parser.add_argument("--capital", type=float, default=100_000)
    parser.add_argument("--risk", type=float, default=1.0)
    parser.add_argument("--mode", type=str, default="standard",
                        choices=["standard", "aggressive"])
    parser.add_argument("--trail", type=str, default="supertrend",
                        choices=["supertrend", "atr", "ema"])
    parser.add_argument("--max-hold", type=int, default=25)
    parser.add_argument("--csv", type=str, default=None)
    parser.add_argument("--no-plot", action="store_true")
    args = parser.parse_args()

    run_strategy(
        ticker=args.ticker, period=args.period, interval=args.interval,
        capital=args.capital, risk_pct=args.risk, mode=args.mode,
        trail_method=args.trail, max_hold=args.max_hold,
        plot=not args.no_plot, csv_path=args.csv,
    )
