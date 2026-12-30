-- Units: money is integer cents, shares are integer micro-shares (1 share =
-- 1,000,000). Brokers report fractional shares to 6 decimals.

-- ---------- dimensions ----------
CREATE TABLE IF NOT EXISTS dim_account (
    account_id TEXT PRIMARY KEY,
    name       TEXT NOT NULL,
    kind       TEXT NOT NULL CHECK (kind IN ('self', 'managed', 'agentic'))
);

-- One row per label change. dim_theme turns these into validity ranges.
CREATE TABLE IF NOT EXISTS theme_label (
    symbol        TEXT NOT NULL,
    theme         TEXT NOT NULL,
    effective_day TEXT NOT NULL,
    PRIMARY KEY (symbol, effective_day)
);

-- SCD Type 2: a label holds from valid_from (inclusive) to valid_to (exclusive).
CREATE VIEW IF NOT EXISTS dim_theme AS
SELECT symbol, theme, effective_day AS valid_from,
       LEAD(effective_day, 1, '9999-12-31')
           OVER (PARTITION BY symbol ORDER BY effective_day) AS valid_to
FROM theme_label;

-- ---------- raw layer: what the files said ----------
CREATE TABLE IF NOT EXISTS raw_activity (
    account_id  TEXT NOT NULL REFERENCES dim_account (account_id),
    source_file TEXT NOT NULL,
    line_no     INTEGER NOT NULL,
    payload     TEXT NOT NULL,
    PRIMARY KEY (account_id, source_file, line_no)
);

CREATE TABLE IF NOT EXISTS rejects (
    account_id  TEXT NOT NULL,
    source_file TEXT NOT NULL,
    line_no     INTEGER NOT NULL,
    reason      TEXT NOT NULL,
    payload     TEXT NOT NULL,
    PRIMARY KEY (account_id, source_file, line_no)
);

CREATE TABLE IF NOT EXISTS raw_positions (
    snapshot_day TEXT NOT NULL,
    account_id   TEXT NOT NULL REFERENCES dim_account (account_id),
    symbol       TEXT NOT NULL,
    qty_micro    INTEGER NOT NULL,
    loaded_at    TEXT NOT NULL,
    UNIQUE (snapshot_day, account_id, symbol, loaded_at)
);

-- ---------- clean facts ----------
CREATE TABLE IF NOT EXISTS fact_activity (
    activity_key TEXT PRIMARY KEY,
    account_id   TEXT NOT NULL REFERENCES dim_account (account_id),
    day          TEXT NOT NULL CHECK (day GLOB '????-??-??'),
    kind         TEXT NOT NULL CHECK (kind IN ('buy', 'sell', 'split', 'dividend',
                                               'interest', 'fee', 'transfer')),
    symbol       TEXT,
    qty_micro    INTEGER NOT NULL CHECK (qty_micro >= 0),
    amount_cents INTEGER NOT NULL,   -- signed: negative means cash left the account
    traded_at    TEXT,               -- UTC fill time; NULL when the file only has a date
    CHECK (kind NOT IN ('buy', 'sell', 'split') OR (symbol IS NOT NULL AND qty_micro > 0)),
    CHECK (kind <> 'buy'  OR amount_cents <= 0),
    CHECK (kind <> 'sell' OR amount_cents >= 0)
);

-- Equality columns first, range column last.
CREATE INDEX IF NOT EXISTS idx_activity_account_symbol_day
    ON fact_activity (account_id, symbol, day);

-- close_cents is the price you could have traded at that day (not split-adjusted),
-- so shares x close is right on every date. adj_close is a total-return series used
-- only for percentage changes, never for dollars.
CREATE TABLE IF NOT EXISTS fact_price_daily (
    symbol      TEXT NOT NULL,
    day         TEXT NOT NULL,
    close_cents INTEGER NOT NULL CHECK (close_cents > 0),
    adj_close   REAL NOT NULL CHECK (adj_close > 0),
    PRIMARY KEY (symbol, day)
);

-- Write-once: the loader never updates a recommendation after it lands.
CREATE TABLE IF NOT EXISTS recommendations (
    rec_id     TEXT PRIMARY KEY,
    audit_day  TEXT NOT NULL,
    account_id TEXT NOT NULL REFERENCES dim_account (account_id),
    symbol     TEXT NOT NULL,
    action     TEXT NOT NULL CHECK (action IN ('buy', 'sell', 'trim', 'hold')),
    size_cents INTEGER CHECK (size_cents IS NULL OR size_cents >= 0),
    issued_at  TEXT                  -- UTC time the audit was written; NULL when not known
);

