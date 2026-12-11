// ═══════════════════════════════════════════════════════════
// RKLB Dashboard — app.js
// UI : DOM rendering, tabs, simulateur, init (ne change jamais)
// ═══════════════════════════════════════════════════════════

// ── Helpers ──
function fmtEur(n) {
  const s = n < 0 ? '−' : n > 0 ? '+' : '';
  return s + Math.abs(n).toLocaleString('fr-FR', { minimumFractionDigits: 0, maximumFractionDigits: 0 }) + ' €';
}

// ── Render dynamic content from DATA ──
function renderFromData() {
  const D = DATA;
  const pos = D.position;

  // Banner
  const banner = document.getElementById('swingBanner');
  if (pos.status === 'closed') {
    banner.style.background = 'var(--up-wash)';
    banner.style.border = '1px solid var(--up)';
    banner.innerHTML = `<div style="font-size:18px">✅</div><div>
      <div class="swing-banner-title" style="color:var(--up)">${D.position.last_swing ? 'SWING #' + pos.last_swing.id + ' CLÔTURÉ — ' + pos.shares + ' parts rachetées' : 'Position sans swing actif'}</div>
      <div class="swing-banner-sub">${pos.last_swing ? 'Rachat ' + pos.last_swing.buy_shares + ' × €' + pos.last_swing.buy_price_eur.toFixed(2).replace('.', ',') + ' le ' + pos.last_swing.buy_date.slice(5).replace('-', '/') + ' · +€' + pos.last_swing.gain_eur + ' cash · +' + pos.last_swing.bonus_parts + ' parts bonus' : ''}</div>
    </div>`;
  }

  // Hero
  if (pos.last_swing) {
    document.getElementById('heroLabel').textContent = 'Bilan S#' + pos.last_swing.id + ' (clôturé ' + pos.last_swing.buy_date.slice(5).replace('-', ' ') + ')';
    document.getElementById('heroValue').textContent = '+' + pos.last_swing.gain_eur.toLocaleString('fr-FR', { minimumFractionDigits: 2 }) + ' €';
    document.getElementById('heroBadge').textContent = '✅ +' + pos.last_swing.bonus_parts + ' parts bonus (' + pos.last_swing.sell_shares + '→' + pos.last_swing.buy_shares + ')';
  }

  // Swing cards (reverse chronological)
  const cardsEl = document.getElementById('swingCards');
  cardsEl.innerHTML = '';
  const sortedSwings = [...D.swings].reverse();
  sortedSwings.forEach(s => {
    const highlight = s.emoji === '✅' || s.id === D.swings[D.swings.length - 1].id;
    const card = document.createElement('div');
    card.className = 'swing-card';
    if (highlight) { card.style.borderColor = 'var(--up)'; card.style.borderWidth = '2px'; }
    card.innerHTML = `
      <div class="swing-dates">S#${s.id} · ${s.dates} ${s.emoji || ''}</div>
      <div class="swing-profit">+${s.gain_eur.toLocaleString('fr-FR')} €</div>
      <div class="swing-detail">${s.shares_sold} × ${s.sell_price_eur.toFixed(2).replace('.', ',')}€ → ${s.shares_bought} × ${s.buy_price_eur.toFixed(2).replace('.', ',')}€ · +${s.bonus_parts} parts</div>
      <div class="swing-pru">PRU → ${s.pru_after.toFixed(2).replace('.', ',')}€</div>`;
    cardsEl.appendChild(card);
  });

  // Swing total
  document.getElementById('swingTotalLabel').textContent = `Total gains (${D.swingBilan.count} RT clôturés · ${D.swingBilan.winRate})`;
  document.getElementById('swingTotalValue').textContent = '+' + D.swingBilan.totalGain.toLocaleString('fr-FR') + ' €';

  // Fiscal
  const fiscal = D.fiscal;
  document.getElementById('fiscalPV').textContent = '+' + fiscal.pv_taxables.toLocaleString('fr-FR') + ' €';
  document.getElementById('fiscalIR').textContent = '−' + fiscal.ir_128.toLocaleString('fr-FR') + ' €';
  document.getElementById('fiscalPS').textContent = '−' + fiscal.ps_172.toLocaleString('fr-FR') + ' €';
  document.getElementById('fiscalPFU').textContent = '−' + fiscal.pfu_total.toLocaleString('fr-FR') + ' €';
  document.getElementById('fiscalXEON').textContent = fiscal.pfu_total.toLocaleString('fr-FR') + ' €';
  document.getElementById('fiscalNote').textContent = fiscal.note;

  // Score
  const sc = D.score;
  document.getElementById('scoreBig').innerHTML = sc.total + '<span style="font-size:16px;color:var(--muted)">/' + sc.max + '</span>';
  const colorMap = { up: 'var(--up)', warn: 'var(--warn)', down: 'var(--down)' };
  const washMap = { up: 'var(--up-wash)', warn: 'var(--warn-wash)', down: 'var(--down-wash)' };
  const verdictEl = document.getElementById('scoreVerdict');
  verdictEl.textContent = sc.verdict_emoji + ' ' + sc.verdict;
  verdictEl.style.background = washMap[sc.verdict_emoji === '⏸️' ? 'warn' : sc.verdict_emoji === '✅' ? 'up' : 'down'] || washMap.warn;
  verdictEl.style.color = colorMap[sc.verdict_emoji === '⏸️' ? 'warn' : sc.verdict_emoji === '✅' ? 'up' : 'down'] || colorMap.warn;
  document.getElementById('scoreTechFill').style.width = (sc.technique.value / sc.technique.max * 100) + '%';
  document.getElementById('scoreTechVal').textContent = sc.technique.value + '/' + sc.technique.max;
  document.getElementById('scoreSentFill').style.width = (sc.sentiment.value / sc.sentiment.max * 100) + '%';
  document.getElementById('scoreSentVal').textContent = sc.sentiment.value + '/' + sc.sentiment.max;
  document.getElementById('scoreNote').textContent = sc.note;

  // Algo cards
  renderAlgoCards();

  // Catalysts
  const eventsEl = document.getElementById('catalystEvents');
  eventsEl.innerHTML = '';
  D.catalysts.forEach(c => {
    const ev = document.createElement('div');
    ev.className = 'event';
    if (c.past) ev.style.opacity = '.5';
    ev.innerHTML = `<span class="event-dot ${c.color}"></span><span>${c.text}</span><span class="event-date">${c.date}</span>`;
    eventsEl.appendChild(ev);
  });

  // Footer
  document.getElementById('footer').textContent = `Données Trade Republic · MAJ ${D.lastUpdate} · ${D.swingBilan.count}/${D.swingBilan.count} wins · Non un conseil en investissement`;
}

