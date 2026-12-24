#!/usr/bin/env python3
"""
Multi-asset backtest for Mean Reversion (%B buy) and Swing Sell (%B sell) strategies.
Tests on any CSV with Date,Open,High,Low,Close,Volume columns.
Handles data gaps by using longest continuous segment.
"""
import csv, sys, json, math
from collections import defaultdict

def load_csv(path):
    rows = []
    with open(path) as f:
        reader = csv.DictReader(f)
        for r in reader:
            try:
                rows.append({
                    'date': r['Date'],
                    'open': float(r['Open']),
                    'high': float(r['High']),
                    'low': float(r['Low']),
                    'close': float(r['Close']),
                    'volume': int(float(r['Volume']))
                })
            except (ValueError, KeyError):
                continue
    return rows

def find_longest_segment(rows, max_gap_days=5):
    """Find longest continuous segment (allowing weekends but not big gaps)."""
    from datetime import datetime, timedelta
    if not rows:
        return rows

    segments = []
    current = [rows[0]]

    for i in range(1, len(rows)):
        d1 = datetime.strptime(rows[i-1]['date'], '%Y-%m-%d')
        d2 = datetime.strptime(rows[i]['date'], '%Y-%m-%d')
        gap = abs((d2 - d1).days)
        if gap <= max_gap_days:
            current.append(rows[i])
        else:
            segments.append(current)
            current = [rows[i]]
    segments.append(current)

    # Return longest
    longest = max(segments, key=len)
    return longest

def compute_bb(closes, period=20, num_std=2):
    """Compute Bollinger Bands %B for the series."""
    pctb_list = [None] * len(closes)
    for i in range(period - 1, len(closes)):
        window = closes[i - period + 1:i + 1]
        sma = sum(window) / period
        std = math.sqrt(sum((x - sma) ** 2 for x in window) / period)
        if std == 0:
            pctb_list[i] = 0.5
        else:
            upper = sma + num_std * std
            lower = sma - num_std * std
            pctb_list[i] = (closes[i] - lower) / (upper - lower)
    return pctb_list

def compute_rsi(closes, period=14):
    """Compute RSI."""
    rsi_list = [None] * len(closes)
    if len(closes) < period + 1:
        return rsi_list

    gains = []
    losses = []
    for i in range(1, period + 1):
        change = closes[i] - closes[i-1]
        gains.append(max(change, 0))
        losses.append(max(-change, 0))

    avg_gain = sum(gains) / period
    avg_loss = sum(losses) / period

    if avg_loss == 0:
        rsi_list[period] = 100
    else:
        rs = avg_gain / avg_loss
        rsi_list[period] = 100 - 100 / (1 + rs)

    for i in range(period + 1, len(closes)):
        change = closes[i] - closes[i-1]
        gain = max(change, 0)
        loss = max(-change, 0)
        avg_gain = (avg_gain * (period - 1) + gain) / period
        avg_loss = (avg_loss * (period - 1) + loss) / period
        if avg_loss == 0:
            rsi_list[i] = 100
        else:
            rs = avg_gain / avg_loss
            rsi_list[i] = 100 - 100 / (1 + rs)

    return rsi_list

def backtest_mean_reversion(rows, pctb, rsi, pctb_thresh, target_pct, confirm='none'):
    """Buy when %B < threshold, sell at +target%. Returns list of trades."""
    trades = []
    in_trade = False
    entry_price = 0
    entry_date = ''
    entry_idx = 0

    for i in range(len(rows)):
        if pctb[i] is None or rsi[i] is None:
            continue

        if not in_trade:
            # Check entry
            buy = False
            if confirm == 'none':
                buy = pctb[i] < pctb_thresh
            elif confirm == 'rsi30':
                buy = pctb[i] < pctb_thresh and rsi[i] < 30
            elif confirm == 'rsi35':
                buy = pctb[i] < pctb_thresh and rsi[i] < 35
            elif confirm == 'rsi40':
                buy = pctb[i] < pctb_thresh and rsi[i] < 40

            if buy:
                entry_price = rows[i]['close']
                entry_date = rows[i]['date']
                entry_idx = i
                in_trade = True
        else:
            # Check exit
            pnl_pct = (rows[i]['close'] - entry_price) / entry_price * 100
            if pnl_pct >= target_pct:
                trades.append({
                    'entry_date': entry_date,
                    'exit_date': rows[i]['date'],
                    'entry_price': round(entry_price, 2),
                    'exit_price': round(rows[i]['close'], 2),
                    'pnl_pct': round(pnl_pct, 2),
                    'hold_days': i - entry_idx,
                    'win': True
                })
                in_trade = False
            elif i == len(rows) - 1:
                # Close at end
                trades.append({
                    'entry_date': entry_date,
                    'exit_date': rows[i]['date'],
                    'entry_price': round(entry_price, 2),
                    'exit_price': round(rows[i]['close'], 2),
                    'pnl_pct': round(pnl_pct, 2),
                    'hold_days': i - entry_idx,
                    'win': pnl_pct > 0
                })

    return trades

