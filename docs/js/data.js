// RKLB Dashboard — data loader
// Charge les données depuis docs/data/*.json
// Le brief écrit UNIQUEMENT dans docs/data/ — ce fichier n'est JAMAIS modifié par le brief.

const DATA = {};

(async function loadData() {
  const files = ['meta', 'position', 'market', 'swings', 'catalysts', 'pea', 'algo', 'ladder_transitions'];
  const base = 'data/';

  try {
    const results = await Promise.all(
      files.map(f => fetch(base + f + '.json?v=' + Date.now()).then(r => {
        if (!r.ok) { console.warn(f + '.json: ' + r.status); return null; }
        return r.json();
      }).catch(e => { console.warn(f + '.json fetch failed:', e); return null; }))
    );

    // meta.json → top-level keys (lastUpdate, briefDate)
    if (results[0]) Object.assign(DATA, results[0]);
    // position.json → DATA.position
    DATA.position = results[1] || { status: 'holding', shares: 0, pru_eur: 0, bilan: {} };
    // market.json → DATA.ohlcv, DATA.score
    if (results[2]) Object.assign(DATA, results[2]);
    // swings.json → DATA.swings
    DATA.swings = results[3] || [];
    // catalysts.json → DATA.catalysts
    DATA.catalysts = results[4] || [];
    // pea.json → DATA.pea
    DATA.pea = results[5] || null;
    // algo.json → DATA.algo
    DATA.algo = results[6] || { strategies: {}, consensus: { bullish: 0, total: 0, verdict: '—', verdict_emoji: '—', detail: '' }, backtest_note: '' };
    // ladder_transitions.json → DATA.ladderTransitions
    DATA.ladderTransitions = results[7] || null;

    // --- Computed fields (derived from raw data) ---

    // swingBilan — computed from swings + position
    const swings = DATA.swings;
    const pos = DATA.position;
    const totalGain = swings.reduce((a, s) => a + (s.gain_eur || 0), 0);
    const totalBonus = swings.reduce((a, s) => a + (s.bonus_parts || 0), 0);
    const wins = swings.filter(s => (s.gain_eur || 0) > 0).length;
    DATA.swingBilan = {
      count: swings.length,
      winRate: wins + '/' + swings.length,
      totalGain: Math.round(totalGain),
      totalBonus: Math.round(totalBonus * 10) / 10,
    };

    // fiscal — PFU 30% sur plus-values CTO Trade Republic
    // PV taxable = gain swing total (approximation — le vrai calcul fiscal
    // utilise le PMP, mais pour l'affichage dashboard c'est suffisant)
    const pvTaxable = Math.round(totalGain);
    const ir128 = Math.round(pvTaxable * 0.128);
    const ps172 = Math.round(pvTaxable * 0.172);
    DATA.fiscal = {
      pv_taxables: pvTaxable,
      ir_128: ir128,
      ps_172: ps172,
      pfu_total: ir128 + ps172,
      note: 'PFU 30% (12,8% IR + 17,2% PS). Estimation sur gains swing. Provision XEON recommandée.'
    };

    // Signal ready
    document.dispatchEvent(new Event('data-ready'));
  } catch (err) {
    console.error('Erreur chargement données:', err);
    document.body.innerHTML += '<div style="color:red;padding:20px;text-align:center">Erreur chargement données : ' + err.message + '</div>';
  }
})();
