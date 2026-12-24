-- =============================================================================
-- RKLB Trading System — Supabase PostgreSQL Schema
-- =============================================================================
-- Run this in Supabase SQL Editor (supabase.com > project > SQL Editor)
-- =============================================================================

-- ─── 1. Prix historiques daily (remplace rklb_daily.csv) ─────────────────────
CREATE TABLE IF NOT EXISTS prices_daily (
    id          BIGINT GENERATED ALWAYS AS IDENTITY PRIMARY KEY,
    ticker      TEXT NOT NULL,
    date        DATE NOT NULL,
    open        NUMERIC(12,4),
    high        NUMERIC(12,4),
    low         NUMERIC(12,4),
    close       NUMERIC(12,4) NOT NULL,
    volume      BIGINT,
    adj_close   NUMERIC(12,4),
    source      TEXT DEFAULT 'yfinance',  -- quelle API a fourni la donnée
    created_at  TIMESTAMPTZ DEFAULT now(),
    UNIQUE(ticker, date)
);

CREATE INDEX idx_prices_daily_ticker_date ON prices_daily(ticker, date DESC);

-- ─── 2. Prix intraday (horaires pendant market hours) ────────────────────────
CREATE TABLE IF NOT EXISTS prices_intraday (
    id          BIGINT GENERATED ALWAYS AS IDENTITY PRIMARY KEY,
    ticker      TEXT NOT NULL,
    timestamp   TIMESTAMPTZ NOT NULL,
    open        NUMERIC(12,4),
    high        NUMERIC(12,4),
    low         NUMERIC(12,4),
    close       NUMERIC(12,4) NOT NULL,
    volume      BIGINT,
    source      TEXT DEFAULT 'yfinance',
    created_at  TIMESTAMPTZ DEFAULT now(),
    UNIQUE(ticker, timestamp)
);

CREATE INDEX idx_prices_intraday_ticker_ts ON prices_intraday(ticker, timestamp DESC);

-- ─── 3. Signaux générés par le pipeline (audit trail complet) ────────────────
CREATE TABLE IF NOT EXISTS signals (
    id              BIGINT GENERATED ALWAYS AS IDENTITY PRIMARY KEY,
    timestamp       TIMESTAMPTZ NOT NULL DEFAULT now(),
    ticker          TEXT NOT NULL DEFAULT 'RKLB',
    strategy        TEXT NOT NULL,           -- 'mean_reversion' | 'swing_sell' | 'tori_trendline'
    signal_type     TEXT NOT NULL,           -- 'buy' | 'sell' | 'watch_buy' | 'watch_sell' | 'none'
    strength        INT NOT NULL DEFAULT 0,  -- 0-4
    pct_b           NUMERIC(6,4),
    rsi             NUMERIC(5,2),
    cci             NUMERIC(8,2),
    close           NUMERIC(12,4),
    target_price    NUMERIC(12,4),
    rules_met       TEXT[],                  -- array of rule descriptions
    signal_text     TEXT,                    -- human-readable signal description
    pipeline_run_id TEXT,                    -- to group signals from same pipeline run
    created_at      TIMESTAMPTZ DEFAULT now()
);

CREATE INDEX idx_signals_ticker_ts ON signals(ticker, timestamp DESC);
CREATE INDEX idx_signals_strategy ON signals(strategy, timestamp DESC);
CREATE INDEX idx_signals_strength ON signals(strength DESC) WHERE strength >= 2;

-- ─── 4. Journal de trades ────────────────────────────────────────────────────
CREATE TABLE IF NOT EXISTS trades (
    id              BIGINT GENERATED ALWAYS AS IDENTITY PRIMARY KEY,
    ticker          TEXT NOT NULL DEFAULT 'RKLB',
    strategy        TEXT NOT NULL,           -- quelle stratégie a motivé le trade
    side            TEXT NOT NULL,           -- 'buy' | 'sell'

    -- Entrée
    entry_date      DATE NOT NULL,
    entry_price     NUMERIC(12,4) NOT NULL,
    entry_price_eur NUMERIC(12,4),
    shares          INT NOT NULL,
    entry_signal_id BIGINT REFERENCES signals(id),
    entry_reason    TEXT,                    -- ex: "%B=0.12, RSI=28 → signal fort"

    -- Sortie (NULL si trade ouvert)
    exit_date       DATE,
    exit_price      NUMERIC(12,4),
    exit_price_eur  NUMERIC(12,4),
    exit_signal_id  BIGINT REFERENCES signals(id),
    exit_reason     TEXT,                    -- ex: "target +3% atteint" | "stop loss"

    -- Résultats (calculés à la clôture)
    pnl_usd         NUMERIC(12,2),
    pnl_eur         NUMERIC(12,2),
    pnl_pct         NUMERIC(6,3),
    hold_days        INT,
    bonus_parts      NUMERIC(8,2),          -- pour swing sell: parts gagnées

    -- Méta
    status          TEXT NOT NULL DEFAULT 'open',  -- 'open' | 'closed' | 'cancelled'
    broker          TEXT DEFAULT 'trade_republic',
    notes           TEXT,
    created_at      TIMESTAMPTZ DEFAULT now(),
    updated_at      TIMESTAMPTZ DEFAULT now()
);

