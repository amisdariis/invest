// ═══════════════════════════════════════════════════════════
// RKLB Dashboard — charts.js
// Fonctions de dessin SVG (ne change jamais)
// ═══════════════════════════════════════════════════════════

const ns = 'http://www.w3.org/2000/svg';

function el(tag, attrs) {
  const e = document.createElementNS(ns, tag);
  for (const [k, v] of Object.entries(attrs)) e.setAttribute(k, String(v));
  return e;
}

function polyline(svg, pts, stroke, w, dash) {
  const d = pts.filter(p => p[1] !== null).map((p, i) => (i === 0 ? 'M' : 'L') + p[0] + ' ' + p[1]).join('');
  if (!d) return;
  const p = el('path', { d, fill: 'none', stroke, 'stroke-width': w, 'stroke-linejoin': 'round', 'stroke-linecap': 'round' });
  if (dash) p.setAttribute('stroke-dasharray', dash);
  svg.appendChild(p);
}

function addXLabels(svg, totalH, xS) {
  const months = ['Sept', 'Oct', 'Nov', 'Déc'];
  const monthIdx = [8, 9, 10, 11];
  monthIdx.forEach((m, mi) => {
    const idx = dates.findIndex(d => d.getMonth() === m);
    if (idx >= 0) {
      const t = el('text', { x: xS(idx), y: totalH - 4, 'text-anchor': 'middle', fill: 'var(--muted)', 'font-size': '10' });
      t.textContent = months[mi];
      svg.appendChild(t);
    }
  });
}

