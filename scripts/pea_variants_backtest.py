#!/usr/bin/env python3
"""
PEA Leverage Ladder — Multi-variant backtest
Outputs JSON with all variant results for dashboard consumption.
"""
import csv, json, math, os, sys
from collections import defaultdict

DATA_PATH = os.path.join(os.path.dirname(__file__), '..', 'data', 'daily', 'qqq_daily.csv')
OUT_PATH = os.path.join(os.path.dirname(__file__), '..', 'data', 'analyses', 'leverage_ladder_variants.json')

TER_X1 = 0.0030  # PUST 0.30%/yr
TER_X2 = 0.0060  # LQQ  0.60%/yr
TRADING_DAYS = 252
TER_X1_DAILY = TER_X1 / TRADING_DAYS
TER_X2_DAILY = TER_X2 / TRADING_DAYS

LEVELS = {
    0: {"name": "100% ×1", "x1_pct": 1.00, "x2_pct": 0.00},
    1: {"name": "50/50",   "x1_pct": 0.50, "x2_pct": 0.50},
    2: {"name": "100% ×2", "x1_pct": 0.00, "x2_pct": 1.00},
}

def load_data():
    rows = []
    with open(DATA_PATH) as f:
        for r in csv.DictReader(f):
            rows.append({
                'date': r['Date'],
                'close': float(r['Close']),
                'open': float(r['Open']),
                'high': float(r['High']),
                'low': float(r['Low']),
            })
    rows.sort(key=lambda x: x['date'])
    return rows

def compute_sma(closes, period):
    """Return SMA array aligned with closes (NaN for first period-1 entries)."""
    sma = [None] * len(closes)
    for i in range(period - 1, len(closes)):
        sma[i] = sum(closes[i - period + 1: i + 1]) / period
    return sma