def backtest_swing_sell(rows, pctb, rsi, pctb_thresh, rachat_pct, confirm='none'):
    """Sell when %B > threshold, buy back at -rachat%. Returns bonus parts per 100."""
    trades = []
    in_trade = False
    sell_price = 0
    sell_date = ''
    sell_idx = 0

    for i in range(len(rows)):
        if pctb[i] is None or rsi[i] is None:
            continue

        if not in_trade:
            # Check sell signal
            sell = False
            if confirm == 'none':
                sell = pctb[i] > pctb_thresh
            elif confirm == 'rsi65':
                sell = pctb[i] > pctb_thresh and rsi[i] > 65
            elif confirm == 'rsi70':
                sell = pctb[i] > pctb_thresh and rsi[i] > 70

            if sell:
                sell_price = rows[i]['close']
                sell_date = rows[i]['date']
                sell_idx = i
                in_trade = True
        else:
            # Check rachat
            drop_pct = (rows[i]['close'] - sell_price) / sell_price * 100
            if drop_pct <= -rachat_pct:
                bonus = (sell_price - rows[i]['close']) / rows[i]['close'] * 100
                trades.append({
                    'sell_date': sell_date,
                    'buy_date': rows[i]['date'],
                    'sell_price': round(sell_price, 2),
                    'buy_price': round(rows[i]['close'], 2),
                    'drop_pct': round(drop_pct, 2),
                    'bonus_per_100': round(bonus, 1),
                    'hold_days': i - sell_idx,
                    'win': True
                })
                in_trade = False
            elif i == len(rows) - 1:
                drop_pct_final = (rows[i]['close'] - sell_price) / sell_price * 100
                trades.append({
                    'sell_date': sell_date,
                    'buy_date': rows[i]['date'],
                    'sell_price': round(sell_price, 2),
                    'buy_price': round(rows[i]['close'], 2),
                    'drop_pct': round(drop_pct_final, 2),
                    'bonus_per_100': round(max(0, (sell_price - rows[i]['close']) / rows[i]['close'] * 100), 1),
                    'hold_days': i - sell_idx,
                    'win': drop_pct_final < 0
                })

    return trades