// ═══ MEAN REVERSION CHART ═══
function drawMRChart() {
  const svg = document.getElementById('mrChart'); if (!svg) return; svg.innerHTML = '';
  const W = 650, mg = { t: 12, r: 30, b: 85, l: 40 };
  const pH = 180, rH = 60, gap = 10;
  const pw = W - mg.l - mg.r;
  const xS = i => mg.l + (i / (N - 1)) * pw;
  const allP = closes.concat(BB_U.filter(v => v !== null), BB_L.filter(v => v !== null));
  const pMin = Math.min(...allP) * 0.95, pMax = Math.max(...allP) * 1.02;
  const pYS = v => mg.t + pH * (1 - (v - pMin) / (pMax - pMin));
  const rTop = mg.t + pH + gap;
  const rYS = v => rTop + rH * (1 - v / 100);

  // Grid price
  const pStep = Math.ceil((pMax - pMin) / 5);
  for (let v = Math.ceil(pMin); v < pMax; v += pStep) {
    svg.appendChild(el('line', { x1: mg.l, x2: W - mg.r, y1: pYS(v), y2: pYS(v), stroke: 'var(--border)', 'stroke-width': '1' }));
    const t = el('text', { x: mg.l - 4, y: pYS(v) + 3.5, 'text-anchor': 'end', fill: 'var(--muted)', 'font-size': '9' }); t.textContent = '$' + v; svg.appendChild(t);
  }
  // Grid RSI
  [30, 50, 70].forEach(v => {
    svg.appendChild(el('line', { x1: mg.l, x2: W - mg.r, y1: rYS(v), y2: rYS(v), stroke: 'var(--border)', 'stroke-width': '1' }));
    const t = el('text', { x: mg.l - 4, y: rYS(v) + 3.5, 'text-anchor': 'end', fill: 'var(--muted)', 'font-size': '9' }); t.textContent = v; svg.appendChild(t);
  });
  const rl = el('text', { x: mg.l - 4, y: rTop - 4, 'text-anchor': 'end', fill: '#a78bfa', 'font-size': '9', 'font-weight': '600' }); rl.textContent = 'RSI'; svg.appendChild(rl);

  // BB fill
  const bbPts = []; for (let i = 0; i < N; i++) { if (BB_U[i] !== null) bbPts.push({ x: xS(i), u: pYS(BB_U[i]), l: pYS(BB_L[i]) }); }
  if (bbPts.length > 1) {
    let d = 'M' + bbPts[0].x + ' ' + bbPts[0].u;
    for (let i = 1; i < bbPts.length; i++) d += 'L' + bbPts[i].x + ' ' + bbPts[i].u;
    for (let i = bbPts.length - 1; i >= 0; i--) d += 'L' + bbPts[i].x + ' ' + bbPts[i].l;
    d += 'Z'; svg.appendChild(el('path', { d, fill: 'var(--accent)', opacity: '0.06' }));
  }
  polyline(svg, Array.from({ length: N }, (_, i) => [xS(i), BB_U[i] !== null ? pYS(BB_U[i]) : null]), 'var(--down)', 1, '4 3');
  polyline(svg, Array.from({ length: N }, (_, i) => [xS(i), BB_L[i] !== null ? pYS(BB_L[i]) : null]), 'var(--up)', 1, '4 3');
  polyline(svg, Array.from({ length: N }, (_, i) => [xS(i), SMA20[i] !== null ? pYS(SMA20[i]) : null]), 'var(--accent)', 2);
  polyline(svg, Array.from({ length: N }, (_, i) => [xS(i), pYS(closes[i])]), 'var(--fg)', 1.5);
  polyline(svg, Array.from({ length: N }, (_, i) => [xS(i), RSI_ARR[i] !== null ? rYS(RSI_ARR[i]) : null]), '#a78bfa', 1.5);
  svg.appendChild(el('rect', { x: mg.l, y: rYS(70), width: pw, height: rYS(30) - rYS(70), fill: '#a78bfa', opacity: '0.04' }));
  for (let i = 0; i < N; i++) {
    if (RSI_ARR[i] !== null && RSI_ARR[i] < 30) svg.appendChild(el('circle', { cx: xS(i), cy: rYS(RSI_ARR[i]), r: '3', fill: 'var(--up)', opacity: '0.7' }));
    if (RSI_ARR[i] !== null && RSI_ARR[i] > 70) svg.appendChild(el('circle', { cx: xS(i), cy: rYS(RSI_ARR[i]), r: '3', fill: 'var(--down)', opacity: '0.7' }));
  }
  // Last values
  const lc = closes[N - 1], lr = RSI_ARR[N - 1], ls = SMA20[N - 1];
  svg.appendChild(el('circle', { cx: xS(N - 1), cy: pYS(lc), r: '4', fill: 'var(--fg)', stroke: 'var(--surface)', 'stroke-width': '2' }));
  const lt1 = el('text', { x: W - mg.r + 4, y: pYS(lc) + 3.5, fill: 'var(--fg)', 'font-size': '10', 'font-weight': '600' }); lt1.textContent = '$' + lc.toFixed(1); svg.appendChild(lt1);
  if (ls) { const t = el('text', { x: W - mg.r + 4, y: pYS(ls) + 3.5, fill: 'var(--accent)', 'font-size': '9' }); t.textContent = '$' + ls.toFixed(1); svg.appendChild(t); }
  if (lr) { const t = el('text', { x: W - mg.r + 4, y: rYS(lr) + 3.5, fill: '#a78bfa', 'font-size': '10', 'font-weight': '600' }); t.textContent = lr.toFixed(0); svg.appendChild(t); }
  // %B annotation
  if (SMA20[N - 1] && BB_STD[N - 1]) {
    const pctb = ((lc - BB_L[N - 1]) / (BB_U[N - 1] - BB_L[N - 1])).toFixed(2);
    const ann = el('text', { x: xS(N - 3), y: mg.t + 10, fill: 'var(--muted)', 'font-size': '10', 'text-anchor': 'end' });
    ann.textContent = '%B=' + pctb; svg.appendChild(ann);
  }
  addXLabels(svg, rTop + rH + 20, xS);
  svg.setAttribute('viewBox', '0 0 ' + W + ' ' + (mg.t + pH + gap + rH + 20));
}

