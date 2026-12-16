#!/usr/bin/env python3
"""
Tori Cascade Trendlines — Interactive Plotly Chart Generator
=============================================================
Génère un fichier HTML autonome avec un graphique interactif Plotly :
- Chandelier OHLCV
- Zigzag pivots (swing highs / swing lows)
- Trendlines cascade (méthode Tori : chaque ligne part du pivot précédent)
- Zoom micro sur les derniers bars
- Pennant / convergence detection

Usage:
    python3 scripts/tori_cascade_plotly.py [--csv data/daily/rklb_daily.csv] [--out docs/tori_cascade.html] [--rate 1.05]
"""

import csv
import json
import re
import argparse
import os
from datetime import datetime

import plotly.graph_objects as go
from plotly.subplots import make_subplots


# ──────────────────────────────────────────────
# Data loading
# ──────────────────────────────────────────────
def load_ohlcv(path, eur_rate=None):
    """Load OHLCV data. If eur_rate is set, convert USD prices to EUR (price / rate)."""
    rows = []
    with open(path) as f:
        reader = csv.DictReader(f)
        for r in reader:
            fx = eur_rate if eur_rate else 1.0
            rows.append({
                'date': r['Date'],
                'open': round(float(r['Open']) / fx, 2),
                'high': round(float(r['High']) / fx, 2),
                'low': round(float(r['Low']) / fx, 2),
                'close': round(float(r['Close']) / fx, 2),
                'volume': int(r['Volume'])
            })
    return rows


# ──────────────────────────────────────────────
# Zigzag pivot detection
# ──────────────────────────────────────────────
def zigzag(data, lookback=5, threshold_pct=8.0):
    """Zigzag avec seuil en % — identifie les swing highs/lows significatifs."""
    if len(data) < 3:
        return [], []

    highs, lows = [], []

    for i in range(lookback, len(data) - lookback):
        is_high = all(data[j]['high'] <= data[i]['high'] for j in range(i - lookback, i + lookback + 1) if j != i)
        if is_high:
            highs.append({'idx': i, 'price': data[i]['high'], 'date': data[i]['date']})

        is_low = all(data[j]['low'] >= data[i]['low'] for j in range(i - lookback, i + lookback + 1) if j != i)
        if is_low:
            lows.append({'idx': i, 'price': data[i]['low'], 'date': data[i]['date']})

    def filter_significant(pivots, all_data, is_high):
        if len(pivots) < 2:
            return pivots
        filtered = [pivots[0]]
        for i in range(1, len(pivots)):
            prev, curr = filtered[-1], pivots[i]
            if is_high:
                min_between = min(d['low'] for d in all_data[prev['idx']:curr['idx'] + 1])
                drop_pct = (prev['price'] - min_between) / prev['price'] * 100
                if drop_pct >= threshold_pct / 2:
                    filtered.append(curr)
                elif curr['price'] > prev['price']:
                    filtered[-1] = curr
            else:
                max_between = max(d['high'] for d in all_data[prev['idx']:curr['idx'] + 1])
                rise_pct = (max_between - prev['price']) / prev['price'] * 100
                if rise_pct >= threshold_pct / 2:
                    filtered.append(curr)
                elif curr['price'] < prev['price']:
                    filtered[-1] = curr
        return filtered

    highs = filter_significant(highs, data, True)
    lows = filter_significant(lows, data, False)
    return highs, lows


def zigzag_micro(data, start_idx, lookback=1, threshold_pct=3.0):
    """Zigzag micro pour le zoom — pivots plus sensibles."""
    sub = data[start_idx:]
    if len(sub) < 3:
        return [], []

    highs, lows = [], []
    for i in range(lookback, len(sub) - max(lookback, 1)):
        is_high = all(sub[j]['high'] <= sub[i]['high'] for j in range(max(0, i - lookback), min(len(sub), i + lookback + 1)) if j != i)
        if is_high:
            highs.append({'idx': start_idx + i, 'price': sub[i]['high'], 'date': sub[i]['date']})

        is_low = all(sub[j]['low'] >= sub[i]['low'] for j in range(max(0, i - lookback), min(len(sub), i + lookback + 1)) if j != i)
        if is_low:
            lows.append({'idx': start_idx + i, 'price': sub[i]['low'], 'date': sub[i]['date']})

    # Include last bar as potential pivot
    last_i = len(sub) - 1
    if last_i > 0:
        if sub[last_i]['high'] >= sub[last_i - 1]['high']:
            highs.append({'idx': start_idx + last_i, 'price': sub[last_i]['high'], 'date': sub[last_i]['date']})
        if sub[last_i]['low'] <= sub[last_i - 1]['low']:
            lows.append({'idx': start_idx + last_i, 'price': sub[last_i]['low'], 'date': sub[last_i]['date']})

    return highs, lows