CREATE INDEX idx_trades_ticker_status ON trades(ticker, status);
CREATE INDEX idx_trades_strategy ON trades(strategy);

-- ─── 5. Apprentissage — leçons tirées de chaque trade clos ──────────────────
CREATE TABLE IF NOT EXISTS trade_lessons (
    id              BIGINT GENERATED ALWAYS AS IDENTITY PRIMARY KEY,
    trade_id        BIGINT NOT NULL REFERENCES trades(id),

    -- Comparaison backtest vs réalité
    expected_pnl_pct    NUMERIC(6,3),       -- PnL attendu (d'après backtest)
    actual_pnl_pct      NUMERIC(6,3),       -- PnL réel
    deviation_pct       NUMERIC(6,3),       -- écart
    expected_hold_days  INT,
    actual_hold_days    INT,

    -- Contexte marché au moment du trade
    market_regime       TEXT,                -- 'trending_up' | 'trending_down' | 'range' | 'volatile'
    vix_at_entry        NUMERIC(6,2),
    qqq_change_pct      NUMERIC(6,3),       -- perf QQQ pendant le trade
    volume_ratio        NUMERIC(6,3),       -- volume vs avg au moment du signal

    -- La leçon
    outcome             TEXT NOT NULL,       -- 'win' | 'loss' | 'breakeven' | 'timeout'
    lesson_text         TEXT,                -- description libre de ce qu'on a appris
    param_adjustment    TEXT,                -- suggestion de changement de param
    should_adjust       BOOLEAN DEFAULT false,

    created_at          TIMESTAMPTZ DEFAULT now()
);

-- ─── 6. Versions des paramètres de stratégie ────────────────────────────────
CREATE TABLE IF NOT EXISTS strategy_versions (
    id              BIGINT GENERATED ALWAYS AS IDENTITY PRIMARY KEY,
    strategy        TEXT NOT NULL,
    version         INT NOT NULL,
    params          JSONB NOT NULL,          -- {"pctB_threshold": 0.15, "target_pct": 0.03, ...}
    valid_from      DATE NOT NULL,
    valid_to        DATE,                    -- NULL = version active

    -- Performance tracking
    backtest_winrate    NUMERIC(5,2),
    backtest_trades     INT,
    live_winrate        NUMERIC(5,2),
    live_trades         INT,

    reason_for_change   TEXT,                -- pourquoi on a changé les params
    created_at          TIMESTAMPTZ DEFAULT now(),

    UNIQUE(strategy, version)
);

-- ─── 7. Runs du pipeline (pour traçabilité) ─────────────────────────────────
CREATE TABLE IF NOT EXISTS pipeline_runs (
    id              TEXT PRIMARY KEY,         -- UUID ou timestamp-based
    started_at      TIMESTAMPTZ NOT NULL DEFAULT now(),
    finished_at     TIMESTAMPTZ,
    status          TEXT DEFAULT 'running',   -- 'running' | 'success' | 'error'

    tickers_processed TEXT[],
    signals_generated INT DEFAULT 0,
    alerts_sent       INT DEFAULT 0,
    data_source       TEXT,                   -- 'yfinance' | 'twelve_data' | 'alpha_vantage'

    error_message     TEXT,
    duration_seconds   NUMERIC(8,2),

    created_at      TIMESTAMPTZ DEFAULT now()
);

-- ─── 8. Taux de change EUR/USD historique ────────────────────────────────────
CREATE TABLE IF NOT EXISTS fx_rates (
    id          BIGINT GENERATED ALWAYS AS IDENTITY PRIMARY KEY,
    pair        TEXT NOT NULL DEFAULT 'EUR/USD',
    date        DATE NOT NULL,
    rate        NUMERIC(10,6) NOT NULL,
    source      TEXT DEFAULT 'yfinance',
    created_at  TIMESTAMPTZ DEFAULT now(),
    UNIQUE(pair, date)
);

-- ─── 9. Vue : résumé performance par stratégie ──────────────────────────────
CREATE OR REPLACE VIEW strategy_performance AS
SELECT
    t.strategy,
    COUNT(*) FILTER (WHERE t.status = 'closed') AS total_trades,
    COUNT(*) FILTER (WHERE t.status = 'closed' AND t.pnl_pct > 0) AS wins,
    COUNT(*) FILTER (WHERE t.status = 'closed' AND t.pnl_pct <= 0) AS losses,
    ROUND(
        100.0 * COUNT(*) FILTER (WHERE t.status = 'closed' AND t.pnl_pct > 0)
        / NULLIF(COUNT(*) FILTER (WHERE t.status = 'closed'), 0), 1
    ) AS winrate_pct,
    ROUND(AVG(t.pnl_pct) FILTER (WHERE t.status = 'closed'), 3) AS avg_pnl_pct,
    ROUND(AVG(t.hold_days) FILTER (WHERE t.status = 'closed'), 1) AS avg_hold_days,
    SUM(t.pnl_eur) FILTER (WHERE t.status = 'closed') AS total_pnl_eur,
    SUM(t.bonus_parts) FILTER (WHERE t.status = 'closed') AS total_bonus_parts,
    COUNT(*) FILTER (WHERE t.status = 'open') AS open_trades,
    -- Dernière leçon
    (SELECT tl.lesson_text FROM trade_lessons tl
     WHERE tl.trade_id = MAX(t.id) LIMIT 1) AS last_lesson
FROM trades t
GROUP BY t.strategy;

-- ─── 10. Vue : signaux forts récents ─────────────────────────────────────────
CREATE OR REPLACE VIEW recent_strong_signals AS
SELECT
    s.timestamp,
    s.ticker,
    s.strategy,
    s.signal_type,
    s.strength,
    s.pct_b,
    s.rsi,
    s.close,
    s.target_price,
    s.signal_text
FROM signals s
WHERE s.strength >= 2
  AND s.timestamp > now() - INTERVAL '30 days'
ORDER BY s.timestamp DESC;

-- ─── 11. Seed : paramètres de stratégie actuels ─────────────────────────────
INSERT INTO strategy_versions (strategy, version, params, valid_from, backtest_winrate, backtest_trades, reason_for_change)
VALUES
    ('mean_reversion', 1,
     '{"pctB_threshold_strong": 0.15, "pctB_threshold_watch": 0.20, "rsi_confirm": 30, "target_pct": 0.03, "max_hold_days": 30}'::jsonb,
     '2026-12-24', 100.0, 5, 'Initial params from 135-bar backtest'),
    ('swing_sell', 1,
     '{"pctB_threshold_strong": 0.80, "pctB_threshold_watch": 0.70, "rsi_confirm": 70, "rachat_pct": 0.03, "max_hold_days": 30}'::jsonb,
     '2026-12-24', 100.0, 5, 'Initial params from 135-bar backtest')
ON CONFLICT DO NOTHING;

-- ─── RLS : permettre l'accès via service_role key ────────────────────────────
-- (GitHub Actions utilise la service_role key, pas l'anon key)
ALTER TABLE prices_daily ENABLE ROW LEVEL SECURITY;
ALTER TABLE prices_intraday ENABLE ROW LEVEL SECURITY;
ALTER TABLE signals ENABLE ROW LEVEL SECURITY;
ALTER TABLE trades ENABLE ROW LEVEL SECURITY;
ALTER TABLE trade_lessons ENABLE ROW LEVEL SECURITY;
ALTER TABLE strategy_versions ENABLE ROW LEVEL SECURITY;
ALTER TABLE pipeline_runs ENABLE ROW LEVEL SECURITY;
ALTER TABLE fx_rates ENABLE ROW LEVEL SECURITY;

-- Policy : service_role a accès total (c'est la clé utilisée par le pipeline)
-- L'anon key n'a accès à rien (sécurité)
CREATE POLICY "service_role_all" ON prices_daily FOR ALL USING (true) WITH CHECK (true);
CREATE POLICY "service_role_all" ON prices_intraday FOR ALL USING (true) WITH CHECK (true);
CREATE POLICY "service_role_all" ON signals FOR ALL USING (true) WITH CHECK (true);
CREATE POLICY "service_role_all" ON trades FOR ALL USING (true) WITH CHECK (true);
CREATE POLICY "service_role_all" ON trade_lessons FOR ALL USING (true) WITH CHECK (true);
CREATE POLICY "service_role_all" ON strategy_versions FOR ALL USING (true) WITH CHECK (true);
CREATE POLICY "service_role_all" ON pipeline_runs FOR ALL USING (true) WITH CHECK (true);
CREATE POLICY "service_role_all" ON fx_rates FOR ALL USING (true) WITH CHECK (true);