// ═══ MOMENTUM CHART ═══
function drawMTChart() {
  const svg = document.getElementById('mtChart'); if (!svg) return; svg.innerHTML = '';
  const W = 650, mg = { t: 12, r: 30, b: 20, l: 40 };
  const pH = 160, aH = 50, mH = 50, gap = 8;
  const totalH = mg.t + pH + gap + aH + gap + mH + mg.b;
  const pw = W - mg.l - mg.r;
  const xS = i => mg.l + (i / (N - 1)) * pw;
  const pMin = Math.min(...closes) * 0.95, pMax = Math.max(...closes) * 1.02;
  const pYS = v => mg.t + pH * (1 - (v - pMin) / (pMax - pMin));

  const pStep = Math.ceil((pMax - pMin) / 4);
  for (let v = Math.ceil(pMin); v < pMax; v += pStep) {
    svg.appendChild(el('line', { x1: mg.l, x2: W - mg.r, y1: pYS(v), y2: pYS(v), stroke: 'var(--border)', 'stroke-width': '1' }));
    const t = el('text', { x: mg.l - 4, y: pYS(v) + 3.5, 'text-anchor': 'end', fill: 'var(--muted)', 'font-size': '9' }); t.textContent = '$' + v; svg.appendChild(t);
  }
  // EMA fill
  svg.appendChild(el('path', {
    d: (() => {
      const pts = [];
      for (let i = 0; i < N; i++) { if (EMA9[i] > EMA21[i]) pts.push({ x: xS(i), y9: pYS(EMA9[i]), y21: pYS(EMA21[i]) }); }
      if (pts.length < 2) return '';
      let d = 'M' + pts[0].x + ' ' + pts[0].y9; pts.forEach(p => d += 'L' + p.x + ' ' + p.y9);
      for (let i = pts.length - 1; i >= 0; i--) d += 'L' + pts[i].x + ' ' + pts[i].y21; return d + 'Z';
    })(), fill: '#22d3ee', opacity: '0.06'
  }));
  polyline(svg, Array.from({ length: N }, (_, i) => [xS(i), pYS(EMA9[i])]), '#22d3ee', 1.5);
  polyline(svg, Array.from({ length: N }, (_, i) => [xS(i), pYS(EMA21[i])]), '#f97316', 1.5);
  polyline(svg, Array.from({ length: N }, (_, i) => [xS(i), pYS(closes[i])]), 'var(--fg)', 1.2);
  const lc = closes[N - 1];
  svg.appendChild(el('circle', { cx: xS(N - 1), cy: pYS(lc), r: '4', fill: 'var(--fg)', stroke: 'var(--surface)', 'stroke-width': '2' }));
  const lt1 = el('text', { x: W - mg.r + 4, y: pYS(lc) + 3.5, fill: 'var(--fg)', 'font-size': '10', 'font-weight': '600' }); lt1.textContent = '$' + lc.toFixed(1); svg.appendChild(lt1);

  // ADX panel
  const aTop = mg.t + pH + gap;
  const aYS = v => aTop + aH * (1 - v / 60);
  svg.appendChild(el('line', { x1: mg.l, x2: W - mg.r, y1: aYS(25), y2: aYS(25), stroke: 'var(--border)', 'stroke-width': '1' }));
  const albl = el('text', { x: mg.l - 4, y: aTop - 4, 'text-anchor': 'end', fill: '#a78bfa', 'font-size': '9', 'font-weight': '600' }); albl.textContent = 'ADX'; svg.appendChild(albl);
  polyline(svg, Array.from({ length: N }, (_, i) => [xS(i), aYS(ADX_DATA.adx[i])]), '#a78bfa', 1.5);
  polyline(svg, Array.from({ length: N }, (_, i) => [xS(i), aYS(ADX_DATA.dip[i])]), 'var(--up)', 0.8);
  polyline(svg, Array.from({ length: N }, (_, i) => [xS(i), aYS(ADX_DATA.dim[i])]), 'var(--down)', 0.8);
  for (let i = 0; i < N; i++) { if (ADX_DATA.adx[i] > 25) svg.appendChild(el('circle', { cx: xS(i), cy: aYS(ADX_DATA.adx[i]), r: '1.5', fill: '#a78bfa', opacity: '0.4' })); }
  const ladx = ADX_DATA.adx[N - 1];
  const at = el('text', { x: W - mg.r + 4, y: aYS(ladx) + 3.5, fill: '#a78bfa', 'font-size': '10', 'font-weight': '600' }); at.textContent = ladx.toFixed(0); svg.appendChild(at);

  // MACD panel
  const mTop = aTop + aH + gap;
  const macdVals = MACD_DATA.hist;
  const mMax = Math.max(...macdVals.map(Math.abs)) * 1.2 || 1;
  const mYS = v => mTop + mH / 2 - v / mMax * (mH / 2);
  svg.appendChild(el('line', { x1: mg.l, x2: W - mg.r, y1: mYS(0), y2: mYS(0), stroke: 'var(--border)', 'stroke-width': '1' }));
  const mlbl = el('text', { x: mg.l - 4, y: mTop - 4, 'text-anchor': 'end', fill: '#22d3ee', 'font-size': '9', 'font-weight': '600' }); mlbl.textContent = 'MACD'; svg.appendChild(mlbl);
  const barW = pw / N * 0.7;
  for (let i = 0; i < N; i++) {
    const v = macdVals[i], h = Math.abs(mYS(v) - mYS(0));
    const y = v >= 0 ? mYS(v) : mYS(0);
    svg.appendChild(el('rect', { x: xS(i) - barW / 2, y, width: barW, height: Math.max(h, 1), fill: v >= 0 ? 'var(--up)' : 'var(--down)', opacity: '0.5', rx: '1' }));
  }
  polyline(svg, Array.from({ length: N }, (_, i) => [xS(i), mYS(MACD_DATA.macd[i])]), '#22d3ee', 1.2);
  polyline(svg, Array.from({ length: N }, (_, i) => [xS(i), mYS(MACD_DATA.signal[i])]), '#f97316', 1);
  addXLabels(svg, totalH, xS);
  svg.setAttribute('viewBox', '0 0 ' + W + ' ' + totalH);
}