# ──────────────────────────────────────────────
# Cascade trendline builder
# ──────────────────────────────────────────────
def build_cascade(pivots, is_resistance, data, extend_to):
    """
    Méthode Tori cascade : connecte chaque pivot consécutif.
    Retourne une liste de segments avec métadonnées.
    """
    lines = []
    for i in range(len(pivots) - 1):
        p1, p2 = pivots[i], pivots[i + 1]
        slope = (p2['price'] - p1['price']) / (p2['idx'] - p1['idx'])

        # Extension du prix au dernier bar
        ext_price = p1['price'] + slope * (extend_to - p1['idx'])

        # Vérification broken
        broken = False
        break_idx = None
        for j in range(p2['idx'] + 1, len(data)):
            line_val = p1['price'] + slope * (j - p1['idx'])
            if is_resistance and data[j]['close'] > line_val * 1.01:
                broken = True
                break_idx = j
                break
            if not is_resistance and data[j]['close'] < line_val * 0.99:
                broken = True
                break_idx = j
                break

        # Distance au prix actuel
        current_line = p1['price'] + slope * (len(data) - 1 - p1['idx'])
        last_close = data[-1]['close']
        distance_pct = (last_close - current_line) / current_line * 100

        label = ("R" if is_resistance else "S") + str(i + 1)

        lines.append({
            'label': label,
            'type': 'resistance' if is_resistance else 'support',
            'p1_idx': p1['idx'], 'p1_price': p1['price'], 'p1_date': p1['date'],
            'p2_idx': p2['idx'], 'p2_price': p2['price'], 'p2_date': p2['date'],
            'slope': slope,
            'ext_price': round(ext_price, 2),
            'current_line_price': round(current_line, 2),
            'distance_pct': round(distance_pct, 2),
            'broken': broken,
            'break_idx': break_idx,
        })
    return lines