function renderAlgoCards() {
  const strats = DATA.algo.strategies;
  const grid = document.getElementById('algoGrid');
  grid.innerHTML = '';

  const stratOrder = ['tori_trendline', 'mean_reversion', 'momentum'];
  const icons = { tori_trendline: '📐', mean_reversion: '🔄', momentum: '🚀' };
  const names = { tori_trendline: 'Tori Trendline', mean_reversion: 'Mean Reversion ⭐', momentum: 'Momentum' };

  stratOrder.forEach(key => {
    const s = strats[key];
    const bt = s.backtest;
    const isGood = bt.return_pct > 0;
    const card = document.createElement('div');
    card.className = 'algo-card';
    if (s.highlight) card.style.borderColor = 'var(--up)';

    const wrColor = bt.win_rate && parseFloat(bt.win_rate) >= 50 ? 'var(--up)' : 'var(--down)';
    const pfColor = bt.profit_factor >= 1 ? 'var(--up)' : 'var(--down)';
    const retColor = isGood ? 'var(--up)' : 'var(--down)';
    const retStr = (isGood ? '+' : '') + bt.return_pct.toFixed(2) + '%';

    card.innerHTML = `
      <div class="algo-card-title"><span class="algo-icon">${icons[key]}</span> ${names[key]}</div>
      <div class="algo-metric"><span class="algo-metric-label">Trades</span><span class="algo-metric-val">${bt.trades}</span></div>
      <div class="algo-metric"><span class="algo-metric-label">Win Rate</span><span class="algo-metric-val" style="color:${wrColor}">${bt.win_rate}</span></div>
      <div class="algo-metric"><span class="algo-metric-label">Profit Factor</span><span class="algo-metric-val" style="color:${pfColor}">${bt.profit_factor.toFixed(2).replace('.', ',')}</span></div>
      <div class="algo-metric"><span class="algo-metric-label">Return</span><span class="algo-metric-val" style="color:${retColor}">${retStr.replace('.', ',')}</span></div>
      <div class="algo-signal ${s.signal}">${s.signal_text}</div>`;
    grid.appendChild(card);
  });

  // Consensus
  const cons = DATA.algo.consensus;
  document.getElementById('consensusScore').innerHTML = cons.bullish + '<span style="font-size:14px;color:var(--muted)">/' + cons.total + '</span>';
  document.getElementById('consensusVerdict').textContent = cons.verdict_emoji + ' ' + cons.verdict;
  document.getElementById('consensusDetail').textContent = cons.detail;
  document.getElementById('algoNote').textContent = DATA.algo.backtest_note;

  // Checklists
  renderChecklist('toriChecklist', strats.tori_trendline.checklist, '📐 Checklist Tori Trendline');
  renderChecklist('mrChecklist', strats.mean_reversion.checklist, '🔄 Checklist Mean Reversion');
  renderChecklist('mtChecklist', strats.momentum.checklist, '🚀 Checklist Momentum & Trend');
}