def run_variant(bars, variant_name, level_fn):
    """
    Run a backtest variant.
    level_fn(state, day_idx) -> new_level
    state contains: level, nasdaq_ret, closes, sma50, sma200, consecutive_neg, day_idx
    Returns dict with equity curves and stats.
    """
    closes = [b['close'] for b in bars]
    sma50 = compute_sma(closes, 50)
    sma200 = compute_sma(closes, 200)
    
    capital = 10000.0
    bh1 = 10000.0
    bh2 = 10000.0
    level = 0
    consecutive_neg = 0
    
    history = []
    peak = capital
    max_dd = 0
    daily_rets = []
    level_days = {0: 0, 1: 0, 2: 0}
    transitions = 0
    
    for i in range(1, len(bars)):
        nasdaq_ret = (closes[i] / closes[i-1]) - 1
        
        # ETF returns with TER
        ret_x1 = nasdaq_ret - TER_X1_DAILY
        ret_x2 = 2.0 * nasdaq_ret - TER_X2_DAILY
        
        # Portfolio return at current level
        alloc = LEVELS[level]
        port_ret = alloc['x1_pct'] * ret_x1 + alloc['x2_pct'] * ret_x2
        
        capital *= (1 + port_ret)
        bh1 *= (1 + ret_x1)
        bh2 *= (1 + ret_x2)
        
        daily_rets.append(port_ret)
        
        if capital > peak:
            peak = capital
        dd = (peak - capital) / peak
        if dd > max_dd:
            max_dd = dd
        
        level_days[level] += 1
        
        # Track consecutive negative days
        if nasdaq_ret < 0:
            consecutive_neg += 1
        else:
            consecutive_neg = 0
        
        # Determine new level
        state = {
            'level': level,
            'nasdaq_ret': nasdaq_ret,
            'closes': closes,
            'sma50': sma50,
            'sma200': sma200,
            'consecutive_neg': consecutive_neg,
            'day_idx': i,
        }
        new_level = level_fn(state)
        if new_level != level:
            transitions += 1
        level = new_level
        
        # Store history (sample every 5th day for JSON size)
        history.append({
            'date': bars[i]['date'],
            'portfolio': round(capital, 2),
            'bh1': round(bh1, 2),
            'bh2': round(bh2, 2),
            'level': level,
            'dd': round(dd * 100, 2),
            'nasdaq_ret': round(nasdaq_ret * 100, 4),
        })
    
    # Annual returns
    yearly = defaultdict(lambda: {'ladder': 1.0, 'bh1': 1.0, 'bh2': 1.0})
    for h in history:
        yr = h['date'][:4]
        idx = history.index(h)
        # Use actual daily returns
        if idx < len(daily_rets):
            yearly[yr]['ladder'] *= (1 + daily_rets[idx])
        nasdaq_d = h['nasdaq_ret'] / 100
        yearly[yr]['bh1'] *= (1 + nasdaq_d)
        yearly[yr]['bh2'] *= (1 + 2 * nasdaq_d)
    
    annual = []
    for yr in sorted(yearly):
        annual.append({
            'year': yr,
            'ladder': round((yearly[yr]['ladder'] - 1) * 100, 1),
            'bh1': round((yearly[yr]['bh1'] - 1) * 100, 1),
            'bh2': round((yearly[yr]['bh2'] - 1) * 100, 1),
        })
    
    # Compute Sharpe
    if daily_rets:
        avg = sum(daily_rets) / len(daily_rets)
        var = sum((r - avg)**2 for r in daily_rets) / len(daily_rets)
        std = math.sqrt(var)
        vol_ann = std * math.sqrt(252)
        sharpe = (avg * 252) / vol_ann if vol_ann > 0 else 0
    else:
        vol_ann = 0
        sharpe = 0
    
    total_ret = (capital / 10000 - 1) * 100
    bh1_ret = (bh1 / 10000 - 1) * 100
    bh2_ret = (bh2 / 10000 - 1) * 100
    
    # Period analysis
    periods_def = [
        ('Pre-COVID', '2017-01-03', '2020-02-19'),
        ('COVID crash', '2020-02-20', '2020-03-23'),
        ('Recovery 2020', '2020-03-24', '2020-12-31'),
        ('2021 bull', '2021-01-04', '2021-11-19'),
        ('2022 bear', '2022-01-03', '2022-10-13'),
        ('2023 AI rally', '2023-01-03', '2023-12-29'),
        ('2024 bull', '2024-01-02', '2024-12-31'),
        ('2025-2026', '2025-01-02', '2026-12-11'),
    ]
    
    period_stats = []
    for pname, pstart, pend in periods_def:
        sub = [h for h in history if pstart <= h['date'] <= pend]
        if len(sub) < 2:
            continue
        # Find value just before period
        before = [h for h in history if h['date'] < pstart]
        if before:
            base_l = before[-1]['portfolio']
            base_b1 = before[-1]['bh1']
            base_b2 = before[-1]['bh2']
        else:
            base_l = 10000
            base_b1 = 10000
            base_b2 = 10000
        
        end_l = sub[-1]['portfolio']
        end_b1 = sub[-1]['bh1']
        end_b2 = sub[-1]['bh2']
        
        p_max_dd = max(h['dd'] for h in sub) if sub else 0
        
        period_stats.append({
            'name': pname,
            'ladder': round((end_l / base_l - 1) * 100, 1),
            'bh1': round((end_b1 / base_b1 - 1) * 100, 1),
            'bh2': round((end_b2 / base_b2 - 1) * 100, 1),
            'max_dd': round(p_max_dd, 1),
        })
    
    # Downsample history for JSON (every 3rd day)
    sampled = [history[i] for i in range(0, len(history), 3)]
    if history[-1] not in sampled:
        sampled.append(history[-1])
    
    return {
        'name': variant_name,
        'total_return': round(total_ret, 1),
        'bh1_return': round(bh1_ret, 1),
        'bh2_return': round(bh2_ret, 1),
        'max_drawdown': round(max_dd * 100, 1),
        'sharpe': round(sharpe, 2),
        'volatility': round(vol_ann * 100, 1),
        'transitions': transitions,
        'level_pct': {str(k): round(v / sum(level_days.values()) * 100, 1) for k, v in level_days.items()},
        'final_value': round(capital, 0),
        'history': sampled,
        'annual': annual,
        'periods': period_stats,
    }