# ──────────────────────────────────────────────
# Chart building
# ──────────────────────────────────────────────
def build_chart(data, highs, lows, r_lines, s_lines, micro_highs, micro_lows, mr_lines, ms_lines, zoom_start, currency='€'):
    """Build the full interactive Plotly figure."""
    cur = currency  # '€' or '$'

    dates = [d['date'] for d in data]
    n = len(data)

    fig = make_subplots(
        rows=2, cols=1,
        shared_xaxes=True,
        vertical_spacing=0.03,
        row_heights=[0.78, 0.22],
        subplot_titles=None
    )

    # ── Candlestick ──
    closes_list = [d['close'] for d in data]
    opens_list = [d['open'] for d in data]
    directions = ['▲' if c >= o else '▼' for o, c in zip(opens_list, closes_list)]
    fig.add_trace(go.Candlestick(
        x=dates,
        open=opens_list,
        high=[d['high'] for d in data],
        low=[d['low'] for d in data],
        close=closes_list,
        name='RKLB',
        increasing_line_color='#22c55e',
        decreasing_line_color='#ef4444',
        increasing_fillcolor='#22c55e',
        decreasing_fillcolor='#ef4444',
        whiskerwidth=0.5,
        showlegend=False,
        hoverinfo='skip',
    ), row=1, col=1)

    # ── Volume ──
    colors_vol = ['#22c55e' if data[i]['close'] >= data[i]['open'] else '#ef4444' for i in range(n)]
    fig.add_trace(go.Bar(
        x=dates,
        y=[d['volume'] for d in data],
        marker_color=colors_vol,
        opacity=0.4,
        name='Volume',
        showlegend=False,
        hoverinfo='skip',
    ), row=2, col=1)

    # ── Swing pivots (major) ──
    fig.add_trace(go.Scatter(
        x=[dates[h['idx']] for h in highs],
        y=[h['price'] for h in highs],
        mode='markers+text',
        marker=dict(size=8, color='#f87171', symbol='triangle-down'),
        text=[f"H{i+1}" for i in range(len(highs))],
        textposition='top center',
        textfont=dict(size=8, color='#f87171'),
        showlegend=False,
        hoverinfo='skip',
    ), row=1, col=1)

    fig.add_trace(go.Scatter(
        x=[dates[l['idx']] for l in lows],
        y=[l['price'] for l in lows],
        mode='markers+text',
        marker=dict(size=8, color='#4ade80', symbol='triangle-up'),
        text=[f"L{i+1}" for i in range(len(lows))],
        textposition='bottom center',
        textfont=dict(size=8, color='#4ade80'),
        showlegend=False,
        hoverinfo='skip',
    ), row=1, col=1)

    # ── Micro pivots ──
    if micro_highs:
        fig.add_trace(go.Scatter(
            x=[dates[h['idx']] for h in micro_highs],
            y=[h['price'] for h in micro_highs],
            mode='markers',
            marker=dict(size=5, color='#fbbf24', symbol='diamond'),
            showlegend=False,
            hoverinfo='skip',
        ), row=1, col=1)

    if micro_lows:
        fig.add_trace(go.Scatter(
            x=[dates[l['idx']] for l in micro_lows],
            y=[l['price'] for l in micro_lows],
            mode='markers',
            marker=dict(size=5, color='#a78bfa', symbol='diamond'),
            showlegend=False,
            hoverinfo='skip',
        ), row=1, col=1)

    # ── Global trendlines (regression through ALL highs / ALL lows) ──
    if len(highs) >= 2:
        h_idxs = [h['idx'] for h in highs]
        h_prices = [h['price'] for h in highs]
        n_h = len(h_idxs)
        mean_x = sum(h_idxs) / n_h
        mean_y = sum(h_prices) / n_h
        ss_xx = sum((x - mean_x)**2 for x in h_idxs)
        ss_xy = sum((x - mean_x) * (y - mean_y) for x, y in zip(h_idxs, h_prices))
        slope_h = ss_xy / ss_xx if ss_xx else 0
        intercept_h = mean_y - slope_h * mean_x
        # Draw from first high to last bar
        x_start, x_end = h_idxs[0], n - 1
        fig.add_trace(go.Scatter(
            x=[dates[x_start], dates[x_end]],
            y=[intercept_h + slope_h * x_start, intercept_h + slope_h * x_end],
            mode='lines',
            line=dict(color='rgba(248,113,113,0.9)', width=3, dash='solid'),
            showlegend=False,
            hoverinfo='skip',
        ), row=1, col=1)

    if len(lows) >= 2:
        l_idxs = [l['idx'] for l in lows]
        l_prices = [l['price'] for l in lows]
        n_l = len(l_idxs)
        mean_x = sum(l_idxs) / n_l
        mean_y = sum(l_prices) / n_l
        ss_xx = sum((x - mean_x)**2 for x in l_idxs)
        ss_xy = sum((x - mean_x) * (y - mean_y) for x, y in zip(l_idxs, l_prices))
        slope_l = ss_xy / ss_xx if ss_xx else 0
        intercept_l = mean_y - slope_l * mean_x
        x_start, x_end = l_idxs[0], n - 1
        fig.add_trace(go.Scatter(
            x=[dates[x_start], dates[x_end]],
            y=[intercept_l + slope_l * x_start, intercept_l + slope_l * x_end],
            mode='lines',
            line=dict(color='rgba(74,222,128,0.9)', width=3, dash='solid'),
            showlegend=False,
            hoverinfo='skip',
        ), row=1, col=1)

    # ── Major cascade trendlines ──
    for line in r_lines:
        ext_idx = min(n - 1, line['p2_idx'] + 15) if not line['broken'] else min(n - 1, line['break_idx'])
        x_vals = [dates[line['p1_idx']], dates[line['p2_idx']], dates[ext_idx]]
        y_vals = [
            line['p1_price'],
            line['p2_price'],
            line['p1_price'] + line['slope'] * (ext_idx - line['p1_idx'])
        ]
        fig.add_trace(go.Scatter(
            x=x_vals, y=y_vals,
            mode='lines',
            line=dict(
                color='rgba(248,113,113,0.7)' if not line['broken'] else 'rgba(248,113,113,0.25)',
                width=2 if not line['broken'] else 1,
                dash='solid' if not line['broken'] else 'dot'
            ),
            showlegend=False,
            hoverinfo='skip',
        ), row=1, col=1)

    for line in s_lines:
        ext_idx = min(n - 1, line['p2_idx'] + 15) if not line['broken'] else min(n - 1, line['break_idx'])
        x_vals = [dates[line['p1_idx']], dates[line['p2_idx']], dates[ext_idx]]
        y_vals = [
            line['p1_price'],
            line['p2_price'],
            line['p1_price'] + line['slope'] * (ext_idx - line['p1_idx'])
        ]
        fig.add_trace(go.Scatter(
            x=x_vals, y=y_vals,
            mode='lines',
            line=dict(
                color='rgba(74,222,128,0.7)' if not line['broken'] else 'rgba(74,222,128,0.25)',
                width=2 if not line['broken'] else 1,
                dash='solid' if not line['broken'] else 'dot'
            ),
            showlegend=False,
            hoverinfo='skip',
        ), row=1, col=1)

    # ── Micro cascade trendlines (all visible) ──
    for line in mr_lines:
        ext_idx = min(n - 1, line['p2_idx'] + 8) if not line['broken'] else min(n - 1, line['break_idx'] if line['break_idx'] else line['p2_idx'] + 3)
        x_vals = [dates[line['p1_idx']], dates[line['p2_idx']], dates[ext_idx]]
        y_vals = [
            line['p1_price'],
            line['p2_price'],
            line['p1_price'] + line['slope'] * (ext_idx - line['p1_idx'])
        ]
        fig.add_trace(go.Scatter(
            x=x_vals, y=y_vals,
            mode='lines',
            line=dict(color='rgba(251,191,36,0.5)', width=1.5, dash='dash'),
            showlegend=False,
            hoverinfo='skip',
        ), row=1, col=1)

    for line in ms_lines:
        ext_idx = min(n - 1, line['p2_idx'] + 8) if not line['broken'] else min(n - 1, line['break_idx'] if line['break_idx'] else line['p2_idx'] + 3)
        x_vals = [dates[line['p1_idx']], dates[line['p2_idx']], dates[ext_idx]]
        y_vals = [
            line['p1_price'],
            line['p2_price'],
            line['p1_price'] + line['slope'] * (ext_idx - line['p1_idx'])
        ]
        fig.add_trace(go.Scatter(
            x=x_vals, y=y_vals,
            mode='lines',
            line=dict(color='rgba(167,139,250,0.5)', width=1.5, dash='dash'),
            showlegend=False,
            hoverinfo='skip',
        ), row=1, col=1)

    # ── Annotations: S/R levels on the right edge ──
    annotations = []
    last_close = data[-1]['close']

    # Collect all active levels near price (within 30%) for annotation
    all_levels = []
    for line in r_lines:
        if not line['broken'] and abs(line['distance_pct']) < 30:
            all_levels.append((line['current_line_price'], line['label'], '#f87171', 'resistance'))
    for line in s_lines:
        if not line['broken'] and abs(line['distance_pct']) < 30:
            all_levels.append((line['current_line_price'], line['label'], '#4ade80', 'support'))
    for line in mr_lines:
        if not line['broken'] and abs(line['distance_pct']) < 20:
            all_levels.append((line['current_line_price'], f"m{line['label']}", '#fbbf24', 'micro_r'))
    for line in ms_lines:
        if not line['broken'] and abs(line['distance_pct']) < 20:
            all_levels.append((line['current_line_price'], f"m{line['label']}", '#a78bfa', 'micro_s'))

    # Add current price
    all_levels.append((last_close, f"Prix {cur}{last_close:.2f}", '#818cf8', 'price'))

    # Sort by price descending
    all_levels.sort(key=lambda x: -x[0])

    # Add as y-axis annotations on the right
    for price, label, color, kind in all_levels:
        is_price = kind == 'price'
        annotations.append(dict(
            x=1.0, xref='paper',
            y=price, yref='y',
            text=f"<b>{label}</b> {cur}{price:.0f}" if not is_price else f"<b>▶ {cur}{price:.2f}</b>",
            showarrow=False,
            font=dict(size=10 if not is_price else 11, color=color),
            xanchor='left',
            bgcolor='rgba(15,17,23,0.8)' if not is_price else 'rgba(129,140,248,0.15)',
            bordercolor=color if is_price else 'rgba(0,0,0,0)',
            borderwidth=1 if is_price else 0,
            borderpad=2,
        ))

        # Add horizontal line across chart for active levels near price
        if abs((price - last_close) / last_close * 100) < 15 and not is_price:
            fig.add_hline(
                y=price, row=1, col=1,
                line=dict(color=color, width=0.5, dash='dot'),
                opacity=0.3,
            )

    # ── Layout ──
    fig.update_layout(
        title=dict(
            text='RKLB — Tori Cascade Trendlines',
            font=dict(size=18),
        ),
        template='plotly_dark',
        paper_bgcolor='#0f1117',
        plot_bgcolor='#13151f',
        font=dict(family='Inter, system-ui, sans-serif', size=12, color='#e8eaf0'),
        xaxis_rangeslider_visible=False,
        xaxis2_rangeslider_visible=False,
        height=750,
        margin=dict(l=50, r=120, t=50, b=30),
        showlegend=False,
        hovermode=False,
        annotations=annotations,
    )

    # Zoom buttons
    zoom_date = dates[zoom_start] if zoom_start < n else dates[-20]
    fig.update_layout(
        updatemenus=[
            dict(
                type='buttons',
                direction='right',
                x=0.5, y=1.05,
                xanchor='center',
                buttons=[
                    dict(label='Vue complète',
                         method='relayout',
                         args=[{'xaxis.range': [dates[0], dates[-1]]}]),
                    dict(label='Zoom micro',
                         method='relayout',
                         args=[{'xaxis.range': [zoom_date, dates[-1]]}]),
                ],
                font=dict(size=11),
                bgcolor='#1e2231',
                bordercolor='#2a2f3e',
            )
        ]
    )

    fig.update_xaxes(
        gridcolor='#1e2231', zerolinecolor='#1e2231',
        type='category',
        tickangle=-45, tickfont=dict(size=9),
        nticks=20,
    )
    fig.update_yaxes(
        gridcolor='#1e2231', zerolinecolor='#1e2231',
        tickprefix=currency, tickfont=dict(size=10),
    )
    fig.update_yaxes(title_text='Volume', row=2, col=1, tickprefix='')

    return fig