-- What the newest audit says right now. Replaced on every load, unlike the table above.
CREATE TABLE IF NOT EXISTS current_advice (
    rec_id     TEXT PRIMARY KEY,
    audit_day  TEXT NOT NULL,
    account_id TEXT NOT NULL REFERENCES dim_account (account_id),
    symbol     TEXT NOT NULL,
    action     TEXT NOT NULL CHECK (action IN ('buy', 'sell', 'trim', 'hold')),
    size_cents INTEGER,
    reason     TEXT NOT NULL
);

-- ---------- derived: rebuilt from the facts on every run ----------
CREATE TABLE IF NOT EXISTS fact_lot_match (
    sell_key       TEXT NOT NULL REFERENCES fact_activity (activity_key),
    buy_key        TEXT NOT NULL REFERENCES fact_activity (activity_key),
    qty_micro      INTEGER NOT NULL,
    cost_cents     INTEGER NOT NULL,
    proceeds_cents INTEGER NOT NULL,
    PRIMARY KEY (sell_key, buy_key)
);

CREATE TABLE IF NOT EXISTS open_lot (
    buy_key    TEXT PRIMARY KEY REFERENCES fact_activity (activity_key),
    account_id TEXT NOT NULL,
    symbol     TEXT NOT NULL,
    qty_micro  INTEGER NOT NULL,
    cost_cents INTEGER NOT NULL
);

CREATE TABLE IF NOT EXISTS build_issue (
    account_id TEXT NOT NULL,
    symbol     TEXT NOT NULL,
    issue      TEXT NOT NULL,
    PRIMARY KEY (account_id, symbol, issue)
);

CREATE TABLE IF NOT EXISTS fact_position_daily (
    account_id  TEXT NOT NULL,
    day         TEXT NOT NULL,
    symbol      TEXT NOT NULL,
    qty_micro   INTEGER NOT NULL,
    value_cents INTEGER,             -- NULL when there is no price yet
    PRIMARY KEY (account_id, day, symbol)
);

CREATE TABLE IF NOT EXISTS fact_account_daily (
    account_id        TEXT NOT NULL,
    day               TEXT NOT NULL,
    value_cents       INTEGER NOT NULL,
    contributed_cents INTEGER NOT NULL,
    flow_cents        INTEGER NOT NULL,
    PRIMARY KEY (account_id, day)
);

-- ---------- views the queries in sql/ read ----------
CREATE VIEW IF NOT EXISTS accounts AS SELECT * FROM dim_account;
CREATE VIEW IF NOT EXISTS prices   AS SELECT symbol, day, close_cents FROM fact_price_daily;

CREATE VIEW IF NOT EXISTS deposits AS
SELECT account_id, day, amount_cents FROM fact_activity WHERE kind = 'transfer';

CREATE VIEW IF NOT EXISTS orders AS
SELECT f.activity_key AS order_id, f.account_id, f.symbol, f.kind AS side, f.qty_micro,
       ABS(f.amount_cents) AS amount_cents, 'filled' AS state, f.day AS filled_at, f.traded_at,
       (SELECT SUM(m.proceeds_cents - m.cost_cents) FROM fact_lot_match m
        WHERE m.sell_key = f.activity_key) AS realized_cents
FROM fact_activity f
WHERE f.kind IN ('buy', 'sell');

-- Every order that carries out a recommendation. On the audit day itself the order has to
-- come after the audit was written. If either time is missing, the same day counts.
CREATE VIEW IF NOT EXISTS rec_fills AS
SELECT r.rec_id, r.audit_day, o.filled_at
FROM recommendations r
JOIN orders o
    ON o.account_id = r.account_id AND o.symbol = r.symbol
    AND o.side = CASE WHEN r.action = 'buy' THEN 'buy' ELSE 'sell' END
WHERE r.action <> 'hold'
  AND (o.filled_at > r.audit_day
       OR (o.filled_at = r.audit_day AND COALESCE(o.traded_at >= r.issued_at, 1)));

CREATE VIEW IF NOT EXISTS holdings AS
SELECT account_id, symbol, SUM(qty_micro) AS qty_micro, SUM(cost_cents) AS cost_cents
FROM open_lot
GROUP BY account_id, symbol;