// ═══ SWING PERFORMANCE CHART ═══
function drawSwingChart() {
  const svg = document.getElementById('swingChartSvg'); if (!svg) return; svg.innerHTML = '';
  const swings = DATA.swings.map(s => ({
    label: 'S#' + s.id + '\n' + s.dates,
    gain: s.gain_eur,
    bonus: s.bonus_parts,
    pru: s.pru_after
  }));
  let cumGain = 0; swings.forEach(s => { cumGain += s.gain; s.cumGain = cumGain; });
  const W = 650, H = 300, mg = { t: 30, r: 60, b: 50, l: 55 }, pw = W - mg.l - mg.r, ph = H - mg.t - mg.b;
  const barW = pw / swings.length, yMax = 10000;
  const yS = v => mg.t + ph * (1 - v / yMax);

  for (let v = 0; v <= yMax; v += 2000) {
    svg.appendChild(el('line', { x1: mg.l, x2: W - mg.r, y1: yS(v), y2: yS(v), stroke: 'var(--border)', 'stroke-width': '1' }));
    const t = el('text', { x: mg.l - 8, y: yS(v) + 4, 'text-anchor': 'end', fill: 'var(--muted)', 'font-size': '10' }); t.textContent = (v / 1000).toFixed(0) + 'K€'; svg.appendChild(t);
  }
  swings.forEach((s, i) => {
    const x = mg.l + i * barW + barW * .1, w = barW * .45;
    const h = Math.max((s.gain / yMax) * ph, 3);
    svg.appendChild(el('rect', { x, y: yS(s.gain), width: w, height: h, rx: 4, fill: 'var(--up)', opacity: .75 }));
    const gl = el('text', { x: x + w / 2, y: yS(s.gain) - 6, 'text-anchor': 'middle', fill: 'var(--up)', 'font-size': '11', 'font-weight': '700' }); gl.textContent = '+' + s.gain.toLocaleString('fr-FR') + '€'; svg.appendChild(gl);
    if (s.bonus > 0) {
      const bx = x + w + 2, bw = barW * .2, bh = Math.max(s.bonus / 150 * ph, 3);
      svg.appendChild(el('rect', { x: bx, y: yS(0) - bh, width: bw, height: bh, rx: 3, fill: 'var(--accent)', opacity: .6 }));
      const bl = el('text', { x: bx + bw / 2, y: yS(0) - bh - 5, 'text-anchor': 'middle', fill: 'var(--accent)', 'font-size': '9', 'font-weight': '600' }); bl.textContent = '+' + s.bonus; svg.appendChild(bl);
    }
    s.label.split('\n').forEach((line, li) => {
      const xl = el('text', { x: mg.l + i * barW + barW / 2, y: H - mg.b + 14 + li * 13, 'text-anchor': 'middle', fill: 'var(--muted)', 'font-size': '10' }); xl.textContent = line; svg.appendChild(xl);
    });
  });
  // Cumulative line
  let lp = ''; const cp = [];
  swings.forEach((s, i) => { const cx = mg.l + i * barW + barW / 2, cy = yS(s.cumGain); cp.push({ x: cx, y: cy, v: s.cumGain }); lp += (cp.length === 1 ? 'M' : 'L') + cx + ' ' + cy; });
  svg.appendChild(el('path', { d: lp, fill: 'none', stroke: 'var(--warn)', 'stroke-width': '2.5', 'stroke-linejoin': 'round' }));
  cp.forEach(p => { svg.appendChild(el('circle', { cx: p.x, cy: p.y, r: '5', fill: 'var(--warn)', stroke: 'var(--surface)', 'stroke-width': '2' })); const cl = el('text', { x: p.x, y: p.y - 10, 'text-anchor': 'middle', fill: 'var(--warn)', 'font-size': '11', 'font-weight': '700' }); cl.textContent = '+' + p.v.toLocaleString('fr-FR') + '€'; svg.appendChild(cl); });
  // PRU line
  const pruMin = 35, pruMax = 58, pruYS = v => mg.t + ph * (1 - (v - pruMin) / (pruMax - pruMin));
  [40, 45, 50, 55].forEach(v => {
    svg.appendChild(el('line', { x1: W - mg.r, x2: W - mg.r + 5, y1: pruYS(v), y2: pruYS(v), stroke: 'var(--down)', 'stroke-width': '1', opacity: .5 }));
    const t = el('text', { x: W - mg.r + 8, y: pruYS(v) + 3.5, 'text-anchor': 'start', fill: 'var(--down)', 'font-size': '9', opacity: .7 }); t.textContent = v + '€'; svg.appendChild(t);
  });
  let pp = ''; const ppts = [];
  swings.forEach((s, i) => { const cx = mg.l + i * barW + barW / 2, cy = pruYS(s.pru); ppts.push({ x: cx, y: cy, v: s.pru }); pp += (i === 0 ? 'M' : 'L') + cx + ' ' + cy; });
  svg.appendChild(el('path', { d: pp, fill: 'none', stroke: 'var(--down)', 'stroke-width': '2', 'stroke-dasharray': '6 3', opacity: .7 }));
  ppts.forEach(p => { svg.appendChild(el('circle', { cx: p.x, cy: p.y, r: '4', fill: 'var(--down)', stroke: 'var(--surface)', 'stroke-width': '2' })); const pl = el('text', { x: p.x, y: p.y + 14, 'text-anchor': 'middle', fill: 'var(--down)', 'font-size': '10', 'font-weight': '600', opacity: .8 }); pl.textContent = '€' + p.v.toFixed(0); svg.appendChild(pl); });
}

