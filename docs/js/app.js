// ═══════════════════════════════════════════════════════════
// RKLB Dashboard — app.js
// UI : DOM rendering, tabs, simulateur, init (ne change jamais)
// ═══════════════════════════════════════════════════════════

// ── Helpers ──
function fmtEur(n) {
  const s = n < 0 ? '−' : n > 0 ? '+' : '';
  return s + Math.abs(n).toLocaleString('fr-FR', { minimumFractionDigits: 0, maximumFractionDigits: 0 }) + ' €';
}
// Convert USD to EUR using stored rate
function usdToEur(usd) {
  const rate = DATA.eurUsd || 1.05;
  return usd / rate;
}
function fmtP(usd, dec) {
  // Format USD price as EUR with comma decimal
  dec = dec != null ? dec : 2;
  return usdToEur(usd).toFixed(dec).replace('.', ',') + '€';
}

// ── Render dynamic content from DATA ──
function renderFromData() {
  const D = DATA;
  const pos = D.position;

  // Banner
  const banner = document.getElementById('swingBanner');
  if (pos.status === 'open' && pos.last_swing) {
    const sw = pos.last_swing;
    banner.style.background = 'var(--warn-wash)';
    banner.style.border = '1px solid var(--warn)';
    const daysLeft = sw.deadline ? Math.ceil((new Date(sw.deadline) - new Date()) / 86400000) : '—';
    banner.innerHTML = `<div style="font-size:18px">⏳</div><div>
      <div class="swing-banner-title" style="color:var(--warn)">SWING #${sw.id} OUVERT — ${sw.shares_sold} parts vendues @ €${sw.sell_price_eur.toFixed(2).replace('.',',')}</div>
      <div class="swing-banner-sub">Target rachat ≤€${(sw.target_rebuy_eur || 0).toFixed(2).replace('.',',')} ${sw.deadline ? '· Deadline ' + sw.deadline.slice(5).replace('-','/') + ' (' + daysLeft + 'j)' : ''}</div>
    </div>`;
  } else if (pos.status === 'closed' || pos.status === 'holding') {
    banner.style.background = 'var(--up-wash)';
    banner.style.border = '1px solid var(--up)';
    const sw = pos.last_swing;
    if (sw && sw.status === 'closed') {
      banner.innerHTML = `<div style="font-size:18px">✅</div><div>
        <div class="swing-banner-title" style="color:var(--up)">SWING #${sw.id} CLÔTURÉ — ${pos.shares} parts @ PRU €${(pos.pru_eur || 0).toFixed(2).replace('.',',')}</div>
        <div class="swing-banner-sub">Rachat ${sw.shares_bought} × €${sw.buy_price_eur.toFixed(2).replace('.', ',')} le ${sw.buy_date.slice(5).replace('-', '/')} · +€${Math.round(sw.gain_eur || 0)} swing · +${sw.bonus_parts} parts bonus</div>
      </div>`;
    } else {
      banner.innerHTML = `<div style="font-size:18px">📊</div><div>
        <div class="swing-banner-title" style="color:var(--up)">POSITION — ${pos.shares} parts @ PRU €${(pos.pru_eur || 0).toFixed(2).replace('.',',')}</div>
        <div class="swing-banner-sub">En attente d'un setup pour le prochain swing</div>
      </div>`;
    }
  }

  // Hero
  if (pos.status === 'open' && pos.last_swing) {
    const sw = pos.last_swing;
    document.getElementById('heroLabel').textContent = 'S#' + sw.id + ' ouvert — Cash swing';
    document.getElementById('heroValue').textContent = sw.sell_total ? sw.sell_total.toLocaleString('fr-FR', { minimumFractionDigits: 0 }) + ' €' : '';
    document.getElementById('heroBadge').textContent = '⏳ Vendu ' + sw.shares_sold + ' × €' + sw.sell_price_eur.toFixed(2).replace('.',',') + ' le ' + sw.sell_date.slice(5).replace('-','/');

    // Render paliers below hero if container exists
    let paliersEl = document.getElementById('paliersInfo');
    if (!paliersEl) {
      paliersEl = document.createElement('div');
      paliersEl.id = 'paliersInfo';
      paliersEl.style.cssText = 'margin-top:12px;padding:12px;border-radius:8px;background:var(--wash);font-size:13px;line-height:1.8;';
      document.getElementById('heroBadge').parentElement.appendChild(paliersEl);
    }
    const paliers = sw.paliers || [];
    const stopLine = sw.stop_rachat_eur != null
      ? `<div style="display:flex;justify-content:space-between;margin-top:4px;padding-top:4px;border-top:1px solid var(--border);">
        <span style="color:var(--down)">Stop rachat (+5%)</span><span style="font-weight:500;color:var(--down)">€${sw.stop_rachat_eur.toFixed(2).replace('.',',')}</span>
      </div>` : '';
    paliersEl.innerHTML = `
      <div style="font-weight:500;margin-bottom:4px;">Paliers de rachat</div>
      ${paliers.length ? paliers.map(p => `<div style="display:flex;justify-content:space-between;"><span style="color:var(--muted)">${p.label}</span><span style="font-weight:500">€${p.price_eur.toFixed(2).replace('.',',')}</span></div>`).join('') : '<div style="color:var(--muted)">Paliers non définis</div>'}
      ${stopLine}`;
  } else {
    // Holding or closed — show bilan
    const bilan = pos.bilan || {};
    const totalGain = bilan.total_gain_eur || D.swingBilan.totalGain || 0;
    const totalBonus = bilan.total_bonus_parts || D.swingBilan.totalBonus || 0;
    document.getElementById('heroLabel').textContent = 'Bilan ' + (bilan.swings_closed || D.swingBilan.count || 0) + ' swings clôturés — ' + (bilan.win_rate || D.swingBilan.winRate || '');
    document.getElementById('heroValue').textContent = '+' + Math.round(totalGain).toLocaleString('fr-FR') + ' €';
    document.getElementById('heroBadge').textContent = '✅ +' + totalBonus + ' parts bonus · PRU €' + (pos.pru_eur || 0).toFixed(2).replace('.', ',');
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
      <div class="swing-profit">+${Math.round(s.gain_eur || 0).toLocaleString('fr-FR')} €</div>
      <div class="swing-detail">${s.shares_sold} × ${(s.sell_price_eur || 0).toFixed(2).replace('.', ',')}€ → ${s.shares_bought} × ${(s.buy_price_eur || 0).toFixed(2).replace('.', ',')}€ · +${s.bonus_parts} parts</div>
      <div class="swing-pru">PRU → ${s.pru_after != null ? s.pru_after.toFixed(2).replace('.', ',') + '€' : '—'}</div>`;
    cardsEl.appendChild(card);
  });

  // Swing total
  const sb = D.swingBilan || {};
  document.getElementById('swingTotalLabel').textContent = `Total gains (${sb.count || 0} RT clôturés · ${sb.winRate || '0/0'})`;
  document.getElementById('swingTotalValue').textContent = '+' + (sb.totalGain || 0).toLocaleString('fr-FR') + ' €';

  // Fiscal
  const fiscal = D.fiscal || {};
  if (fiscal.pv_taxables != null) {
    document.getElementById('fiscalPV').textContent = '+' + fiscal.pv_taxables.toLocaleString('fr-FR') + ' €';
    document.getElementById('fiscalIR').textContent = '−' + (fiscal.ir_128 || 0).toLocaleString('fr-FR') + ' €';
    document.getElementById('fiscalPS').textContent = '−' + (fiscal.ps_172 || 0).toLocaleString('fr-FR') + ' €';
    document.getElementById('fiscalPFU').textContent = '−' + (fiscal.pfu_total || 0).toLocaleString('fr-FR') + ' €';
    document.getElementById('fiscalXEON').textContent = (fiscal.pfu_total || 0).toLocaleString('fr-FR') + ' €';
    document.getElementById('fiscalNote').textContent = fiscal.note || '';
  }

  // Score
  const sc = D.score || {};
  if (sc.total != null) {
    document.getElementById('scoreBig').innerHTML = sc.total + '<span style="font-size:16px;color:var(--muted)">/' + sc.max + '</span>';
    const colorMap = { up: 'var(--up)', warn: 'var(--warn)', down: 'var(--down)' };
    const washMap = { up: 'var(--up-wash)', warn: 'var(--warn-wash)', down: 'var(--down-wash)' };
    const verdictEl = document.getElementById('scoreVerdict');
    verdictEl.textContent = (sc.verdict_emoji || '') + ' ' + (sc.verdict || '');
    verdictEl.style.background = washMap[sc.verdict_emoji === '⏸️' ? 'warn' : sc.verdict_emoji === '✅' ? 'up' : 'down'] || washMap.warn;
    verdictEl.style.color = colorMap[sc.verdict_emoji === '⏸️' ? 'warn' : sc.verdict_emoji === '✅' ? 'up' : 'down'] || colorMap.warn;
    if (sc.technique) {
      document.getElementById('scoreTechFill').style.width = (sc.technique.value / sc.technique.max * 100) + '%';
      document.getElementById('scoreTechVal').textContent = sc.technique.value + '/' + sc.technique.max;
    }
    if (sc.sentiment) {
      document.getElementById('scoreSentFill').style.width = (sc.sentiment.value / sc.sentiment.max * 100) + '%';
      document.getElementById('scoreSentVal').textContent = sc.sentiment.value + '/' + sc.sentiment.max;
    }
    document.getElementById('scoreNote').textContent = sc.note || '';
  }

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
  if (!DATA.algo || !DATA.algo.strategies) return;
  const strats = DATA.algo.strategies;
  const grid = document.getElementById('algoGrid');
  if (!grid) return;
  grid.innerHTML = '';

  const stratOrder = ['tori_trendline', 'mean_reversion', 'swing_sell'];
  const icons = { tori_trendline: '📐', mean_reversion: '🔄', swing_sell: '📉' };
  const names = { tori_trendline: 'Tori Trendline', mean_reversion: 'Signal Achat (%B)', swing_sell: 'Signal Vente (%B)' };

  stratOrder.forEach(key => {
    const s = strats[key];
    if (!s) return;
    const bt = s.backtest;
    const card = document.createElement('div');
    card.className = 'algo-card';
    if (s.highlight) card.style.borderColor = 'var(--up)';

    const wrColor = bt.win_rate && parseFloat(bt.win_rate) >= 50 ? 'var(--up)' : 'var(--down)';

    // Handle both old (return_pct/profit_factor) and new (total_pnl/total_bonus) formats
    let metricsHtml = '';
    metricsHtml += `<div class="algo-metric"><span class="algo-metric-label">Trades</span><span class="algo-metric-val">${bt.trades}</span></div>`;
    metricsHtml += `<div class="algo-metric"><span class="algo-metric-label">Win Rate</span><span class="algo-metric-val" style="color:${wrColor}">${bt.win_rate}</span></div>`;

    if (bt.profit_factor != null) {
      const pfColor = bt.profit_factor >= 1 ? 'var(--up)' : 'var(--down)';
      metricsHtml += `<div class="algo-metric"><span class="algo-metric-label">Profit Factor</span><span class="algo-metric-val" style="color:${pfColor}">${bt.profit_factor.toFixed(2).replace('.', ',')}</span></div>`;
    }
    if (bt.return_pct != null) {
      const isGood = bt.return_pct > 0;
      const retColor = isGood ? 'var(--up)' : 'var(--down)';
      const retStr = (isGood ? '+' : '') + bt.return_pct.toFixed(2) + '%';
      metricsHtml += `<div class="algo-metric"><span class="algo-metric-label">Return</span><span class="algo-metric-val" style="color:${retColor}">${retStr.replace('.', ',')}</span></div>`;
    }
    if (bt.total_pnl) {
      metricsHtml += `<div class="algo-metric"><span class="algo-metric-label">PnL total</span><span class="algo-metric-val" style="color:var(--up)">${bt.total_pnl}</span></div>`;
    }
    if (bt.total_bonus) {
      metricsHtml += `<div class="algo-metric"><span class="algo-metric-label">Bonus</span><span class="algo-metric-val" style="color:var(--up)">${bt.total_bonus}</span></div>`;
    }
    if (bt.avg_hold) {
      metricsHtml += `<div class="algo-metric"><span class="algo-metric-label">Hold moy</span><span class="algo-metric-val">${bt.avg_hold}</span></div>`;
    }

    // Signal strength indicator
    const strength = s.signal_strength || 0;
    const strengthDots = strength > 0 ? ' ' + '●'.repeat(Math.min(strength, 4)) : '';

    // %B gauge for MR and SS cards
    let gaugeHtml = '';
    if ((key === 'mean_reversion' || key === 'swing_sell') && s.indicators && s.indicators.pctB != null) {
      const pctB = s.indicators.pctB;
      const pctPos = Math.min(Math.max(pctB, 0), 1) * 100;
      // Build gauge with colored zones
      gaugeHtml = `
        <div style="margin:8px 0 4px;position:relative;height:20px;border-radius:4px;overflow:hidden;background:var(--wash)">
          <div style="position:absolute;left:0;top:0;width:15%;height:100%;background:var(--up-wash);border-right:2px solid var(--up)"></div>
          <div style="position:absolute;left:15%;top:0;width:5%;height:100%;background:rgba(12,163,12,0.03)"></div>
          <div style="position:absolute;right:0;top:0;width:20%;height:100%;background:var(--down-wash);border-left:2px solid var(--down)"></div>
          <div style="position:absolute;right:20%;top:0;width:10%;height:100%;background:var(--warn-wash);border-left:2px solid #f97316"></div>
          <div style="position:absolute;left:${pctPos}%;top:0;transform:translateX(-50%);width:3px;height:100%;background:var(--fg);border-radius:2px"></div>
          <div style="position:absolute;left:${pctPos}%;top:50%;transform:translate(-50%,-50%);font-size:10px;font-weight:700;color:var(--fg);background:var(--surface);padding:0 4px;border-radius:3px;border:1px solid var(--border)">${pctB.toFixed(2)}</div>
        </div>
        <div style="display:flex;justify-content:space-between;font-size:9px;color:var(--muted);margin-bottom:4px">
          <span>🟢 &lt;0.15</span>
          <span style="color:#f97316">🟠 &gt;0.70</span>
          <span style="color:var(--down)">🔴 &gt;0.80</span>
        </div>`;
    }

    card.innerHTML = `
      <div class="algo-card-title"><span class="algo-icon">${icons[key]}</span> ${names[key]}</div>
      ${metricsHtml}
      ${gaugeHtml}
      <div class="algo-signal ${s.signal}">${(s.signal_text || '').replace(/\$(\d+[.,]?\d*)/g, (_, p) => fmtP(parseFloat(p.replace(',', '.')), 2))}</div>`;
    grid.appendChild(card);
  });

  // Consensus
  const cons = DATA.algo.consensus || {};
  const csEl = document.getElementById('consensusScore');
  if (csEl && cons.bullish != null) {
    csEl.innerHTML = cons.bullish + '<span style="font-size:14px;color:var(--muted)">/' + cons.total + '</span>';
    document.getElementById('consensusVerdict').textContent = (cons.verdict_emoji || '') + ' ' + (cons.verdict || '');
    document.getElementById('consensusDetail').textContent = cons.detail || '';
    const anEl = document.getElementById('algoNote');
    if (anEl) anEl.textContent = DATA.algo.backtest_note || '';
  }

  // Tori Setup Panel
  renderToriSetup();

  // Checklists
  renderChecklist('toriChecklist', strats.tori_trendline.checklist, '📐 Checklist Tori Trendline');
  // Combined swing checklist: MR (achat) + SS (vente) + filtre brief
  const swingItems = [];
  if (strats.mean_reversion && strats.mean_reversion.checklist) {
    swingItems.push({ text: '── SIGNAL ACHAT (Mean Reversion) ──', status: 'checked' });
    swingItems.push(...strats.mean_reversion.checklist);
  }
  if (strats.swing_sell && strats.swing_sell.checklist) {
    swingItems.push({ text: '── SIGNAL VENTE (Swing Sell) ──', status: 'checked' });
    swingItems.push(...strats.swing_sell.checklist);
  }
  // Brief filter score
  const bf = DATA.algo.brief_filter;
  if (bf) {
    swingItems.push({ text: '── FILTRE BRIEF QUALITATIF ──', status: 'checked' });
    swingItems.push({ text: 'Score brief : ' + bf.score + '/5 — ' + bf.verdict, status: bf.score >= 3 ? 'checked' : 'warn' });
    if (bf.points && bf.points.length > 0) {
      bf.points.forEach(p => swingItems.push({ text: p, status: 'checked' }));
    }
    swingItems.push({ text: bf.action || 'Swing autorisé si score ≥ 3/5', status: bf.score >= 3 ? 'checked' : 'warn' });
  }
  renderChecklist('ssChecklist', swingItems, '📊 Checklist Signaux Swing');
}

function renderToriSetup() {
  const panel = document.getElementById('toriSetupPanel');
  if (!panel) return;
  const zz = DATA.algo.strategies.tori_trendline.zigzag_pivots;
  if (!zz) return;

  // Trendlines table
  const tls = zz.trendlines || [];
  let tlRows = tls.map(tl => {
    const color = tl.broken ? 'var(--muted)' : (tl.type === 'resistance' ? 'var(--down)' : 'var(--up)');
    const status = tl.broken ? '✕ Cassé' : '✓ Actif';
    const dist = tl.distance_pct != null ? (tl.distance_pct > 0 ? '+' : '') + tl.distance_pct + '%' : '—';
    return `<tr style="color:${color}">
      <td style="font-weight:600">${tl.label}</td>
      <td>${tl.grade || '—'}</td>
      <td>${tl.touches || '—'}t</td>
      <td>${tl.current_price ? fmtP(tl.current_price, 1) : '—'}</td>
      <td>${dist}</td>
      <td style="font-size:11px">${status}</td>
    </tr>`;
  }).join('');

  // Setup scenarios
  const setup = zz.setup;
  let setupHtml = '';
  if (setup) {
    const biasColor = setup.bias === 'bearish' ? 'var(--down)' : 'var(--up)';
    const biasIcon = setup.bias === 'bearish' ? '🐻' : '🐂';
    setupHtml = `
    <div style="margin-top:10px;padding:10px 12px;background:var(--surface);border-radius:8px;border:1px solid var(--border)">
      <div style="font-weight:700;font-size:13px;margin-bottom:6px">
        ${biasIcon} Setup : <span style="color:${biasColor}">${setup.type.replace(/_/g,' ').toUpperCase()}</span>
      </div>
      <div style="font-size:12px;color:var(--fg2);margin-bottom:8px">
        Action Line : <strong>${setup.action_line}</strong> @ ${fmtP(setup.action_line_price)} · Safety : ${fmtP(setup.safety_line_price)}
      </div>
      <div style="display:flex;gap:8px;flex-wrap:wrap">
        <div style="flex:1;min-width:140px;padding:8px;border-radius:6px;background:rgba(34,197,94,0.08);border:1px solid rgba(34,197,94,0.2)">
          <div style="font-weight:600;font-size:11px;color:var(--up);margin-bottom:4px">▲ Break UP</div>
          <div style="font-size:11px;color:var(--fg2)">
            ${setup.break_up ? setup.break_up.trigger : '—'}<br>
            Stop: ${setup.break_up ? fmtP(setup.break_up.stop) : '—'} · TP: ${setup.break_up ? fmtP(setup.break_up.target_1r) : '—'}
          </div>
        </div>
        <div style="flex:1;min-width:140px;padding:8px;border-radius:6px;background:rgba(239,68,68,0.08);border:1px solid rgba(239,68,68,0.2)">
          <div style="font-weight:600;font-size:11px;color:var(--down);margin-bottom:4px">▼ Bounce DOWN</div>
          <div style="font-size:11px;color:var(--fg2)">
            ${setup.bounce_down ? setup.bounce_down.trigger : '—'}<br>
            Entry: ${setup.bounce_down ? fmtP(setup.bounce_down.entry) : '—'} · TP: ${setup.bounce_down ? fmtP(setup.bounce_down.target) : '—'}
          </div>
        </div>
      </div>
    </div>`;
  }

  panel.innerHTML = `
    <div style="padding:10px 12px;background:var(--surface);border-radius:8px;border:1px solid var(--border)">
      <div style="font-weight:700;font-size:13px;margin-bottom:6px">📐 Trendlines qualifiées (Tori)</div>
      <table style="width:100%;font-size:12px;border-collapse:collapse">
        <thead><tr style="color:var(--muted);font-size:10px;text-transform:uppercase;border-bottom:1px solid var(--border)">
          <th style="text-align:left;padding:4px 6px">Ligne</th>
          <th style="text-align:left;padding:4px 2px">Grade</th>
          <th style="text-align:left;padding:4px 2px">Touches</th>
          <th style="text-align:left;padding:4px 2px">Niveau</th>
          <th style="text-align:left;padding:4px 2px">Dist.</th>
          <th style="text-align:left;padding:4px 2px">Statut</th>
        </tr></thead>
        <tbody>${tlRows}</tbody>
      </table>
    </div>
    ${setupHtml}
  `;
}

function renderChecklist(containerId, items, title) {
  const el = document.getElementById(containerId);
  if (!el) return;
  el.innerHTML = `<div class="checklist-title">${title}</div><ul>${items.map(i => {
    // Highlight trigger items with colored backgrounds
    let style = '';
    if (i.text.includes('← seuil principal') && i.status !== 'checked') {
      style = 'background:var(--warn-wash);border-radius:4px;padding:2px 6px;font-weight:600;';
    } else if ((i.text.startsWith('🔴') || i.text.startsWith('🟠')) && i.status !== 'checked') {
      style = 'opacity:0.7;';
    }
    return `<li class="${i.status}" style="${style}">${i.text}</li>`;
  }).join('')}</ul>`;
}

// ── Simulateur rachat ──
function updateSimulator() {
  const pos = DATA.position;
  const priceInput = document.getElementById('priceInput');
  const rateInput = document.getElementById('rateInput');
  if (!priceInput || !rateInput) return;

  const usd = parseFloat(priceInput.value) || 0;
  const rate = parseFloat(rateInput.value) || DATA.eurUsd || 1.05;
  const eur = usd / rate;

  document.getElementById('priceDisplay').textContent = eur.toFixed(2).replace('.', ',') + '€';
  document.getElementById('priceEur').textContent = '($' + usd.toFixed(2) + ')';

  // Si pas de swing ouvert, afficher la valeur de la position
  const sw = pos.last_swing;
  if (pos.status !== 'open' || !sw || !sw.sell_total) {
    // Mode "holding" : montrer P/L vs PRU
    const pru = pos.pru_eur || 0;
    const plPerShare = eur - pru;
    const plTotal = plPerShare * pos.shares;
    const plPct = pru > 0 ? (plPerShare / pru * 100) : 0;

    // Update labels for holding mode
    const slLabel = document.querySelector('#swingLatent')?.closest('.stat')?.querySelector('.stat-label');
    if (slLabel) slLabel.textContent = 'P/L position';
    const prLabel = document.querySelector('#partsRachat')?.closest('.stat')?.querySelector('.stat-label');
    if (prLabel) prLabel.textContent = 'Valeur position';

    const slEl = document.getElementById('swingLatent');
    slEl.textContent = fmtEur(plTotal) + ' (' + plPct.toFixed(1) + '%)';
    slEl.style.color = plTotal >= 0 ? 'var(--up)' : 'var(--down)';
    document.getElementById('swingLatentSub').textContent = pos.shares + ' parts × €' + eur.toFixed(2) + ' vs PRU €' + pru.toFixed(2);

    const valTotal = Math.round(pos.shares * eur);
    document.getElementById('partsRachat').textContent = valTotal.toLocaleString('fr-FR') + ' €';
    document.getElementById('partsSub').textContent = pos.shares + ' parts @ ' + eur.toFixed(2).replace('.', ',') + '€';
  } else {
    // Mode "open" : simulateur de rachat
    const rebuyCost = sw.shares_sold * eur;
    const pnl = sw.sell_total - rebuyCost;
    const pnlPct = (pnl / sw.sell_total) * 100;

    const slEl = document.getElementById('swingLatent');
    slEl.textContent = fmtEur(pnl) + ' (' + pnlPct.toFixed(1) + '%)';
    slEl.style.color = pnl >= 0 ? 'var(--up)' : 'var(--down)';
    document.getElementById('swingLatentSub').textContent = 'si rachat maintenant à €' + eur.toFixed(2);

    const parts = Math.floor(sw.sell_total / eur);
    const bonus = parts - sw.shares_sold;
    document.getElementById('partsRachat').textContent = parts.toLocaleString('fr-FR');
    document.getElementById('partsSub').textContent = bonus > 0 ? '+' + bonus + ' bonus vs ' + sw.shares_sold + ' vendues' : '−' + (sw.shares_sold - parts) + ' vs ' + sw.shares_sold + ' vendues';
  }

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


// ── PEA Tab Rendering ──
function renderPEA() {
  const pea = DATA.pea;
  if (!pea) return;

  // Banner
  const banner = document.getElementById('peaBanner');
  const levelColors = ['var(--up)', 'var(--accent)', 'var(--warn)'];
  const levelEmoji = ['🟢', '🔵', '🟠'];
  banner.innerHTML = `<div style="font-size:18px">${levelEmoji[pea.currentLevel]}</div><div>
    <div class="swing-banner-title" style="color:${levelColors[pea.currentLevel]}">LADDER NIVEAU ${pea.currentLevel} — ${pea.currentLevelName}</div>
    <div class="swing-banner-sub">Dernière séance Nasdaq : ${pea.lastNasdaqRet >= 0 ? '+' : ''}${pea.lastNasdaqRet.toFixed(2)}% (${pea.lastNasdaqDate})</div>
  </div>`;
  banner.style.borderColor = levelColors[pea.currentLevel];

  // Level & leverage
  document.getElementById('peaLevel').textContent = 'Niv. ' + pea.currentLevel;
  document.getElementById('peaLevelSub').textContent = pea.currentLevelName;
  document.getElementById('peaLeverage').textContent = pea.effectiveLeverage;
  // Show cost change vs entry if available
  if (pea.costChange !== undefined) {
    document.getElementById('peaLeverageSub').textContent = '|Cost|: ' + Math.abs(pea.costChange).toFixed(1) + '% vs entry';
  } else {
    document.getElementById('peaLeverageSub').textContent = pea.lastNasdaqRet >= 0 ? '↓ descente si |cost| ≥2%' : '↑ montée immédiate';
  }

  // Action — show the action from data.js (direction-aware)
  const actionEl = document.getElementById('peaAction');
  if (pea.action) {
    const isNoAction = pea.action.toLowerCase().includes('pas d\'action') || pea.action.toLowerCase().includes('pas d\'action') || pea.action.toLowerCase().includes('rester');
    const isDescend = pea.action.toLowerCase().includes('descendre');
    const isMontee = pea.action.toLowerCase().includes('monter');
    if (isNoAction || pea.currentLevel === 0) {
      actionEl.innerHTML = '<span style="color:var(--up)">✅ ' + pea.action + '</span>';
      document.getElementById('peaActionSub').textContent = pea.actionDetail || pea.currentLevelName;
    } else if (isDescend) {
      actionEl.innerHTML = '<span style="color:var(--up)">↓ Descendre un échelon</span>';
      document.getElementById('peaActionSub').textContent = pea.actionDetail || pea.action;
    } else if (isMontee) {
      actionEl.innerHTML = '<span style="color:var(--warn)">↑ Monter un échelon</span>';
      document.getElementById('peaActionSub').textContent = pea.actionDetail || pea.action;
    } else {
      actionEl.innerHTML = '<span style="color:var(--accent)">🔄 ' + pea.action + '</span>';
      document.getElementById('peaActionSub').textContent = pea.actionDetail || pea.currentLevelName;
    }
  } else {
    actionEl.innerHTML = '<span style="color:var(--up)">✅ Pas d\'action</span>';
    document.getElementById('peaActionSub').textContent = pea.currentLevelName;
  }

  // PEA Holdings summary
  if (pea.holdings && pea.holdings.length > 0) {
    let holdingsEl = document.getElementById('peaHoldings');
    if (!holdingsEl) {
      holdingsEl = document.createElement('div');
      holdingsEl.id = 'peaHoldings';
      holdingsEl.style.cssText = 'margin:12px 0;padding:12px;border-radius:8px;background:var(--wash);font-size:13px;';
      const container = document.getElementById('peaLadder');
      if (container) container.parentElement.insertBefore(holdingsEl, container);
    }
    holdingsEl.innerHTML = `
      <div style="font-weight:500;margin-bottom:8px;">💼 Positions PEA — ${pea.totalValue ? pea.totalValue.toLocaleString('fr-FR') + ' €' : ''} ${pea.pnl ? '<span style="color:var(--down)">' + pea.pnl.toLocaleString('fr-FR') + ' €</span>' : ''}</div>
      ${pea.holdings.map(h => `<div style="display:flex;justify-content:space-between;padding:3px 0;border-bottom:1px solid var(--border);">
        <span>${h.name}</span>
        <span style="font-weight:500">${h.value.toLocaleString('fr-FR')} € <span style="color:${h.pct_change >= 0 ? 'var(--up)' : 'var(--down)'};font-size:12px">${h.pct_change >= 0 ? '+' : ''}${h.pct_change}%</span></span>
      </div>`).join('')}`;
  }

  // Ladder visualization
  const ladderEl = document.getElementById('peaLadder');
  ladderEl.innerHTML = '';
  pea.levels.forEach(lv => {
    const isActive = lv.id === pea.currentLevel;
    const step = document.createElement('div');
    step.className = 'ladder-step' + (isActive ? ' active' : '');
    const pBar = lv.pust > 0 ? `<span style="width:${lv.pust}%;background:var(--accent)"></span>` : '';
    const lBar = lv.lqq > 0 ? `<span style="width:${lv.lqq}%;background:var(--warn)"></span>` : '';
    step.innerHTML = `
      <div class="ladder-step-num">${lv.id}</div>
      <div class="ladder-step-info">
        <div class="ladder-step-name">${lv.name}</div>
        <div class="ladder-step-detail">Levier effectif : ${lv.leverage}${isActive ? ' — POSITION ACTUELLE' : ''}</div>
        <div class="ladder-step-alloc">${pBar}${lBar}</div>
      </div>`;
    ladderEl.appendChild(step);
  });

  // Metrics
  const m = pea.metrics;
  document.getElementById('peaReturn').textContent = '+' + m.totalReturn + '%';
  document.getElementById('peaBhx1').textContent = '+' + m.bhX1Return + '%';
  document.getElementById('peaDD').textContent = '-' + m.maxDrawdown + '%';
  document.getElementById('peaDDbh2').textContent = '-63.1%';
  document.getElementById('peaSharpe').textContent = m.sharpe.toFixed(2);
  document.getElementById('peaVol').textContent = m.volatility + '%';

  // ETFs
  const e1 = pea.etfs.pust;
  document.getElementById('peaEtf1').innerHTML = `
    <div class="stat-label" style="color:var(--accent)">PUST — ${e1.leverage}</div>
    <div class="stat-value" style="font-size:14px">${e1.name}</div>
    <div class="stat-sub">${e1.isin} · TER ${e1.ter}%</div>`;
  const e2 = pea.etfs.lqq;
  document.getElementById('peaEtf2').innerHTML = `
    <div class="stat-label" style="color:var(--warn)">LQQ — ${e2.leverage}</div>
    <div class="stat-value" style="font-size:14px">${e2.name}</div>
    <div class="stat-sub">${e2.isin} · TER ${e2.ter}%</div>`;

  // Rules checklist — asymmetric strategy
  const rulesData = pea.rules || {};
  document.getElementById('peaRules').innerHTML = `
    <div class="checklist-title">📏 Règles Ladder Asymétrique</div>
    <ul style="columns:1">
      <li class="checked">⬆ MONTER : ${rulesData.up || 'jour négatif → monter immédiatement'}</li>
      <li class="checked">⬇ DESCENDRE : ${rulesData.down || 'seulement si prix ≥ +2% vs prix d\'entrée du niveau'}</li>
      <li class="checked">Niveau 0 = plancher (100% L8IN, pas de levier)</li>
      <li class="checked">Niveau 2 = plafond (100% LQQ, levier ×2 max)</li>
      <li class="checked">Weekend fermé — pas d'action sam/dim, lundi suit vendredi</li>
      ${pea.entryPrice ? '<li class="checked">Entry : LQQ ' + (pea.entryPriceLQQ || 0).toFixed(2) + '€ / PUST ' + (pea.entryPricePUST || 0).toFixed(0) + '€ (' + pea.entryDate + ')</li>' : ''}
      <li class="warn">Backtest 10 ans : +${(pea.metrics || {}).totalReturn || 3002}%, Sharpe ${((pea.metrics || {}).sharpe || 1.02).toFixed(2)}, ${(pea.metrics || {}).transitions || 658} transitions</li>
    </ul>`;

  // Strategy status dashboard
  let statusEl = document.getElementById('peaStratStatus');
  if (!statusEl) {
    statusEl = document.createElement('div');
    statusEl.id = 'peaStratStatus';
    statusEl.className = 'card';
    statusEl.style.marginTop = '12px';
    const container = document.getElementById('peaLadder').parentElement;
    container.insertBefore(statusEl, document.getElementById('peaEquityChart')?.parentElement || null);
  }
  const ms = pea.metrics || {};
  const absCost = Math.abs(pea.costChange || 0);
  const canDescend = absCost >= 2;
  const entryLQQ = pea.entryPriceLQQ || 8.42;
  const entryPUST = pea.entryPricePUST || 80.00;
  // LQQ ×2 leverage: 2% QQQ move = ~4% LQQ move
  const lqqUp = (entryLQQ * 1.04).toFixed(2);
  const lqqDown = (entryLQQ * 0.96).toFixed(2);
  // PUST ×1: 2% QQQ move = ~2% PUST move
  const pustUp = (entryPUST * 1.02).toFixed(1);
  const pustDown = (entryPUST * 0.98).toFixed(1);

  // Asymmetric rules display
  const monteeLabel = pea.currentLevel < 2
    ? '⬆ Monter Niv ' + (pea.currentLevel + 1) + ' — prochain jour négatif'
    : '— Déjà au plafond (Niv 2)';
  const descenteLabel = pea.currentLevel > 0
    ? (canDescend
      ? '⬇ Descente POSSIBLE → Niv ' + (pea.currentLevel - 1)
      : '🔒 Descente bloquée (|cost| ' + absCost.toFixed(1) + '% < 2%)')
    : '— Déjà au plancher (Niv 0)';

  statusEl.innerHTML = `
    <div class="checklist-title">📊 Statut Stratégie Ladder — Asymétrique</div>
    <div style="display:grid;grid-template-columns:1fr 1fr;gap:8px;margin-top:8px">
      <div class="stat-box">
        <div class="stat-label">Niveau actuel</div>
        <div class="stat-value" style="color:${levelColors[pea.currentLevel]}">${pea.currentLevel}/2</div>
        <div class="stat-sub">${pea.currentLevelName}</div>
      </div>
      <div class="stat-box">
        <div class="stat-label">|Cost| actuel</div>
        <div class="stat-value" style="color:${canDescend ? 'var(--up)' : 'var(--down)'}">${absCost.toFixed(2)}%</div>
        <div class="stat-sub">${canDescend ? '✅ Seuil 2% atteint' : '🔒 < 2% — descente bloquée'}</div>
      </div>
      <div class="stat-box" style="grid-column:span 2;background:var(--wash);border:1px solid var(--border);padding:10px;border-radius:8px">
        <div style="display:flex;justify-content:space-between;align-items:center;margin-bottom:6px">
          <span style="font-weight:600;color:var(--up)">⬆ MONTÉE : LIBRE</span>
          <span style="font-size:12px;color:var(--muted)">Tout jour négatif Nasdaq</span>
        </div>
        <div style="display:flex;justify-content:space-between;align-items:center">
          <span style="font-weight:600;color:var(--warn)">⬇ DESCENTE : |cost| ≥ 2%</span>
          <span style="font-size:12px;color:var(--muted)">Jour positif + seuil atteint</span>
        </div>
      </div>
      <div class="stat-box">
        <div class="stat-label">🔴 LQQ — Seuils ±4%</div>
        <div class="stat-value" style="font-size:13px">≤${lqqDown}€ — ≥${lqqUp}€</div>
        <div class="stat-sub">Achat : ${entryLQQ.toFixed(2)}€ (${pea.entryDate || '—'})</div>
      </div>
      <div class="stat-box">
        <div class="stat-label">🟢 PUST — Seuils ±2%</div>
        <div class="stat-value" style="font-size:13px">≤${pustDown}€ — ≥${pustUp}€</div>
        <div class="stat-sub">Achat : ${entryPUST.toFixed(1)}€ (${pea.entryDate || '—'})</div>
      </div>
      <div class="stat-box" style="grid-column:span 2">
        <div class="stat-label">Prochain signal attendu</div>
        <div class="stat-value" style="font-size:13px">${monteeLabel}</div>
        <div class="stat-sub" style="margin-top:2px">${descenteLabel}</div>
      </div>
    </div>
    <div style="margin-top:12px;padding:8px;background:var(--bg);border-radius:6px;font-size:12px;line-height:1.6">
      <div style="font-weight:600;margin-bottom:4px">📈 Backtest 10 ans (QQQ)</div>
      <div style="display:grid;grid-template-columns:repeat(3,1fr);gap:4px">
        <div>Return: <b style="color:var(--up)">+${ms.totalReturn || 0}%</b></div>
        <div>Sharpe: <b>${(ms.sharpe || 0).toFixed(2)}</b></div>
        <div>Ann.: <b>~${ms.annualized || 0}%</b></div>
        <div>MaxDD: <b style="color:var(--down)">-${ms.maxDrawdown || 0}%</b></div>
        <div>Trans.: <b>${ms.transitions || 0}</b></div>
        <div>B&H ×2: +${ms.bhX2Return || 0}%</div>
      </div>
      <div style="margin-top:6px;color:var(--text-dim)">
        Filtre: ${(pea.metrics.transitions || 658) < 800 ? '✅' : '⚠️'} bloque ~76% des descentes → smart protection crashes
      </div>
    </div>`;

  // Draw charts
  drawPerfCompare();
  drawPEAChart();
}

function drawPEAChart() {
  const svg = document.getElementById('peaEquityChart');
  if (!svg || !DATA.pea) return;
  svg.innerHTML = '';

  const eq = DATA.pea.equity;
  const n = eq.length;
  if (n < 2) return;

  // Support both array format [d,v,bh1,bh2,lv] and object format {d,v,bh1,bh2}
  const getD = d => d.d || d[0];
  const getV = d => d.v ?? d[1];
  const getBh1 = d => d.bh1 ?? d[2];
  const getBh2 = d => d.bh2 ?? d[3];

  const pad = { l: 55, r: 10, t: 10, b: 25 };
  const W = 650, H = 300;
  const plotW = W - pad.l - pad.r;
  const plotH = H - pad.t - pad.b;

  let maxVal = 0;
  eq.forEach(d => { maxVal = Math.max(maxVal, getV(d), getBh1(d), getBh2(d)); });
  maxVal = Math.ceil(maxVal / 10000) * 10000;

  const xS = i => pad.l + (i / (n - 1)) * plotW;
  const yS = v => pad.t + plotH - (v / maxVal) * plotH;

  // Grid
  const step = maxVal > 200000 ? 50000 : 25000;
  for (let v = 0; v <= maxVal; v += step) {
    const y = yS(v);
    svg.appendChild(el('line', { x1: pad.l, x2: W - pad.r, y1: y, y2: y, stroke: 'var(--border)', 'stroke-width': 1 }));
    const label = v >= 1000 ? (v / 1000) + 'k' : v;
    const t = el('text', { x: pad.l - 6, y: y + 3, 'text-anchor': 'end', fill: 'var(--muted)', 'font-size': '10' });
    t.textContent = label;
    svg.appendChild(t);
  }

  // X labels (years)
  const years = {};
  eq.forEach((d, i) => {
    const yr = getD(d).slice(0, 4);
    if (!years[yr]) years[yr] = i;
  });
  Object.entries(years).forEach(([yr, i]) => {
    if (parseInt(yr) % 2 === 1) return;
    const t = el('text', { x: xS(i), y: H - 4, 'text-anchor': 'middle', fill: 'var(--muted)', 'font-size': '10' });
    t.textContent = yr;
    svg.appendChild(t);
  });

  // B&H ×1 line
  polyline(svg, eq.map((d, i) => [xS(i), yS(getBh1(d))]), 'var(--muted)', 1.5, '4 2');
  // B&H ×2 line
  polyline(svg, eq.map((d, i) => [xS(i), yS(getBh2(d))]), 'var(--warn)', 1.5);
  // Ladder line
  polyline(svg, eq.map((d, i) => [xS(i), yS(getV(d))]), 'var(--accent)', 2.5);
}

// ── Performance Compare Chart (% gain) ──
let perfPeriod = 'ALL';

function drawPerfCompare(period) {
  if (period) perfPeriod = period;
  const svg = document.getElementById('peaPerfChart');
  if (!svg || !DATA.pea || !DATA.pea.equity) return;
  svg.innerHTML = '';

  const allEq = DATA.pea.equity;
  if (allEq.length < 2) return;

  // Update period buttons
  document.querySelectorAll('.perf-period-btn').forEach(btn => {
    btn.style.fontWeight = btn.dataset.period === perfPeriod ? '700' : '400';
    btn.style.color = btn.dataset.period === perfPeriod ? 'var(--accent)' : 'var(--muted)';
  });

  // Filter by period
  const lastDate = allEq[allEq.length - 1].d;
  const lastMs = new Date(lastDate).getTime();
  const periodDays = { '1Y': 365, '3Y': 1095, '5Y': 1825, 'ALL': 999999 };
  const days = periodDays[perfPeriod] || 999999;
  const cutoffMs = lastMs - days * 86400000;
  const cutoff = new Date(cutoffMs).toISOString().slice(0, 10);

  const eq = perfPeriod === 'ALL' ? allEq : allEq.filter(d => d.d >= cutoff);
  const n = eq.length;
  if (n < 2) return;

  // Convert to percentage gain from first point in the period
  const baseV = eq[0].v;
  const baseBh1 = eq[0].bh1;
  const baseBh2 = eq[0].bh2;
  const pctV = eq.map(d => ((d.v - baseV) / baseV) * 100);
  const pctBh1 = eq.map(d => ((d.bh1 - baseBh1) / baseBh1) * 100);
  const pctBh2 = eq.map(d => ((d.bh2 - baseBh2) / baseBh2) * 100);

  // Find min/max
  let minPct = 0, maxPct = 0;
  for (let i = 0; i < n; i++) {
    minPct = Math.min(minPct, pctV[i], pctBh1[i], pctBh2[i]);
    maxPct = Math.max(maxPct, pctV[i], pctBh1[i], pctBh2[i]);
  }
  // Add margin
  const range = maxPct - minPct;
  minPct = Math.floor((minPct - range * 0.05) / 50) * 50;
  maxPct = Math.ceil((maxPct + range * 0.05) / 50) * 50;
  if (minPct > -10) minPct = -10;

  const pad = { l: 55, r: 10, t: 15, b: 25 };
  const W = 650, H = 320;
  const plotW = W - pad.l - pad.r;
  const plotH = H - pad.t - pad.b;

  const xS = i => pad.l + (i / (n - 1)) * plotW;
  const yS = v => pad.t + plotH - ((v - minPct) / (maxPct - minPct)) * plotH;

  // Grid lines
  const step = range > 2000 ? 500 : range > 500 ? 200 : range > 200 ? 100 : 50;
  for (let v = Math.ceil(minPct / step) * step; v <= maxPct; v += step) {
    const y = yS(v);
    svg.appendChild(el('line', { x1: pad.l, x2: W - pad.r, y1: y, y2: y, stroke: v === 0 ? 'var(--text-dim)' : 'var(--border)', 'stroke-width': v === 0 ? 1.5 : 1 }));
    const t = el('text', { x: pad.l - 6, y: y + 3, 'text-anchor': 'end', fill: 'var(--muted)', 'font-size': '10' });
    t.textContent = (v >= 0 ? '+' : '') + v + '%';
    svg.appendChild(t);
  }

  // X labels (years)
  const years = {};
  eq.forEach((d, i) => { const yr = d.d.slice(0, 4); if (!years[yr]) years[yr] = i; });
  Object.entries(years).forEach(([yr, i]) => {
    if (perfPeriod === 'ALL' && parseInt(yr) % 2 === 1) return;
    const t = el('text', { x: xS(i), y: H - 4, 'text-anchor': 'middle', fill: 'var(--muted)', 'font-size': '10' });
    t.textContent = yr;
    svg.appendChild(t);
  });

  // Draw lines: B&H PUST first (behind), then B&H LQQ, then Ladder on top
  polyline(svg, eq.map((d, i) => [xS(i), yS(pctBh1[i])]), 'var(--muted)', 1.5, '4 2');
  polyline(svg, eq.map((d, i) => [xS(i), yS(pctBh2[i])]), 'var(--warn)', 1.5);
  polyline(svg, eq.map((d, i) => [xS(i), yS(pctV[i])]), 'var(--accent)', 2.5);

  // End labels with final % values
  const finalV = pctV[n - 1];
  const finalBh1 = pctBh1[n - 1];
  const finalBh2 = pctBh2[n - 1];

  const addEndLabel = (val, color, yOff) => {
    const t = el('text', { x: W - pad.r + 2, y: yS(val) + yOff, fill: color, 'font-size': '11', 'font-weight': '600' });
    t.textContent = (val >= 0 ? '+' : '') + Math.round(val) + '%';
    svg.appendChild(t);
  };
  // Offset labels if too close
  const positions = [
    { val: finalV, color: 'var(--accent)', label: 'Ladder' },
    { val: finalBh2, color: 'var(--warn)', label: 'LQQ' },
    { val: finalBh1, color: 'var(--muted)', label: 'PUST' }
  ].sort((a, b) => b.val - a.val);
  let lastY = -999;
  positions.forEach(p => {
    let y = yS(p.val);
    if (Math.abs(y - lastY) < 14) y = lastY + 14;
    const t = el('text', { x: W - pad.r - 2, y: y + 4, 'text-anchor': 'end', fill: p.color, 'font-size': '10', 'font-weight': '600' });
    t.textContent = (p.val >= 0 ? '+' : '') + Math.round(p.val) + '%';
    svg.appendChild(t);
    lastY = y;
  });
}

// ── Ladder Transitions Chart (with period selector) ──
let ladderPeriod = '1M'; // default: 1 month

function drawLadderTransitions(period) {
  if (period) ladderPeriod = period;
  const svg = document.getElementById('ladderTransChart');
  const lt = DATA.ladderTransitions;
  if (!svg || !lt) return;
  svg.innerHTML = '';

  const allEq = lt.equity;
  const allTrans = lt.transitions;
  if (allEq.length < 2) return;

  // Filter by period
  const lastDate = allEq[allEq.length - 1].d;
  const lastMs = new Date(lastDate).getTime();
  const periodDays = { '1M': 30, '3M': 90, '6M': 180, '1Y': 365, 'ALL': 99999 };
  const days = periodDays[ladderPeriod] || 30;
  const cutoffMs = lastMs - days * 86400000;
  const cutoff = new Date(cutoffMs).toISOString().slice(0, 10);

  const eq = ladderPeriod === 'ALL' ? allEq : allEq.filter(d => d.d >= cutoff);
  const trans = ladderPeriod === 'ALL' ? allTrans : allTrans.filter(t => t.d >= cutoff);
  const n = eq.length;
  if (n < 2) return;

  // Update period buttons
  document.querySelectorAll('.ladder-period-btn').forEach(btn => {
    btn.style.fontWeight = btn.dataset.period === ladderPeriod ? '700' : '400';
    btn.style.color = btn.dataset.period === ladderPeriod ? 'var(--accent)' : 'var(--muted)';
  });

  const pad = { l: 55, r: 15, t: 15, b: 30 };
  const W = 650, H = 350;
  const plotW = W - pad.l - pad.r;
  const plotH = H - pad.t - pad.b;

  // Date→index for transitions
  const dateIdx = {};
  eq.forEach((d, i) => { dateIdx[d.d] = i; });

  // Normalize equity to LQQ price
  const peaD = DATA.pea || {};
  const entryLQQ = peaD.entryPriceLQQ || 8.42;
  const lastEqAll = allEq[allEq.length - 1].v;
  const norm = v => (v / lastEqAll) * entryLQQ;

  let minVal = Infinity, maxVal = 0;
  eq.forEach(d => {
    const nv = norm(d.v);
    maxVal = Math.max(maxVal, nv);
    minVal = Math.min(minVal, nv);
  });
  // Include reference lines in range if period <= 1Y
  const threshHigh = entryLQQ * 1.04;
  const threshLow = entryLQQ * 0.96;
  if (days <= 365) {
    maxVal = Math.max(maxVal, threshHigh);
    minVal = Math.min(minVal, threshLow);
  }
  // Add 5% padding
  const range = maxVal - minVal || 1;
  minVal = Math.max(0, minVal - range * 0.05);
  maxVal = maxVal + range * 0.05;

  const xS = i => pad.l + (i / (n - 1)) * plotW;
  const yS = v => pad.t + plotH - ((v - minVal) / (maxVal - minVal)) * plotH;

  // Grid — auto-step for LQQ price
  const rawStep = (maxVal - minVal) / 5;
  const mag = Math.pow(10, Math.floor(Math.log10(rawStep)));
  const gridStep = Math.ceil(rawStep / mag) * mag;
  const gridStart = Math.ceil(minVal / gridStep) * gridStep;
  for (let v = gridStart; v <= maxVal; v += gridStep) {
    const y = yS(v);
    svg.appendChild(el('line', { x1: pad.l, x2: W - pad.r, y1: y, y2: y, stroke: 'var(--border)', 'stroke-width': 0.5 }));
    const label = v >= 10 ? v.toFixed(1) + '€' : v.toFixed(2) + '€';
    const t = el('text', { x: pad.l - 6, y: y + 3, 'text-anchor': 'end', fill: 'var(--muted)', 'font-size': '10' });
    t.textContent = label;
    svg.appendChild(t);
  }

  // X labels
  if (days <= 90) {
    // Show week starts or day labels
    const shown = {};
    eq.forEach((d, i) => {
      const dt = new Date(d.d);
      // Show ~8 labels max
      const labelStep = Math.max(1, Math.floor(n / 8));
      if (i % labelStep === 0 || i === n - 1) {
        const label = d.d.slice(5); // MM-DD
        const t = el('text', { x: xS(i), y: H - 4, 'text-anchor': 'middle', fill: 'var(--muted)', 'font-size': '9' });
        t.textContent = label;
        svg.appendChild(t);
      }
    });
  } else if (days <= 400) {
    // Monthly labels
    const months = {};
    eq.forEach((d, i) => {
      const m = d.d.slice(0, 7);
      if (!months[m]) months[m] = i;
    });
    Object.entries(months).forEach(([m, i]) => {
      const t = el('text', { x: xS(i), y: H - 4, 'text-anchor': 'middle', fill: 'var(--muted)', 'font-size': '9' });
      t.textContent = m.slice(5) + '/' + m.slice(2, 4);
      svg.appendChild(t);
    });
  } else {
    // Yearly
    const years = {};
    eq.forEach((d, i) => {
      const yr = d.d.slice(0, 4);
      if (!years[yr]) years[yr] = i;
    });
    Object.entries(years).forEach(([yr, i]) => {
      if (parseInt(yr) % 2 === 1) return;
      const t = el('text', { x: xS(i), y: H - 4, 'text-anchor': 'middle', fill: 'var(--muted)', 'font-size': '10' });
      t.textContent = yr;
      svg.appendChild(t);
    });
  }

  // Level coloring bands — prominent
  const lvColors = ['rgba(34,197,94,0.18)', 'rgba(99,102,241,0.18)', 'rgba(239,68,68,0.18)'];
  const lvColorsSolid = ['#22c55e', '#6366f1', '#ef4444'];
  const lvNames = ['Niv 0 (×1)', 'Niv 1 (~×1.5)', 'Niv 2 (×2)'];
  for (let i = 0; i < n - 1; i++) {
    const x1 = xS(i), x2 = xS(i + 1);
    svg.appendChild(el('rect', {
      x: x1, y: pad.t, width: Math.max(x2 - x1, 1), height: plotH,
      fill: lvColors[eq[i].lv], opacity: 1
    }));
  }

  // Level labels on zoomed views — show level number at transition points
  if (days <= 180) {
    let prevLv = -1;
    for (let i = 0; i < n; i++) {
      if (eq[i].lv !== prevLv) {
        const lbl = el('text', {
          x: xS(i) + 3, y: pad.t + 12,
          'text-anchor': 'start', fill: lvColorsSolid[eq[i].lv],
          'font-size': '9', 'font-weight': '700', opacity: 0.8
        });
        lbl.textContent = 'Niv ' + eq[i].lv;
        svg.appendChild(lbl);
        prevLv = eq[i].lv;
      }
    }
  }

  // Equity line (normalized to LQQ price)
  polyline(svg, eq.map((d, i) => [xS(i), yS(norm(d.v))]), 'var(--accent)', 2);

  // Reference lines — entry price (dashed) and ±4% thresholds (dotted)
  if (days <= 365) {
    // Dashed line — entry price LQQ
    const yEntry = yS(entryLQQ);
    svg.appendChild(el('line', { x1: pad.l, x2: W - pad.r, y1: yEntry, y2: yEntry,
      stroke: 'var(--fg)', 'stroke-width': 1.2, 'stroke-dasharray': '8,4', opacity: 0.6 }));
    const tEntry = el('text', { x: W - pad.r - 2, y: yEntry - 4, 'text-anchor': 'end',
      fill: 'var(--fg)', 'font-size': '9', 'font-weight': '600', opacity: 0.7 });
    tEntry.textContent = 'Achat ' + entryLQQ.toFixed(2) + '€';
    svg.appendChild(tEntry);

    // Dotted lines — thresholds ±4%
    const yHigh = yS(threshHigh);
    svg.appendChild(el('line', { x1: pad.l, x2: W - pad.r, y1: yHigh, y2: yHigh,
      stroke: 'var(--warn)', 'stroke-width': 1, 'stroke-dasharray': '3,3', opacity: 0.7 }));
    const tHigh = el('text', { x: W - pad.r - 2, y: yHigh - 4, 'text-anchor': 'end',
      fill: 'var(--warn)', 'font-size': '9', opacity: 0.7 });
    tHigh.textContent = '↓ ' + threshHigh.toFixed(2) + '€ (+4%)';
    svg.appendChild(tHigh);

    const yLow = yS(threshLow);
    svg.appendChild(el('line', { x1: pad.l, x2: W - pad.r, y1: yLow, y2: yLow,
      stroke: 'var(--warn)', 'stroke-width': 1, 'stroke-dasharray': '3,3', opacity: 0.7 }));
    const tLow = el('text', { x: W - pad.r - 2, y: yLow + 10, 'text-anchor': 'end',
      fill: 'var(--warn)', 'font-size': '9', opacity: 0.7 });
    tLow.textContent = '↓ ' + threshLow.toFixed(2) + '€ (−4%)';
    svg.appendChild(tLow);
  }

  // Level strip at bottom — thicker
  const stripY = H - pad.b + 8;
  const stripH = 8;
  for (let i = 0; i < n - 1; i++) {
    const x1 = xS(i), x2 = xS(i + 1);
    svg.appendChild(el('rect', {
      x: x1, y: stripY, width: Math.max(x2 - x1, 1), height: stripH,
      fill: lvColorsSolid[eq[i].lv], opacity: 0.6, rx: 1
    }));
  }

  // Stats — show days per level + transitions count
  const lvDays = [0, 0, 0];
  eq.forEach(d => { lvDays[d.lv] = (lvDays[d.lv] || 0) + 1; });
  const totalTrans = trans.length;
  const statsEl = document.getElementById('ladderTransStats');
  if (statsEl) {
    statsEl.innerHTML = `
      <div><span style="display:inline-block;width:10px;height:10px;border-radius:2px;background:${lvColorsSolid[2]};margin-right:4px;vertical-align:middle"></span> <b>Niv 2</b> ${lvDays[2]}j (${(lvDays[2]/n*100).toFixed(0)}%)</div>
      <div><span style="display:inline-block;width:10px;height:10px;border-radius:2px;background:${lvColorsSolid[1]};margin-right:4px;vertical-align:middle"></span> <b>Niv 1</b> ${lvDays[1]}j (${(lvDays[1]/n*100).toFixed(0)}%)</div>
      <div><span style="display:inline-block;width:10px;height:10px;border-radius:2px;background:${lvColorsSolid[0]};margin-right:4px;vertical-align:middle"></span> <b>Niv 0</b> ${lvDays[0]}j (${(lvDays[0]/n*100).toFixed(0)}%)</div>
      <div style="margin-top:4px"><b>${totalTrans}</b> transitions / ${n}j</div>
    `;
  }
}

// ── Date badges on tabs ──
function renderTabDates() {
  const tabDates = {
    position: DATA.position?.last_updated || DATA.lastUpdate,
    analyse: DATA.algo?.date || DATA.lastUpdate,
    pea: DATA.pea?.lastUpdate || DATA.lastUpdate,
    tori: DATA.algo?.date || DATA.lastUpdate
  };
  document.querySelectorAll('.tab').forEach(tab => {
    const key = tab.dataset.tab;
    const date = tabDates[key];
    if (!date) return;
    // Remove existing badge if any
    const old = tab.querySelector('.tab-date');
    if (old) old.remove();
    const badge = document.createElement('span');
    badge.className = 'tab-date';
    badge.textContent = date.slice(5).replace('-', '/');
    badge.style.cssText = 'font-size:10px;color:var(--muted);margin-left:4px;font-weight:400;';
    tab.appendChild(badge);
  });
}

// ── Init ──
function init() {
  // Tabs MUST initialize even if data rendering fails
  initTabs();

  try {
    computeIndicators();
    renderFromData();
  } catch (e) { console.error('renderFromData error:', e); }

  try { renderPEA(); } catch (e) { console.error('renderPEA error:', e); }
  try { drawLadderTransitions(); } catch (e) { console.error('drawLadderTransitions error:', e); }

  // Restore saved price
  try {
    const p = localStorage.getItem('rklb_p'), r = localStorage.getItem('rklb_r');
    if (p) document.getElementById('priceInput').value = p;
    if (r) document.getElementById('rateInput').value = r;
  } catch (e) { }

  try {
    const pi = document.getElementById('priceInput');
    const ri = document.getElementById('rateInput');
    if (pi) pi.addEventListener('input', updateSimulator);
    if (ri) ri.addEventListener('input', updateSimulator);
    updateSimulator();
  } catch (e) { console.error('simulator error:', e); }

  try { drawSwingChart(); } catch (e) { console.error('drawSwingChart error:', e); }
  try { drawSSChart(); } catch (e) { console.error('drawSSChart error:', e); }
  try { drawToriChart(); } catch (e) { console.error('drawToriChart error:', e); }
  try { renderTabDates(); } catch (e) { console.error('renderTabDates error:', e); }
}

// DATA is loaded async — wait for data-ready event from loader
document.addEventListener('data-ready', init);
