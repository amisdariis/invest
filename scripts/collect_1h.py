#!/usr/bin/env python3
"""
RKLB 1H Data Collector
======================
Fetches the latest 1-hour candles for RKLB and appends them to a CSV file.
Run this daily (e.g., via cron at 22:00 CET after US market close).

Setup:
    pip install yfinance pandas

Usage:
    python collect_1h.py                    # Default: RKLB, last 5 days
    python collect_1h.py --days 30          # Last 30 days
    python collect_1h.py --ticker AAPL      # Different ticker
    python collect_1h.py --output my.csv    # Custom output path

Cron example (every weekday at 22:30 CET):
    30 22 * * 1-5 cd /path/to/tori_trades_strategy && python collect_1h.py

The script deduplicates automatically — safe to run multiple times.
"""

import argparse
import os
from datetime import datetime, timedelta

import pandas as pd

def collect(ticker: str = "RKLB", days: int = 5,
            output: str = "rklb_1h.csv") -> pd.DataFrame:
    try:
        import yfinance as yf
    except ImportError:
        print("❌ yfinance required: pip install yfinance")
        return pd.DataFrame()

    print(f"📡 Fetching {ticker} 1h candles (last {days} days)...")

    end = datetime.now()
    start = end - timedelta(days=days)

    df = yf.download(ticker, start=start, end=end, interval="1h", progress=False)
    if df.empty:
        print("⚠️  No data returned")
        return df

    # Flatten multi-level columns
    if isinstance(df.columns, pd.MultiIndex):
        df.columns = df.columns.get_level_values(0)

    # Keep only OHLCV
    df = df[["Open", "High", "Low", "Close", "Volume"]].copy()
    df.index.name = "Date"
    df = df.round(2)

    new_rows = len(df)

    # Merge with existing CSV if present
    if os.path.exists(output):
        existing = pd.read_csv(output, parse_dates=["Date"], index_col="Date")
        combined = pd.concat([existing, df])
        combined = combined[~combined.index.duplicated(keep="last")]
        combined.sort_index(inplace=True)
        df = combined
        new_rows = len(df) - len(existing)

    df.to_csv(output)
    print(f"✅ Saved {len(df)} total rows ({new_rows} new) → {output}")
    print(f"   Range: {df.index[0]} → {df.index[-1]}")

    return df


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description="RKLB 1H Data Collector")
    parser.add_argument("--ticker", default="RKLB", help="Ticker symbol")
    parser.add_argument("--days", type=int, default=5, help="Days to fetch")
    parser.add_argument("--output", default="rklb_1h.csv", help="Output CSV path")
    args = parser.parse_args()

    collect(ticker=args.ticker, days=args.days, output=args.output)