def main():
    import argparse
    parser = argparse.ArgumentParser(description='Multi-asset BB strategy backtest')
    parser.add_argument('csv_file', help='Path to daily OHLCV CSV')
    parser.add_argument('--asset', default='UNKNOWN', help='Asset name for display')
    parser.add_argument('--output', default=None, help='Output JSON file')
    args = parser.parse_args()

    # Load and find longest segment
    all_rows = load_csv(args.csv_file)
    print(f"\n{'='*60}")
    print(f"BACKTEST: {args.asset}")
    print(f"{'='*60}")
    print(f"Total rows loaded: {len(all_rows)}")

    segment = find_longest_segment(all_rows)
    print(f"Longest continuous segment: {len(segment)} bars")
    print(f"Period: {segment[0]['date']} → {segment[-1]['date']}")

    closes = [r['close'] for r in segment]
    pctb = compute_bb(closes)
    rsi = compute_rsi(closes)

    results = {
        'asset': args.asset,
        'bars': len(segment),
        'period': f"{segment[0]['date']} → {segment[-1]['date']}",
        'mean_reversion': {},
        'swing_sell': {}
    }

    # ============ MEAN REVERSION BACKTEST ============
    print(f"\n{'─'*60}")
    print("MEAN REVERSION (BUY on low %B)")
    print(f"{'─'*60}")

    mr_configs = []
    for pctb_th in [0.05, 0.10, 0.15, 0.20, 0.25]:
        for target in [1, 1.5, 2, 3, 5]:
            for confirm in ['none', 'rsi30', 'rsi40']:
                trades = backtest_mean_reversion(segment, pctb, rsi, pctb_th, target, confirm)
                if trades:
                    wins = sum(1 for t in trades if t['win'])
                    total_pnl = sum(t['pnl_pct'] for t in trades)
                    avg_hold = sum(t['hold_days'] for t in trades) / len(trades)
                    wr = wins / len(trades) * 100
                    config = {
                        'pctb_threshold': pctb_th,
                        'target_pct': target,
                        'confirm': confirm,
                        'trades': len(trades),
                        'wins': wins,
                        'win_rate': round(wr, 1),
                        'total_pnl': round(total_pnl, 1),
                        'avg_hold': round(avg_hold, 1),
                        'trade_details': trades
                    }
                    mr_configs.append(config)

    # Sort by win rate then total PnL
    mr_configs.sort(key=lambda x: (-x['win_rate'], -x['total_pnl']))

    print(f"\n{'%B':>5} {'Target':>7} {'Confirm':>8} {'Trades':>7} {'WR%':>6} {'PnL%':>7} {'Hold':>5}")
    print("─" * 55)
    for c in mr_configs[:20]:
        print(f"{c['pctb_threshold']:>5.2f} {c['target_pct']:>6.1f}% {c['confirm']:>8} {c['trades']:>7} {c['win_rate']:>5.1f}% {c['total_pnl']:>6.1f}% {c['avg_hold']:>5.1f}")

    results['mean_reversion'] = {
        'total_configs_tested': len(mr_configs),
        'configs_with_100pct_wr': len([c for c in mr_configs if c['win_rate'] == 100]),
        'best_configs': [{k: v for k, v in c.items() if k != 'trade_details'} for c in mr_configs[:10]],
        'all_configs': [{k: v for k, v in c.items() if k != 'trade_details'} for c in mr_configs]
    }

    # ============ SWING SELL BACKTEST ============
    print(f"\n{'─'*60}")
    print("SWING SELL (SELL on high %B, buy back lower)")
    print(f"{'─'*60}")

    ss_configs = []
    for pctb_th in [0.70, 0.75, 0.80, 0.85, 0.90, 0.95]:
        for rachat in [1, 1.5, 2, 3, 5]:
            for confirm in ['none', 'rsi65', 'rsi70']:
                trades = backtest_swing_sell(segment, pctb, rsi, pctb_th, rachat, confirm)
                if trades:
                    wins = sum(1 for t in trades if t['win'])
                    total_bonus = sum(t['bonus_per_100'] for t in trades)
                    avg_hold = sum(t['hold_days'] for t in trades) / len(trades)
                    wr = wins / len(trades) * 100
                    config = {
                        'pctb_threshold': pctb_th,
                        'rachat_pct': rachat,
                        'confirm': confirm,
                        'trades': len(trades),
                        'wins': wins,
                        'win_rate': round(wr, 1),
                        'total_bonus_per_100': round(total_bonus, 1),
                        'avg_hold': round(avg_hold, 1),
                        'trade_details': trades
                    }
                    ss_configs.append(config)

    ss_configs.sort(key=lambda x: (-x['win_rate'], -x['total_bonus_per_100']))

    print(f"\n{'%B':>5} {'Rachat':>7} {'Confirm':>8} {'Trades':>7} {'WR%':>6} {'Bonus':>7} {'Hold':>5}")
    print("─" * 55)
    for c in ss_configs[:20]:
        print(f"{c['pctb_threshold']:>5.2f} {c['rachat_pct']:>6.1f}% {c['confirm']:>8} {c['trades']:>7} {c['win_rate']:>5.1f}% {c['total_bonus_per_100']:>6.1f} {c['avg_hold']:>5.1f}")

    results['swing_sell'] = {
        'total_configs_tested': len(ss_configs),
        'configs_with_100pct_wr': len([c for c in ss_configs if c['win_rate'] == 100]),
        'best_configs': [{k: v for k, v in c.items() if k != 'trade_details'} for c in ss_configs[:10]],
        'all_configs': [{k: v for k, v in c.items() if k != 'trade_details'} for c in ss_configs]
    }

    # ============ COMPARISON WITH RKLB ============
    print(f"\n{'='*60}")
    print(f"SUMMARY: {args.asset}")
    print(f"{'='*60}")
    print(f"Bars tested: {len(segment)}")
    print(f"MR configs with 100% WR: {results['mean_reversion']['configs_with_100pct_wr']} / {results['mean_reversion']['total_configs_tested']}")
    print(f"SS configs with 100% WR: {results['swing_sell']['configs_with_100pct_wr']} / {results['swing_sell']['total_configs_tested']}")

    if mr_configs:
        best_mr = mr_configs[0]
        print(f"\nBest MR: %B<{best_mr['pctb_threshold']}, +{best_mr['target_pct']}%, {best_mr['confirm']} → {best_mr['trades']} trades, {best_mr['win_rate']}% WR, +{best_mr['total_pnl']}% PnL")
    if ss_configs:
        best_ss = ss_configs[0]
        print(f"Best SS: %B>{best_ss['pctb_threshold']}, -{best_ss['rachat_pct']}%, {best_ss['confirm']} → {best_ss['trades']} trades, {best_ss['win_rate']}% WR, +{best_ss['total_bonus_per_100']} bonus/100")

    if args.output:
        with open(args.output, 'w') as f:
            json.dump(results, f, indent=2)
        print(f"\nResults saved to {args.output}")

if __name__ == '__main__':
    main()