# === VARIANT DEFINITIONS ===

def base_level_fn(state):
    """Original: up on neg day, down on pos day."""
    lv = state['level']
    r = state['nasdaq_ret']
    if r < 0:
        return min(lv + 1, 2)
    elif r > 0:
        return max(lv - 1, 0)
    return lv

def sma_filter_fn(state):
    """Only increase leverage when below SMA50 (confirms downtrend)."""
    lv = state['level']
    r = state['nasdaq_ret']
    idx = state['day_idx']
    sma = state['sma50'][idx]
    price = state['closes'][idx]
    
    if r < 0:
        if sma is not None and price < sma:
            return min(lv + 1, 2)
        # Above SMA: don't increase leverage on small dips
        return lv
    elif r > 0:
        return max(lv - 1, 0)
    return lv

def sma200_filter_fn(state):
    """Only increase leverage when below SMA200 (deep bear confirmation)."""
    lv = state['level']
    r = state['nasdaq_ret']
    idx = state['day_idx']
    sma = state['sma200'][idx]
    price = state['closes'][idx]
    
    if r < 0:
        if sma is not None and price < sma:
            return min(lv + 1, 2)
        return lv
    elif r > 0:
        return max(lv - 1, 0)
    return lv

def threshold_fn(state):
    """Require >0.5% move to change level (reduces whipsawing)."""
    lv = state['level']
    r = state['nasdaq_ret']
    if r < -0.005:
        return min(lv + 1, 2)
    elif r > 0.005:
        return max(lv - 1, 0)
    return lv

def consecutive_fn(state):
    """Require 2 consecutive neg days to go up. 1 pos day to go down."""
    lv = state['level']
    r = state['nasdaq_ret']
    consec = state['consecutive_neg']
    
    if consec >= 2 and r < 0:
        return min(lv + 1, 2)
    elif r > 0:
        return max(lv - 1, 0)
    return lv

def hybrid_fn(state):
    """SMA50 filter + threshold 0.3%: best of both worlds."""
    lv = state['level']
    r = state['nasdaq_ret']
    idx = state['day_idx']
    sma = state['sma50'][idx]
    price = state['closes'][idx]
    
    if r < -0.003:
        if sma is not None and price < sma:
            return min(lv + 1, 2)
        return lv
    elif r > 0.003:
        return max(lv - 1, 0)
    return lv


# === MAIN ===
if __name__ == '__main__':
    bars = load_data()
    print(f"Loaded {len(bars)} bars: {bars[0]['date']} → {bars[-1]['date']}")
    
    variants = [
        ("Base (original)", base_level_fn),
        ("SMA50 filter", sma_filter_fn),
        ("SMA200 filter", sma200_filter_fn),
        ("Threshold ±0.5%", threshold_fn),
        ("2 jours consécutifs", consecutive_fn),
        ("Hybride (SMA50+seuil)", hybrid_fn),
    ]
    
    results = []
    for name, fn in variants:
        print(f"Running: {name}...", end=" ", flush=True)
        res = run_variant(bars, name, fn)
        results.append(res)
        print(f"Done — Return: {res['total_return']:+.1f}%, MaxDD: {res['max_drawdown']:.1f}%, Sharpe: {res['sharpe']:.2f}")
    
    # Add metadata
    output = {
        'generated': bars[-1]['date'],
        'bars': len(bars),
        'start': bars[0]['date'],
        'end': bars[-1]['date'],
        'initial_capital': 10000,
        'variants': results,
    }
    
    with open(OUT_PATH, 'w') as f:
        json.dump(output, f, indent=1)
    
    print(f"\nExported to {OUT_PATH}")
    print(f"\n{'Variant':<25} {'Return':>10} {'MaxDD':>8} {'Sharpe':>8} {'Vol':>8} {'Trans':>7}")
    print('-' * 70)
    for r in results:
        print(f"{r['name']:<25} {r['total_return']:>+9.1f}% {r['max_drawdown']:>7.1f}% {r['sharpe']:>7.2f} {r['volatility']:>7.1f}% {r['transitions']:>7}")
