// ═══════════════════════════════════════════════════════════
// RKLB Dashboard — indicators.js
// Fonctions de calcul technique (ne change jamais)
// ═══════════════════════════════════════════════════════════

function sma(arr, p) {
  const r = [];
  for (let i = 0; i < arr.length; i++) {
    if (i < p - 1) { r.push(null); continue; }
    let s = 0;
    for (let j = i - p + 1; j <= i; j++) s += arr[j];
    r.push(s / p);
  }
  return r;
}

function ema(arr, p) {
  const r = [arr[0]];
  const k = 2 / (p + 1);
  for (let i = 1; i < arr.length; i++) r.push(arr[i] * k + r[i - 1] * (1 - k));
  return r;
}

function rsi(arr, p) {
  const r = [null];
  const gains = [], losses = [];
  for (let i = 1; i < arr.length; i++) {
    const d = arr[i] - arr[i - 1];
    gains.push(d > 0 ? d : 0);
    losses.push(d < 0 ? -d : 0);
  }
  let ag = 0, al = 0;
  for (let i = 0; i < p; i++) { ag += gains[i]; al += losses[i]; }
  ag /= p; al /= p;
  r.push(...Array(p - 1).fill(null));
  r.push(100 - 100 / (1 + ag / (al + 1e-10)));
  for (let i = p; i < gains.length; i++) {
    ag = (ag * (p - 1) + gains[i]) / p;
    al = (al * (p - 1) + losses[i]) / p;
    r.push(100 - 100 / (1 + ag / (al + 1e-10)));
  }
  return r;
}

function adx(h, l, c, p) {
  const tr_ = [0], pdm = [0], mdm = [0];
  for (let i = 1; i < c.length; i++) {
    tr_.push(Math.max(h[i] - l[i], Math.abs(h[i] - c[i - 1]), Math.abs(l[i] - c[i - 1])));
    const up = h[i] - h[i - 1], dn = l[i - 1] - l[i];
    pdm.push(up > dn && up > 0 ? up : 0);
    mdm.push(dn > up && dn > 0 ? dn : 0);
  }
  const str = ema(tr_, p), spdm = ema(pdm, p), smdm = ema(mdm, p);
  const dip = [], dim = [], dx = [];
  for (let i = 0; i < c.length; i++) {
    const dp = 100 * spdm[i] / (str[i] + 1e-10);
    const dm = 100 * smdm[i] / (str[i] + 1e-10);
    dip.push(dp); dim.push(dm);
    dx.push(100 * Math.abs(dp - dm) / (dp + dm + 1e-10));
  }
  return { adx: ema(dx, p), dip, dim };
}

function macd(arr, f, s, sg) {
  const ef = ema(arr, f), es = ema(arr, s);
  const ml = ef.map((v, i) => v - es[i]);
  const sl = ema(ml, sg);
  const hist = ml.map((v, i) => v - sl[i]);
  return { macd: ml, signal: sl, hist };
}

// ── Computed indicator arrays ──
let closes, highs, lows, dates, N;
let SMA20, BB_STD, BB_U, BB_L, RSI_ARR, EMA9, EMA21, ADX_DATA, MACD_DATA, BB_DATA;

function computeIndicators() {
  const ohlcv = DATA.ohlcv;
  closes = ohlcv.map(d => d[4]);
  highs = ohlcv.map(d => d[2]);
  lows = ohlcv.map(d => d[3]);
  dates = ohlcv.map(d => new Date(d[0]));
  N = closes.length;

  SMA20 = sma(closes, 20);
  BB_STD = [];
  for (let i = 0; i < N; i++) {
    if (i < 19) { BB_STD.push(null); continue; }
    let s = 0;
    for (let j = i - 19; j <= i; j++) s += (closes[j] - SMA20[i]) ** 2;
    BB_STD.push(Math.sqrt(s / 20));
  }
  BB_U = SMA20.map((v, i) => v !== null && BB_STD[i] !== null ? v + 2 * BB_STD[i] : null);
  BB_L = SMA20.map((v, i) => v !== null && BB_STD[i] !== null ? v - 2 * BB_STD[i] : null);
  RSI_ARR = rsi(closes, 14);
  EMA9 = ema(closes, 9);
  EMA21 = ema(closes, 21);
  ADX_DATA = adx(highs, lows, closes, 14);
  MACD_DATA = macd(closes, 12, 26, 9);

  // BB_DATA for Swing Sell chart (%B panel)
  const pctB = [];
  for (let i = 0; i < N; i++) {
    if (BB_U[i] !== null && BB_L[i] !== null && (BB_U[i] - BB_L[i]) > 0) {
      pctB.push((closes[i] - BB_L[i]) / (BB_U[i] - BB_L[i]));
    } else {
      pctB.push(null);
    }
  }
  BB_DATA = { upper: BB_U, lower: BB_L, sma: SMA20, pctB };
}