# ──────────────────────────────────────────────
# Generate setup JSON for the dashboard
# ──────────────────────────────────────────────
def build_setup_json(r_lines, s_lines, mr_lines, ms_lines, data):
    """Create a JSON summary of the setup for the dashboard."""
    last_close = data[-1]['close']

    active_r = [l for l in r_lines if not l['broken'] and abs(l['distance_pct']) < 15]
    active_s = [l for l in s_lines if not l['broken'] and abs(l['distance_pct']) < 15]
    active_mr = [l for l in mr_lines if not l['broken'] and abs(l['distance_pct']) < 15]
    active_ms = [l for l in ms_lines if not l['broken'] and abs(l['distance_pct']) < 15]

    # Find convergence (pennant)
    convergence = None
    if active_mr and active_ms:
        # Take the last micro resistance and last micro support
        last_r = active_mr[-1] if active_mr else None
        last_s = active_ms[-1] if active_ms else None
        if last_r and last_s and last_r['slope'] < 0 and last_s['slope'] > 0:
            # They converge — find where
            # r: y = r_price + r_slope * (x - r_idx)
            # s: y = s_price + s_slope * (x - s_idx)
            # Solve: r_price + r_slope*(x-r_idx) = s_price + s_slope*(x-s_idx)
            denom = last_s['slope'] - last_r['slope']
            if abs(denom) > 0.001:
                x_cross = (last_r['p1_price'] - last_s['p1_price'] + last_s['slope'] * last_s['p1_idx'] - last_r['slope'] * last_r['p1_idx']) / denom
                y_cross = last_r['p1_price'] + last_r['slope'] * (x_cross - last_r['p1_idx'])
                bars_to_cross = x_cross - (len(data) - 1)
                if 0 < bars_to_cross < 10:
                    convergence = {
                        'type': 'pennant',
                        'apex_idx': round(x_cross, 1),
                        'apex_price': round(y_cross, 2),
                        'bars_away': round(bars_to_cross, 1),
                        'r_label': last_r['label'],
                        's_label': last_s['label'],
                    }

    setup = {
        'last_close': last_close,
        'last_date': data[-1]['date'],
        'major_resistances': [{'label': l['label'], 'price': l['current_line_price'], 'dist': l['distance_pct'], 'broken': l['broken']} for l in r_lines],
        'major_supports': [{'label': l['label'], 'price': l['current_line_price'], 'dist': l['distance_pct'], 'broken': l['broken']} for l in s_lines],
        'micro_resistances': [{'label': l['label'], 'price': l['current_line_price'], 'dist': l['distance_pct'], 'broken': l['broken']} for l in mr_lines],
        'micro_supports': [{'label': l['label'], 'price': l['current_line_price'], 'dist': l['distance_pct'], 'broken': l['broken']} for l in ms_lines],
        'convergence': convergence,
    }
    return setup