// ═══ TORI TRENDLINE CHART ═══
function drawToriChart() {
  const svg = document.getElementById('toriChart'); if (!svg) return; svg.innerHTML = '';
  const W = 650, mg = { t: 12, r: 30, b: 20, l: 40 };
  const pH = 240;
  const totalH = mg.t + pH + mg.b;
  const pw = W - mg.l - mg.r;
  const xS = i => mg.l + (i / (N - 1)) * pw;
  const pMin = Math.min(...closes) * 0.92, pMax = Math.max(...closes) * 1.04;
  const pYS = v => mg.t + pH * (1 - (v - pMin) / (pMax - pMin));
  const pStep = Math.ceil((pMax - pMin) / 5);
  for (let v = Math.ceil(pMin); v < pMax; v += pStep) {
    svg.appendChild(el('line', { x1: mg.l, x2: W - mg.r, y1: pYS(v), y2: pYS(v), stroke: 'var(--border)', 'stroke-width': '1' }));
    const t = el('text', { x: mg.l - 4, y: pYS(v) + 3.5, 'text-anchor': 'end', fill: 'var(--muted)', 'font-size': '9' }); t.textContent = '$' + v; svg.appendChild(t);
  }
  const S50 = sma(closes, 50);
  polyline(svg, Array.from({ length: N }, (_, i) => [xS(i), SMA20[i] !== null ? pYS(SMA20[i]) : null]), 'var(--accent)', 1.5);
  polyline(svg, Array.from({ length: N }, (_, i) => [xS(i), S50[i] !== null ? pYS(S50[i]) : null]), 'var(--warn)', 1.5);
  polyline(svg, Array.from({ length: N }, (_, i) => [xS(i), pYS(closes[i])]), 'var(--fg)', 1.5);

  // ── ZIGZAG PIVOTS & TRENDLINES ──
  const zz = DATA.algo.strategies.tori_trendline.zigzag_pivots;
  if (zz) {
    // Draw zigzag line connecting all pivots in order
    const allPivots = [
      ...(zz.swing_highs || []).map(p => ({ ...p, type: 'high' })),
      ...(zz.swing_lows || []).map(p => ({ ...p, type: 'low' }))
    ].sort((a, b) => a.idx - b.idx);

    // Zigzag connecting line (thin, grey)
    if (allPivots.length > 1) {
      const zzPts = allPivots.map(p => [xS(p.idx), pYS(p.price)]);
      polyline(svg, zzPts, 'var(--muted)', 0.8);
    }

    // Pivot markers — diamonds for highs, triangles for lows
    (zz.swing_highs || []).forEach(p => {
      if (p.idx >= N) return;
      const cx = xS(p.idx), cy = pYS(p.price);
      svg.appendChild(el('polygon', {
        points: `${cx},${cy-6} ${cx+4},${cy} ${cx},${cy+6} ${cx-4},${cy}`,
        fill: 'var(--down)', stroke: 'var(--surface)', 'stroke-width': '1.5', opacity: '0.9'
      }));
    });
    (zz.swing_lows || []).forEach(p => {
      if (p.idx >= N) return;
      const cx = xS(p.idx), cy = pYS(p.price);
      svg.appendChild(el('polygon', {
        points: `${cx},${cy+6} ${cx+5},${cy-3} ${cx-5},${cy-3}`,
        fill: 'var(--up)', stroke: 'var(--surface)', 'stroke-width': '1.5', opacity: '0.9'
      }));
    });

    // Draw trendlines (extended to right edge)
    (zz.trendlines || []).forEach(tl => {
      const isRes = tl.type === 'resistance';
      const isBroken = tl.broken;
      const color = isBroken ? 'var(--muted)' : (isRes ? 'var(--down)' : 'var(--up)');
      const x1 = xS(tl.from_idx), y1 = pYS(tl.from_price);
      const x2 = xS(tl.to_idx), y2 = pYS(tl.to_price);

      // Draw the defined segment
      const lineAttrs = { x1, y1, x2, y2, stroke: color, 'stroke-width': isBroken ? '1.5' : '2', opacity: isBroken ? '0.5' : '0.85' };
      if (isBroken) lineAttrs['stroke-dasharray'] = '4 4';
      svg.appendChild(el('line', lineAttrs));

      // Extend to right edge (dashed)
      if (tl.extend && tl.to_idx < N - 1) {
        const slope = (tl.to_price - tl.from_price) / (tl.to_idx - tl.from_idx);
        const extPrice = tl.to_price + slope * (N - 1 - tl.to_idx);
        if (extPrice > pMin && extPrice < pMax) {
          svg.appendChild(el('line', {
            x1: x2, y1: y2,
            x2: xS(N - 1), y2: pYS(extPrice),
            stroke: color, 'stroke-width': '1.5', 'stroke-dasharray': '6 3', opacity: '0.4'
          }));
        }
      }

      // Label with grade + touches
      const lblX = xS(tl.from_idx) - 2;
      const lblY = pYS(tl.from_price) + (isRes ? -8 : 14);
      const grade = tl.grade ? ' ' + tl.grade : '';
      const touches = tl.touches ? ' (' + tl.touches + 't)' : '';
      const brokenTag = isBroken ? ' ✕' : '';
      const lt = el('text', { x: lblX, y: lblY, fill: color, 'font-size': '8', 'font-weight': '600', opacity: '0.85' });
      lt.textContent = tl.label + grade + touches + brokenTag;
      svg.appendChild(lt);

      // Current price level indicator on right edge
      if (tl.current_price && !isBroken) {
        const cyp = pYS(tl.current_price);
        if (cyp > mg.t && cyp < mg.t + pH) {
          svg.appendChild(el('line', {
            x1: xS(N - 1), y1: cyp, x2: xS(N - 1) + 6, y2: cyp,
            stroke: color, 'stroke-width': '2', opacity: '0.7'
          }));
          const pt = el('text', { x: xS(N - 1) + 8, y: cyp + 3, fill: color, 'font-size': '8', 'font-weight': '600', opacity: '0.7' });
          pt.textContent = '$' + tl.current_price.toFixed(0);
          svg.appendChild(pt);
        }
      }
    });

    // Draw setup zone (triangle apex) if present
    const setup = zz.setup;
    if (setup && setup.apex_idx && setup.apex_price) {
      const ax = xS(Math.min(setup.apex_idx, N - 1));
      const ay = pYS(setup.apex_price);
      // Vertical dashed line at apex
      svg.appendChild(el('line', {
        x1: ax, y1: mg.t, x2: ax, y2: mg.t + pH,
        stroke: 'var(--warn)', 'stroke-width': '1', 'stroke-dasharray': '3 3', opacity: '0.6'
      }));
      const at = el('text', { x: ax, y: mg.t + 8, fill: 'var(--warn)', 'font-size': '8', 'font-weight': '600', 'text-anchor': 'middle', opacity: '0.8' });
      at.textContent = '▲ APEX';
      svg.appendChild(at);
    }
  }

  // ── BACKTEST TRADES ──
  const trades = DATA.algo.strategies.tori_trendline.trades_chart || [];
  function findIdx(price) {
    let best = -1, bestD = 999;
    for (let i = 0; i < N; i++) { const d = Math.abs(closes[i] - price); if (d < bestD) { bestD = d; best = i; } }
    return best;
  }
  trades.forEach(tr => {
    const ei = findIdx(tr.entryP), xi = findIdx(tr.exitP);
    if (ei < 0 || xi < 0) return;
    const col = tr.win ? 'var(--up)' : 'var(--down)';
    svg.appendChild(el('line', { x1: xS(ei), y1: pYS(tr.entryP), x2: xS(xi), y2: pYS(tr.exitP), stroke: col, 'stroke-width': '1.5', 'stroke-dasharray': '4 2', opacity: '0.6' }));
    svg.appendChild(el('circle', { cx: xS(ei), cy: pYS(tr.entryP), r: '5', fill: tr.dir === 'long' ? 'var(--up)' : 'var(--down)', stroke: 'var(--surface)', 'stroke-width': '2' }));
    svg.appendChild(el('circle', { cx: xS(xi), cy: pYS(tr.exitP), r: '4', fill: col, stroke: 'var(--surface)', 'stroke-width': '2' }));
    const lbl = el('text', { x: xS(xi) + 8, y: pYS(tr.exitP) + 3, fill: col, 'font-size': '9', 'font-weight': '600' }); lbl.textContent = tr.pnl; svg.appendChild(lbl);
    svg.appendChild(el('line', { x1: xS(ei) - 10, y1: pYS(tr.sl), x2: xS(ei) + 10, y2: pYS(tr.sl), stroke: 'var(--down)', 'stroke-width': '1', 'stroke-dasharray': '2 2', opacity: '0.5' }));
  });

  const lc = closes[N - 1];
  svg.appendChild(el('circle', { cx: xS(N - 1), cy: pYS(lc), r: '4', fill: 'var(--fg)', stroke: 'var(--surface)', 'stroke-width': '2' }));
  const lt = el('text', { x: W - mg.r + 4, y: pYS(lc) + 3.5, fill: 'var(--fg)', 'font-size': '10', 'font-weight': '600' }); lt.textContent = '$' + lc.toFixed(1); svg.appendChild(lt);
  addXLabels(svg, totalH, xS);
  svg.setAttribute('viewBox', '0 0 ' + W + ' ' + totalH);
}