function renderChecklist(containerId, items, title) {
  const el = document.getElementById(containerId);
  if (!el) return;
  el.innerHTML = `<div class="checklist-title">${title}</div><ul>${items.map(i =>
    `<li class="${i.status}">${i.text}</li>`
  ).join('')}</ul>`;
}

// ── Simulateur rachat ──
function updateSimulator() {
  const pos = DATA.position;
  const usd = parseFloat(document.getElementById('priceInput').value) || 0;
  const rate = parseFloat(document.getElementById('rateInput').value) || 1.085;
  const eur = usd / rate;

  document.getElementById('priceDisplay').textContent = '$' + usd.toFixed(2);
  document.getElementById('priceEur').textContent = '≈ €' + eur.toFixed(2);

  const rebuyCost = pos.last_swing.sell_shares * eur;
  const pnl = pos.last_swing.sell_total - rebuyCost;
  const pnlPct = (pnl / pos.last_swing.sell_total) * 100;

  const slEl = document.getElementById('swingLatent');
  slEl.textContent = fmtEur(pnl) + ' (' + pnlPct.toFixed(1) + '%)';
  slEl.style.color = pnl >= 0 ? 'var(--up)' : 'var(--down)';
  document.getElementById('swingLatentSub').textContent = 'si rachat maintenant à €' + eur.toFixed(2);

  const parts = Math.floor(pos.last_swing.sell_total / eur);
  const bonus = parts - pos.last_swing.sell_shares;
  document.getElementById('partsRachat').textContent = parts.toLocaleString('fr-FR');
  document.getElementById('partsSub').textContent = bonus > 0 ? '+' + bonus + ' bonus vs ' + pos.last_swing.sell_shares + ' vendues' : '−' + (pos.last_swing.sell_shares - parts) + ' vs ' + pos.last_swing.sell_shares + ' vendues';

  try { localStorage.setItem('rklb_p', usd); localStorage.setItem('rklb_r', rate); } catch (e) { }
}

// ── Tab switching ──
function initTabs() {
  document.querySelectorAll('.tab').forEach(tab => {
    tab.addEventListener('click', () => {
      document.querySelectorAll('.tab').forEach(t => t.classList.remove('active'));
      document.querySelectorAll('.tab-content').forEach(t => t.classList.remove('active'));
      tab.classList.add('active');
      document.getElementById('tab-' + tab.dataset.tab).classList.add('active');
    });
  });
}

// ── Init ──
function init() {
  computeIndicators();
  renderFromData();
  initTabs();

  // Restore saved price
  try {
    const p = localStorage.getItem('rklb_p'), r = localStorage.getItem('rklb_r');
    if (p) document.getElementById('priceInput').value = p;
    if (r) document.getElementById('rateInput').value = r;
  } catch (e) { }

  document.getElementById('priceInput').addEventListener('input', updateSimulator);
  document.getElementById('rateInput').addEventListener('input', updateSimulator);
  updateSimulator();

  drawSwingChart();
  drawMRChart();
  drawMTChart();
  drawToriChart();
}

document.addEventListener('DOMContentLoaded', init);