# ──────────────────────────────────────────────
# Update data.js (dashboard SVG chart)
# ──────────────────────────────────────────────
def update_data_js(data_js_path, highs, lows, r_lines, s_lines, data, setup, eur_rate=1.0):
    """Update the zigzag_pivots section in data.js with cascade trendlines.
    Prices in highs/lows/lines are in EUR; data.js OHLCV is in USD,
    so we convert back to USD by multiplying by eur_rate."""
    with open(data_js_path, 'r') as f:
        content = f.read()

    r = eur_rate  # multiply EUR prices by this to get USD

    # Build new zigzag_pivots JSON block (back to USD for data.js compatibility)
    swing_highs_json = json.dumps(
        [{"idx": h['idx'], "price": round(h['price'] * r, 2), "date": h['date']} for h in highs],
        indent=12
    )
    swing_lows_json = json.dumps(
        [{"idx": l['idx'], "price": round(l['price'] * r, 2), "date": l['date']} for l in lows],
        indent=12
    )

    # Build trendlines for the dashboard (keep only the most relevant ones near price)
    dashboard_trendlines = []
    for line in r_lines:
        if abs(line['distance_pct']) < 50:  # Only lines within 50% of current price
            name = line['label']
            if line['broken']:
                name += " (cassé)"
            dashboard_trendlines.append({
                "type": "resistance",
                "label": name,
                "from_idx": line['p1_idx'],
                "from_price": round(line['p1_price'] * r, 2),
                "to_idx": line['p2_idx'],
                "to_price": round(line['p2_price'] * r, 2),
                "touches": 2,
                "grade": "A" if not line['broken'] else "B",
                "broken": line['broken'],
                "extend": not line['broken'],
                "current_price": round(line['current_line_price'] * r, 2),
                "distance_pct": line['distance_pct'],
                "note": f"Cascade {name}"
            })

    for line in s_lines:
        if abs(line['distance_pct']) < 50:
            name = line['label']
            if line['broken']:
                name += " (cassé)"
            dashboard_trendlines.append({
                "type": "support",
                "label": name,
                "from_idx": line['p1_idx'],
                "from_price": round(line['p1_price'] * r, 2),
                "to_idx": line['p2_idx'],
                "to_price": round(line['p2_price'] * r, 2),
                "touches": 2,
                "grade": "A" if not line['broken'] else "B",
                "broken": line['broken'],
                "extend": not line['broken'],
                "current_price": round(line['current_line_price'] * r, 2),
                "distance_pct": line['distance_pct'],
                "note": f"Cascade {name}"
            })

    trendlines_json = json.dumps(dashboard_trendlines, indent=10)

    # Build setup block
    conv = setup.get('convergence')
    last_close = data[-1]['close']

    # Find nearest active resistance and support for setup
    active_r = [l for l in r_lines if not l['broken'] and abs(l['distance_pct']) < 20]
    active_s = [l for l in s_lines if not l['broken'] and abs(l['distance_pct']) < 50]
    nearest_r = min(active_r, key=lambda x: abs(x['distance_pct'])) if active_r else None
    nearest_s = min(active_s, key=lambda x: abs(x['distance_pct'])) if active_s else None

    # Convert setup prices to USD for data.js
    r_price_usd = round(nearest_r['current_line_price'] * r, 2) if nearest_r else 0
    s_price_usd = round(nearest_s['current_line_price'] * r, 2) if nearest_s else 0
    last_close_usd = round(last_close * r, 2)

    setup_obj = {
        "type": "cascade_pennant" if conv else "cascade_trend",
        "bias": "bearish" if (nearest_r and nearest_r['distance_pct'] < 0 and abs(nearest_r['distance_pct']) < 10) else "neutral",
        "action_line": nearest_r['label'] if nearest_r else "—",
        "action_line_price": r_price_usd,
        "safety_line_price": s_price_usd,
    }
    if conv:
        setup_obj["apex_idx"] = conv['apex_idx']
        setup_obj["apex_price"] = round(conv['apex_price'] * r, 2)
        trigger_up_usd = round(r_price_usd * 1.01, 2)
        trigger_down_usd = round(s_price_usd * 0.99, 2)
        setup_obj["break_up"] = {"trigger": f"Close > €{round(r_price_usd/r*1.01,2)}", "stop": s_price_usd, "target_1r": round(trigger_up_usd * 1.1, 2)}
        setup_obj["bounce_down"] = {"trigger": f"Rejet à {nearest_r['label']} ~€{nearest_r['current_line_price']:.0f}" if nearest_r else "—", "entry": last_close_usd, "stop": trigger_up_usd, "target": s_price_usd}

    setup_json = json.dumps(setup_obj, indent=10)

    # Replace the zigzag_pivots block in data.js
    # Pattern: from "zigzag_pivots": { ... to the closing of the setup block
    pattern = r'("zigzag_pivots"\s*:\s*\{)(.*?)(\},\s*"checklist")'
    replacement_block = f'''"zigzag_pivots": {{
          "swing_highs": {swing_highs_json},
          "swing_lows": {swing_lows_json},
          "trendlines": {trendlines_json},
          "setup": {setup_json}
        }},
        "checklist"'''

    new_content = re.sub(pattern, lambda m: replacement_block, content, flags=re.DOTALL)

    if new_content == content:
        print("⚠️  Could not find zigzag_pivots block in data.js — skipping update")
        return False

    with open(data_js_path, 'w') as f:
        f.write(new_content)
    return True


