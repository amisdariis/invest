"""
Tori Trades Trendline Break & Retest Strategy
==============================================
Based on "Give Me 33 Minutes and You'll Never Place a Dumb Trade Again"
by Tori Trades (Victoria Duke / ToriTradez)

Strategy Rules:
1. Draw trendlines connecting swing highs (resistance) and swing lows (support)
2. Wait for a trendline BREAK (candle closes beyond the line)
3. Wait for a RETEST (price comes back to the broken trendline from the other side)
4. ENTER when a candle closes confirming the retest (bounce off)
5. STOP LOSS behind the trendline that price now respects
6. EXIT at the next support/resistance level or when opposite trendline breaks
7. Risk 1-2% of account per trade

Usage:
    python tori_trendline_strategy.py --ticker RKLB --period 6mo --interval 1d
    python tori_trendline_strategy.py --ticker AAPL --period 1y --interval 1d --capital 50000
    python tori_trendline_strategy.py --ticker RKLB --csv data.csv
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

# ---------------------------------------------------------------------------
# 1. DATA
# ---------------------------------------------------------------------------

def fetch_data(ticker: str, period: str = "6mo", interval: str = "1d",
               csv_path: Optional[str] = None) -> pd.DataFrame:
    """Fetch OHLCV data via yfinance, or load from CSV."""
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

# ---------------------------------------------------------------------------
# 2. SWING POINT DETECTION
# ---------------------------------------------------------------------------

def detect_swing_points(df: pd.DataFrame, lookback: int = 5) -> tuple[list, list]:
    """Detect swing highs and swing lows."""
    highs = df["High"].values
    lows = df["Low"].values
    n = len(df)
    swing_highs = []
    swing_lows = []

    for i in range(lookback, n - lookback):
        if all(highs[i] >= highs[i - j] for j in range(1, lookback + 1)) and \
           all(highs[i] >= highs[i + j] for j in range(1, lookback + 1)):
            swing_highs.append((i, highs[i]))
        if all(lows[i] <= lows[i - j] for j in range(1, lookback + 1)) and \
           all(lows[i] <= lows[i + j] for j in range(1, lookback + 1)):
            swing_lows.append((i, lows[i]))

    return swing_highs, swing_lows

# ---------------------------------------------------------------------------
# 3. TRENDLINE & S/R LEVEL DETECTION
# ---------------------------------------------------------------------------

@dataclass
class Trendline:
    """Represents a trendline y = slope * x + intercept."""
    slope: float
    intercept: float
    start_idx: int
    end_idx: int
    touch_points: list = field(default_factory=list)
    kind: str = "support"
    broken: bool = False
    break_idx: Optional[int] = None

    def value_at(self, idx: int) -> float:
        return self.slope * idx + self.intercept

    def __repr__(self):
        kind_icon = "S" if self.kind == "support" else "R"
        level = f"${self.value_at(self.start_idx):.1f}"
        if abs(self.slope) < 0.001:
            return f"[{kind_icon}] Horizontal ~{level} ({len(self.touch_points)} touches)"
        return f"[{kind_icon}] Sloped {level} slope={self.slope:.3f} ({len(self.touch_points)} touches)"


def fit_trendlines(swing_points: list, kind: str = "support",
                   min_touches: int = 2, tolerance_pct: float = 0.5) -> list[Trendline]:
    """Fit sloped trendlines through swing points."""
    if len(swing_points) < 2:
        return []

    trendlines = []
    n = len(swing_points)

    for i in range(n):
        for j in range(i + 1, n):
            idx1, price1 = swing_points[i]
            idx2, price2 = swing_points[j]
            if idx1 == idx2:
                continue

            slope = (price2 - price1) / (idx2 - idx1)
            intercept = price1 - slope * idx1

            touches = []
            valid = True
            for k in range(n):
                idx_k, price_k = swing_points[k]
                line_val = slope * idx_k + intercept
                distance_pct = abs(price_k - line_val) / line_val * 100
                if distance_pct <= tolerance_pct:
                    touches.append((idx_k, price_k))
                if kind == "support" and price_k < line_val * (1 - tolerance_pct * 2 / 100):
                    valid = False
                    break
                elif kind == "resistance" and price_k > line_val * (1 + tolerance_pct * 2 / 100):
                    valid = False
                    break

            if valid and len(touches) >= min_touches:
                tl = Trendline(slope=slope, intercept=intercept,
                               start_idx=min(t[0] for t in touches),
                               end_idx=max(t[0] for t in touches),
                               touch_points=touches, kind=kind)
                trendlines.append(tl)

    trendlines = _deduplicate_trendlines(trendlines)
    trendlines.sort(key=lambda t: len(t.touch_points), reverse=True)
    return trendlines


def detect_horizontal_levels(swing_highs: list, swing_lows: list,
                              tolerance_pct: float = 3.0) -> list[Trendline]:
    """
    Detect horizontal S/R levels from swing point clusters.
    More robust than sloped trendlines for break & retest.
    """
    levels = []

    # Support from swing lows
    used = set()
    sorted_lows = sorted(swing_lows, key=lambda x: x[1])
    for i, (idx_i, price_i) in enumerate(sorted_lows):
        if i in used:
            continue
        cluster = [(idx_i, price_i)]
        for j in range(i + 1, len(sorted_lows)):
            if j in used:
                continue
            idx_j, price_j = sorted_lows[j]
            if abs(price_j - price_i) / price_i * 100 <= tolerance_pct:
                cluster.append((idx_j, price_j))
                used.add(j)
        if len(cluster) >= 2:
            avg = np.mean([p for _, p in cluster])
            levels.append(Trendline(
                slope=0.0, intercept=avg,
                start_idx=min(c[0] for c in cluster),
                end_idx=max(c[0] for c in cluster),
                touch_points=cluster, kind="support",
            ))

    # Resistance from swing highs
    used = set()
    sorted_highs = sorted(swing_highs, key=lambda x: x[1])
    for i, (idx_i, price_i) in enumerate(sorted_highs):
        if i in used:
            continue
        cluster = [(idx_i, price_i)]
        for j in range(i + 1, len(sorted_highs)):
            if j in used:
                continue
            idx_j, price_j = sorted_highs[j]
            if abs(price_j - price_i) / price_i * 100 <= tolerance_pct:
                cluster.append((idx_j, price_j))
                used.add(j)
        if len(cluster) >= 2:
            avg = np.mean([p for _, p in cluster])
            levels.append(Trendline(
                slope=0.0, intercept=avg,
                start_idx=min(c[0] for c in cluster),
                end_idx=max(c[0] for c in cluster),
                touch_points=cluster, kind="resistance",
            ))

    return _deduplicate_trendlines(levels, slope_tol=0.01, intercept_tol_pct=3.0)


def detect_swing_levels(df: pd.DataFrame, swing_highs: list, swing_lows: list,
                         min_bars_between: int = 5) -> list[Trendline]:
    """
    Each individual swing point is a potential S/R level.
    - A swing low is support until broken, then becomes resistance.
    - A swing high is resistance until broken, then becomes support.
    This catches break & retest patterns that cluster-based detection misses.
    """
    levels = []

    for idx, price in swing_lows:
        levels.append(Trendline(
            slope=0.0, intercept=price,
            start_idx=max(0, idx - 3), end_idx=idx,
            touch_points=[(idx, price)], kind="support",
        ))

    for idx, price in swing_highs:
        levels.append(Trendline(
            slope=0.0, intercept=price,
            start_idx=max(0, idx - 3), end_idx=idx,
            touch_points=[(idx, price)], kind="resistance",
        ))

    return levels


def _deduplicate_trendlines(trendlines: list[Trendline], slope_tol: float = 0.001,
                             intercept_tol_pct: float = 1.0) -> list[Trendline]:
    if not trendlines:
        return []
    trendlines.sort(key=lambda t: len(t.touch_points), reverse=True)
    unique = []
    for tl in trendlines:
        is_dup = False
        for kept in unique:
            if (abs(tl.slope - kept.slope) < slope_tol and
                abs(tl.intercept - kept.intercept) / max(abs(kept.intercept), 1) * 100 < intercept_tol_pct):
                is_dup = True
                break
        if not is_dup:
            unique.append(tl)
    return unique

# ---------------------------------------------------------------------------
# 4. BREAK & RETEST DETECTION
# ---------------------------------------------------------------------------

@dataclass
class Signal:
    """A trade signal from the break & retest strategy."""
    entry_idx: int
    entry_price: float
    direction: str  # "long" or "short"
    stop_loss: float
    trendline: Trendline
    break_idx: int
    retest_idx: int
    exit_idx: Optional[int] = None
    exit_price: Optional[float] = None
    exit_reason: str = ""
    pnl_pct: float = 0.0


def detect_breaks_and_retests(df: pd.DataFrame, trendlines: list[Trendline],
                               retest_tolerance_pct: float = 1.5,
                               retest_window: int = 20,
                               stop_buffer_pct: float = 0.8) -> list[Signal]:
    """
    Detect trendline breaks and subsequent retests.

    Uses the FROZEN break level for retest comparison so steeply-sloped
    lines don't diverge from price during the retest window.
    """
    closes = df["Close"].values
    highs = df["High"].values
    lows = df["Low"].values
    n = len(df)
    signals = []
    used_bars = set()  # Prevent overlapping signals

    for tl in trendlines:
        scan_start = tl.end_idx + 1
        # Limit scan range: trendlines lose relevance over time
        max_scan = min(n, tl.end_idx + 40)

        for i in range(scan_start, max_scan):
            line_val = tl.value_at(i)

            if tl.kind == "support":
                # Support break = close below
                if closes[i] < line_val * (1 - retest_tolerance_pct / 100):
                    break_idx = i
                    break_level = line_val  # Freeze the level
                    tl.broken = True
                    tl.break_idx = i

                    # Look for RETEST from below
                    for j in range(break_idx + 1, min(break_idx + retest_window + 1, n)):
                        if j in used_bars:
                            continue
                        # Price wick touches or approaches the level
                        if highs[j] >= break_level * (1 - retest_tolerance_pct / 100):
                            # Confirm: close below level (rejected)
                            if closes[j] < break_level * (1 + 0.3 / 100):
                                stop = break_level * (1 + stop_buffer_pct / 100)
                                signals.append(Signal(
                                    entry_idx=j, entry_price=closes[j],
                                    direction="short", stop_loss=stop,
                                    trendline=tl, break_idx=break_idx, retest_idx=j,
                                ))
                                used_bars.update(range(j - 2, j + 3))
                                break
                    break

            elif tl.kind == "resistance":
                # Resistance break = close above
                if closes[i] > line_val * (1 + retest_tolerance_pct / 100):
                    break_idx = i
                    break_level = line_val
                    tl.broken = True
                    tl.break_idx = i

                    # Look for RETEST from above
                    for j in range(break_idx + 1, min(break_idx + retest_window + 1, n)):
                        if j in used_bars:
                            continue
                        if lows[j] <= break_level * (1 + retest_tolerance_pct / 100):
                            if closes[j] > break_level * (1 - 0.3 / 100):
                                stop = break_level * (1 - stop_buffer_pct / 100)
                                signals.append(Signal(
                                    entry_idx=j, entry_price=closes[j],
                                    direction="long", stop_loss=stop,
                                    trendline=tl, break_idx=break_idx, retest_idx=j,
                                ))
                                used_bars.update(range(j - 2, j + 3))
                                break
                    break

    return signals

# ---------------------------------------------------------------------------
# 5. EXIT MANAGEMENT
# ---------------------------------------------------------------------------

def find_exits(df: pd.DataFrame, signals: list[Signal],
               target_rr: float = 2.0, max_hold: int = 30) -> list[Signal]:
    """Determine exit: stop loss, R:R target, or max hold."""
    closes = df["Close"].values
    highs = df["High"].values
    lows = df["Low"].values
    n = len(df)

    for sig in signals:
        risk = abs(sig.entry_price - sig.stop_loss)
        if sig.direction == "long":
            target = sig.entry_price + risk * target_rr
        else:
            target = sig.entry_price - risk * target_rr

        for i in range(sig.entry_idx + 1, min(sig.entry_idx + max_hold + 1, n)):
            if sig.direction == "long":
                if lows[i] <= sig.stop_loss:
                    sig.exit_idx, sig.exit_price, sig.exit_reason = i, sig.stop_loss, "stop_loss"
                    break
                if highs[i] >= target:
                    sig.exit_idx, sig.exit_price, sig.exit_reason = i, target, "target"
                    break
            else:
                if highs[i] >= sig.stop_loss:
                    sig.exit_idx, sig.exit_price, sig.exit_reason = i, sig.stop_loss, "stop_loss"
                    break
                if lows[i] <= target:
                    sig.exit_idx, sig.exit_price, sig.exit_reason = i, target, "target"
                    break
        else:
            exit_i = min(sig.entry_idx + max_hold, n - 1)
            sig.exit_idx, sig.exit_price, sig.exit_reason = exit_i, closes[exit_i], "max_hold"

        if sig.exit_price is not None:
            if sig.direction == "long":
                sig.pnl_pct = (sig.exit_price - sig.entry_price) / sig.entry_price * 100
            else:
                sig.pnl_pct = (sig.entry_price - sig.exit_price) / sig.entry_price * 100

    return signals

# ---------------------------------------------------------------------------
# 6. POSITION SIZING
# ---------------------------------------------------------------------------

def position_size(capital: float, entry: float, stop: float,
                  risk_pct: float = 1.0) -> dict:
    risk_amount = capital * risk_pct / 100
    risk_per_share = abs(entry - stop)
    if risk_per_share == 0:
        return {"shares": 0, "risk_amount": 0, "position_value": 0, "risk_per_share": 0}
    shares = int(risk_amount / risk_per_share)
    return {"shares": shares, "risk_amount": risk_amount,
            "position_value": shares * entry, "risk_per_share": risk_per_share}

# ---------------------------------------------------------------------------
# 7. BACKTEST ENGINE
# ---------------------------------------------------------------------------

@dataclass
class BacktestResult:
    signals: list[Signal]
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
    sharpe_approx: float = 0.0


def run_backtest(df: pd.DataFrame, signals: list[Signal],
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

    equity = capital
    equity_curve = [capital]
    for sig in sorted(signals, key=lambda s: s.entry_idx):
        ps = position_size(equity, sig.entry_price, sig.stop_loss, risk_pct)
        if ps["shares"] == 0:
            continue
        if sig.direction == "long":
            trade_pnl = (sig.exit_price - sig.entry_price) * ps["shares"]
        else:
            trade_pnl = (sig.entry_price - sig.exit_price) * ps["shares"]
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

    returns = [s.pnl_pct for s in signals]
    if len(returns) > 1:
        result.sharpe_approx = (np.mean(returns) / (np.std(returns) + 1e-9) *
                                np.sqrt(252 / max(len(df), 1) * len(signals)))
    return result

# ---------------------------------------------------------------------------
# 8. VISUALIZATION
# ---------------------------------------------------------------------------

def plot_strategy(df: pd.DataFrame, trendlines: list[Trendline],
                  signals: list[Signal], ticker: str = ""):
    fig, (ax1, ax2) = plt.subplots(2, 1, figsize=(16, 10), height_ratios=[3, 1], sharex=True)
    dates = df.index
    closes = df["Close"].values

    # Candlestick-ish: fill between high/low, color by direction
    ax1.plot(dates, closes, color="#555", linewidth=1.2, alpha=0.9, label="Close", zorder=3)
    ax1.fill_between(dates, df["Low"].values, df["High"].values, alpha=0.08, color="#888")

    # Trendlines
    colors_s = ["#2ecc71", "#27ae60", "#1abc9c", "#16a085"]
    colors_r = ["#e74c3c", "#c0392b", "#e67e22", "#d35400"]
    drawn_labels = set()

    for i, tl in enumerate(trendlines):
        ext = min(tl.end_idx + 20, len(df) - 1)
        x_range = range(tl.start_idx, ext + 1)

        if tl.kind == "support":
            color = colors_s[i % len(colors_s)]
            ls = "-" if tl.slope != 0 else "-"
        else:
            color = colors_r[i % len(colors_r)]
            ls = "--" if tl.slope != 0 else "--"

        y_vals = [tl.value_at(x) for x in x_range]
        date_range = [dates[x] for x in x_range]
        label_key = f"{tl.kind}_{len(tl.touch_points)}"
        label = f"{tl.kind.title()} ~${tl.value_at(tl.start_idx):.0f} ({len(tl.touch_points)}t)"
        if label_key in drawn_labels:
            label = None
        else:
            drawn_labels.add(label_key)

        lw = 2.0 if abs(tl.slope) < 0.01 else 1.5
        ax1.plot(date_range, y_vals, color=color, linewidth=lw,
                linestyle=ls, alpha=0.75, label=label)

        for idx, price in tl.touch_points:
            ax1.scatter(dates[idx], price, color=color, s=50, zorder=5,
                       edgecolors="white", linewidths=0.8)

        if tl.broken and tl.break_idx is not None and tl.break_idx < len(dates):
            ax1.axvline(dates[tl.break_idx], color=color, alpha=0.25, linewidth=0.8, linestyle=":")

    # Signals
    for sig in signals:
        marker = "^" if sig.direction == "long" else "v"
        mcolor = "#2ecc71" if sig.direction == "long" else "#e74c3c"
        ax1.scatter(dates[sig.entry_idx], sig.entry_price, marker=marker,
                   color=mcolor, s=180, zorder=10, edgecolors="black", linewidths=1.2,
                   label=f"{'Long' if sig.direction == 'long' else 'Short'} Entry")

        if sig.exit_idx is not None:
            exit_color = "#2ecc71" if sig.pnl_pct > 0 else "#e74c3c"
            ax1.scatter(dates[sig.exit_idx], sig.exit_price, marker="x",
                       color=exit_color, s=120, zorder=10, linewidths=2.5)
            ax1.annotate("", xy=(dates[sig.exit_idx], sig.exit_price),
                        xytext=(dates[sig.entry_idx], sig.entry_price),
                        arrowprops=dict(arrowstyle="->", color=exit_color, alpha=0.5, lw=1.5))

            # PnL annotation
            mid_idx = (sig.entry_idx + sig.exit_idx) // 2
            mid_price = (sig.entry_price + sig.exit_price) / 2
            ax1.annotate(f"{sig.pnl_pct:+.1f}%", xy=(dates[mid_idx], mid_price),
                        fontsize=9, fontweight="bold", color=exit_color,
                        ha="center", va="bottom")

        # Stop loss
        end_i = min(sig.exit_idx or sig.entry_idx + 10, len(dates) - 1)
        ax1.hlines(sig.stop_loss, dates[sig.entry_idx], dates[end_i],
                  colors="orange", linestyles=":", linewidths=1, alpha=0.6)

    ax1.set_title(f"Tori Trades — Break & Retest — {ticker}", fontsize=14, fontweight="bold", pad=12)
    ax1.set_ylabel("Price ($)")
    handles, labels = ax1.get_legend_handles_labels()
    by_label = dict(zip(labels, handles))
    ax1.legend(by_label.values(), by_label.keys(), loc="upper left", fontsize=8, ncol=2)
    ax1.grid(True, alpha=0.15)

    # Volume
    vol = df["Volume"].values
    colors = ["#2ecc71" if closes[i] >= df["Open"].values[i] else "#e74c3c" for i in range(len(closes))]
    ax2.bar(dates, vol, color=colors, alpha=0.5, width=0.8)
    ax2.set_ylabel("Volume")
    ax2.grid(True, alpha=0.15)

    ax1.xaxis.set_major_formatter(mdates.DateFormatter("%b %d"))
    ax1.xaxis.set_major_locator(mdates.WeekdayLocator(interval=2))
    plt.xticks(rotation=45)
    plt.tight_layout()

    fname = f"tori_strategy_{ticker}_{datetime.now().strftime('%Y%m%d_%H%M%S')}.png"
    plt.savefig(fname, dpi=150, bbox_inches="tight")
    print(f"\n📊 Chart saved: {fname}")
    return fname

# ---------------------------------------------------------------------------
# 9. REPORT
# ---------------------------------------------------------------------------

def print_report(result: BacktestResult, ticker: str, capital: float, risk_pct: float):
    print("\n" + "=" * 65)
    print(f"  TORI TRADES TRENDLINE STRATEGY — BACKTEST REPORT")
    print(f"  Ticker: {ticker}  |  Capital: ${capital:,.0f}  |  Risk: {risk_pct}%/trade")
    print("=" * 65)

    r = result
    print(f"\n  Total Trades:     {r.total_trades}")
    print(f"  Winners:          {r.winners}  ({r.win_rate:.1f}%)")
    print(f"  Losers:           {r.losers}")
    print(f"  Avg Win:          +{r.avg_win_pct:.2f}%")
    print(f"  Avg Loss:         {r.avg_loss_pct:.2f}%")
    print(f"  Profit Factor:    {r.profit_factor:.2f}")
    print(f"  Expectancy:       {r.expectancy:.2f}%")
    print(f"  Sharpe (approx):  {r.sharpe_approx:.2f}")
    print(f"\n  Total Return:     {r.total_return_pct:+.2f}%")
    print(f"  Max Drawdown:     {r.max_drawdown_pct:.2f}%")

    if r.signals:
        print(f"\n  {'─' * 61}")
        print(f"  {'#':>3}  {'Dir':>5}  {'Entry':>8}  {'Exit':>8}  {'SL':>8}  {'P&L%':>7}  {'Reason'}")
        print(f"  {'─' * 61}")
        for i, s in enumerate(r.signals, 1):
            arrow = "▲" if s.direction == "long" else "▼"
            print(f"  {i:>3}  {arrow} {s.direction:>4}  ${s.entry_price:>7.2f}  "
                  f"${s.exit_price:>7.2f}  ${s.stop_loss:>7.2f}  {s.pnl_pct:>+6.2f}%  {s.exit_reason}")

    print("\n" + "=" * 65)
    print("  ⚠️  Disclaimer: Backtests don't guarantee future results.")
    print("  This is educational — not financial advice.")
    print("=" * 65 + "\n")

# ---------------------------------------------------------------------------
# 10. MAIN PIPELINE
# ---------------------------------------------------------------------------

def run_strategy(ticker: str, period: str = "6mo", interval: str = "1d",
                 capital: float = 100_000, risk_pct: float = 1.0,
                 swing_lookback: int = 5, min_touches: int = 2,
                 retest_window: int = 15, target_rr: float = 2.0,
                 max_hold: int = 30, plot: bool = True,
                 csv_path: Optional[str] = None) -> BacktestResult:
    """Full pipeline: fetch → detect swings → fit trendlines → find signals → backtest."""

    src = f"CSV: {csv_path}" if csv_path else f"{period}, {interval}"
    print(f"\n🔍 Fetching {ticker} data ({src})...")
    df = fetch_data(ticker, period, interval, csv_path=csv_path)
    print(f"   {len(df)} bars loaded: {df.index[0].date()} → {df.index[-1].date()}")

    # Adapt lookback to data size
    lb = min(swing_lookback, max(2, len(df) // 20))
    print(f"📐 Detecting swing points (lookback={lb})...")
    swing_highs, swing_lows = detect_swing_points(df, lookback=lb)
    print(f"   Found {len(swing_highs)} swing highs, {len(swing_lows)} swing lows")

    # Fit BOTH sloped trendlines and horizontal S/R levels
    print("📏 Fitting trendlines + horizontal S/R levels...")
    support_lines = fit_trendlines(swing_lows, kind="support", min_touches=min_touches,
                                    tolerance_pct=1.0)
    resistance_lines = fit_trendlines(swing_highs, kind="resistance", min_touches=min_touches,
                                       tolerance_pct=1.0)
    horiz_levels = detect_horizontal_levels(swing_highs, swing_lows, tolerance_pct=4.0)
    swing_levels = detect_swing_levels(df, swing_highs, swing_lows)

    # Combine: horizontal clusters → individual swings → sloped trendlines
    all_trendlines = horiz_levels + swing_levels + support_lines[:3] + resistance_lines[:3]
    print(f"   {len(horiz_levels)} horizontal levels, {len(swing_levels)} swing levels, "
          f"{len(support_lines)} support lines, {len(resistance_lines)} resistance lines")
    for tl in all_trendlines[:8]:
        print(f"     → {tl}")

    # Detect breaks & retests
    print("🎯 Scanning for break & retest signals...")
    signals = detect_breaks_and_retests(df, all_trendlines,
                                         retest_tolerance_pct=1.5,
                                         retest_window=retest_window)
    print(f"   {len(signals)} raw signals detected")

    # Find exits
    signals = find_exits(df, signals, target_rr=target_rr, max_hold=max_hold)

    # Backtest
    print("📊 Running backtest...")
    result = run_backtest(df, signals, capital=capital, risk_pct=risk_pct)
    print_report(result, ticker, capital, risk_pct)

    if signals:
        latest = signals[-1]
        ps = position_size(capital, latest.entry_price, latest.stop_loss, risk_pct)
        print(f"  💰 Latest signal sizing ({risk_pct}% risk on ${capital:,.0f}):")
        print(f"     Direction: {'LONG ▲' if latest.direction == 'long' else 'SHORT ▼'}")
        print(f"     Entry:  ${latest.entry_price:.2f}")
        print(f"     Stop:   ${latest.stop_loss:.2f}")
        print(f"     Shares: {ps['shares']}")
        print(f"     Risk:   ${ps['risk_amount']:,.2f}")
        print(f"     Value:  ${ps['position_value']:,.2f}\n")

    if plot:
        try:
            chart_file = plot_strategy(df, all_trendlines, signals, ticker)
        except Exception as e:
            print(f"⚠️  Plot failed: {e}")
            chart_file = None
    else:
        chart_file = None

    return result


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description="Tori Trades Trendline Break & Retest Strategy")
    parser.add_argument("--ticker", type=str, default="RKLB")
    parser.add_argument("--period", type=str, default="6mo")
    parser.add_argument("--interval", type=str, default="1d")
    parser.add_argument("--capital", type=float, default=100_000)
    parser.add_argument("--risk", type=float, default=1.0)
    parser.add_argument("--lookback", type=int, default=5)
    parser.add_argument("--min-touches", type=int, default=2)
    parser.add_argument("--target-rr", type=float, default=2.0)
    parser.add_argument("--max-hold", type=int, default=30)
    parser.add_argument("--csv", type=str, default=None)
    parser.add_argument("--no-plot", action="store_true")
    args = parser.parse_args()

    run_strategy(
        ticker=args.ticker, period=args.period, interval=args.interval,
        capital=args.capital, risk_pct=args.risk, swing_lookback=args.lookback,
        min_touches=args.min_touches, target_rr=args.target_rr,
        max_hold=args.max_hold, plot=not args.no_plot, csv_path=args.csv,
    )
