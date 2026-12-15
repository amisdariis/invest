// RKLB Dashboard — data loader
// Charge les données depuis docs/data/*.json
// Le brief écrit UNIQUEMENT dans docs/data/ — ce fichier n'est JAMAIS modifié.

const DATA = {};

(async function loadData() {
  const files = ['meta', 'position', 'market', 'swings', 'catalysts', 'pea'];
  const base = 'data/';

  try {
    const results = await Promise.all(
      files.map(f => fetch(base + f + '.json?v=' + Date.now()).then(r => {
        if (!r.ok) throw new Error(f + ': ' + r.status);
        return r.json();
      }))
    );

    // meta.json → top-level keys
    Object.assign(DATA, results[0]);
    // position.json → DATA.position
    DATA.position = results[1];
    // market.json → DATA.ohlcv, DATA.score, DATA.algos, DATA.trendlines
    Object.assign(DATA, results[2]);
    // swings.json → DATA.swings
    DATA.swings = results[3];
    // catalysts.json → DATA.catalysts
    DATA.catalysts = results[4];
    // pea.json → DATA.pea
    DATA.pea = results[5];

    // Signal ready
    document.dispatchEvent(new Event('data-ready'));
  } catch (err) {
    console.error('Erreur chargement données:', err);
    document.body.innerHTML += '<div style="color:red;padding:20px;text-align:center">Erreur chargement données : ' + err.message + '</div>';
  }
})();