# ──────────────────────────────────────────────
# Main
# ──────────────────────────────────────────────
def main():
    parser = argparse.ArgumentParser(description='Tori Cascade Trendlines — Plotly chart generator')
    parser.add_argument('--csv', default='data/daily/rklb_daily.csv', help='Path to OHLCV CSV')
    parser.add_argument('--out', default='docs/tori_cascade.html', help='Output HTML path')
    parser.add_argument('--json', default='data/analyses/tori_cascade_setup.json', help='Output JSON setup path')
    parser.add_argument('--rate', type=float, default=1.05, help='EUR/USD rate for conversion (default: 1.05)')
    args = parser.parse_args()

    # Resolve paths relative to repo root
    script_dir = os.path.dirname(os.path.abspath(__file__))
    repo_root = os.path.dirname(script_dir)
    csv_path = os.path.join(repo_root, args.csv) if not os.path.isabs(args.csv) else args.csv
    out_path = os.path.join(repo_root, args.out) if not os.path.isabs(args.out) else args.out
    json_path = os.path.join(repo_root, args.json) if not os.path.isabs(args.json) else args.json

    eur_rate = args.rate
    currency = '€'
    print(f"EUR/USD rate: {eur_rate}")

    # Load data (converted to EUR)
    data = load_ohlcv(csv_path, eur_rate=eur_rate)
    n = len(data)
    print(f"Loaded {n} bars: {data[0]['date']} -> {data[-1]['date']}")
    print(f"Last close: €{data[-1]['close']:.2f}")

    # ── Major zigzag ──
    highs, lows = zigzag(data, lookback=5, threshold_pct=8.0)
    print(f"\nMajor pivots: {len(highs)} highs, {len(lows)} lows")
    for h in highs:
        print(f"  H idx={h['idx']:3d}  ${h['price']:7.2f}  {h['date']}")
    for l in lows:
        print(f"  L idx={l['idx']:3d}  ${l['price']:7.2f}  {l['date']}")

    # ── Major cascade ──
    r_lines = build_cascade(highs, True, data, n - 1)
    s_lines = build_cascade(lows, False, data, n - 1)
    print(f"\nMajor cascade: {len(r_lines)} R lines, {len(s_lines)} S lines")

    # ── Micro zoom ──
    # Start micro from the last third of the data to capture enough structure
    zoom_start = max(0, n - 30)
    # If we have a major pivot in that zone, start a few bars before it
    pivots_in_zone = [h['idx'] for h in highs if h['idx'] >= zoom_start] + [l['idx'] for l in lows if l['idx'] >= zoom_start]
    if pivots_in_zone:
        zoom_start = max(0, min(pivots_in_zone) - 3)
    print(f"\nMicro zoom from idx {zoom_start} ({data[zoom_start]['date']})")

    micro_highs, micro_lows = zigzag_micro(data, zoom_start, lookback=1, threshold_pct=3.0)
    print(f"Micro pivots: {len(micro_highs)} highs, {len(micro_lows)} lows")

    mr_lines = build_cascade(micro_highs, True, data, n - 1)
    ms_lines = build_cascade(micro_lows, False, data, n - 1)
    print(f"Micro cascade: {len(mr_lines)} r lines, {len(ms_lines)} s lines")

    # ── Build chart ──
    fig = build_chart(data, highs, lows, r_lines, s_lines, micro_highs, micro_lows, mr_lines, ms_lines, zoom_start, currency=currency)

    # ── Write HTML ──
    os.makedirs(os.path.dirname(out_path), exist_ok=True)
    fig.write_html(
        out_path,
        include_plotlyjs='cdn',
        full_html=True,
        config={
            'displayModeBar': True,
            'modeBarButtonsToRemove': ['lasso2d', 'select2d'],
            'displaylogo': False,
            'responsive': True,
        }
    )
    print(f"\n✅ Chart saved to {out_path}")

    # ── Write setup JSON ──
    setup = build_setup_json(r_lines, s_lines, mr_lines, ms_lines, data)
    os.makedirs(os.path.dirname(json_path), exist_ok=True)
    with open(json_path, 'w') as f:
        json.dump(setup, f, indent=2)
    print(f"✅ Setup JSON saved to {json_path}")

    # ── Update data.js for dashboard SVG chart ──
    data_js_path = os.path.join(repo_root, 'docs', 'js', 'data.js')
    if os.path.exists(data_js_path):
        ok = update_data_js(data_js_path, highs, lows, r_lines, s_lines, data, setup, eur_rate=eur_rate)
        if ok:
            print(f"✅ data.js updated (tori zigzag_pivots section)")
    else:
        print(f"⚠️  data.js not found at {data_js_path}")

    # ── Summary ──
    print(f"\n{'='*60}")
    print(f"TORI CASCADE SUMMARY")
    print(f"{'='*60}")
    for l in r_lines:
        status = "BROKEN" if l['broken'] else "ACTIVE"
        print(f"  {l['label']:4s} [{status:6s}] {l['p1_date']} -> {l['p2_date']}  ext=${l['ext_price']:7.2f} ({l['distance_pct']:+.1f}%)")
    for l in s_lines:
        status = "BROKEN" if l['broken'] else "ACTIVE"
        print(f"  {l['label']:4s} [{status:6s}] {l['p1_date']} -> {l['p2_date']}  ext=${l['ext_price']:7.2f} ({l['distance_pct']:+.1f}%)")

    if setup.get('convergence'):
        c = setup['convergence']
        print(f"\n  ⚠️  PENNANT: {c['r_label']} / {c['s_label']} convergent @ ${c['apex_price']} dans ~{c['bars_away']} bars")


if __name__ == '__main__':
    main()
