"""Rebuild every derived table from the facts."""
from itertools import groupby

from .lots import Oversold, Trade, fifo

DERIVED = ("fact_lot_match", "open_lot", "build_issue", "fact_position_daily", "fact_account_daily")

# Exports have dates but no times, so same-day order is an assumption: a split applies
# before the day's trades, and buys come before sells.
TRADES = """
SELECT activity_key, account_id, symbol, kind, qty_micro, ABS(amount_cents) AS amount_cents
FROM fact_activity
WHERE kind IN ('buy', 'sell', 'split')
ORDER BY account_id, symbol, day,
         CASE kind WHEN 'split' THEN 0 WHEN 'buy' THEN 1 ELSE 2 END, activity_key
"""

# Trading days are the days the benchmark has a price. If a symbol has no price on a
# day, its last known one is used.
POSITIONS = """
INSERT INTO fact_position_daily (account_id, day, symbol, qty_micro, value_cents)
WITH held AS (
    SELECT f.account_id, d.day, f.symbol,
           SUM(CASE WHEN f.kind = 'sell' THEN -f.qty_micro ELSE f.qty_micro END) AS qty_micro
    FROM fact_price_daily d
    JOIN fact_activity f ON f.day <= d.day AND f.kind IN ('buy', 'sell', 'split')
    WHERE d.symbol = :benchmark
    GROUP BY f.account_id, d.day, f.symbol
    HAVING SUM(CASE WHEN f.kind = 'sell' THEN -f.qty_micro ELSE f.qty_micro END) <> 0
)
SELECT account_id, day, symbol, qty_micro,
       qty_micro * (SELECT p.close_cents FROM fact_price_daily p
                    WHERE p.symbol = held.symbol AND p.day <= held.day
                    ORDER BY p.day DESC LIMIT 1) / 1000000
FROM held
"""

# Money can arrive on a weekend. Taking the change in the running total, instead of
# matching deposits by date, moves it to the next trading day.
ACCOUNTS = """
INSERT INTO fact_account_daily (account_id, day, value_cents, contributed_cents, flow_cents)
WITH cash AS (
    SELECT f.account_id, d.day, SUM(f.amount_cents) AS cash_cents,
           SUM(CASE WHEN f.kind = 'transfer' THEN f.amount_cents ELSE 0 END) AS contributed_cents
    FROM fact_price_daily d
    JOIN fact_activity f ON f.day <= d.day
    WHERE d.symbol = :benchmark
    GROUP BY f.account_id, d.day
), invested AS (
    SELECT account_id, day, SUM(value_cents) AS invested_cents
    FROM fact_position_daily
    GROUP BY account_id, day
)
SELECT c.account_id, c.day, c.cash_cents + COALESCE(i.invested_cents, 0), c.contributed_cents,
       c.contributed_cents
           - LAG(c.contributed_cents, 1, 0) OVER (PARTITION BY c.account_id ORDER BY c.day)
FROM cash c
LEFT JOIN invested i ON i.account_id = c.account_id AND i.day = c.day
"""


def build_lots(conn):
    rows = conn.execute(TRADES).fetchall()
    for (account, symbol), group in groupby(rows, key=lambda r: (r["account_id"], r["symbol"])):
        trades = [Trade(r["activity_key"], r["kind"], r["qty_micro"], r["amount_cents"]) for r in group]
        try:
            matches, open_lots = fifo(trades)
        except Oversold as e:
            # Report the gap and carry on: one bad symbol shouldn't hide the others.
            conn.execute("INSERT INTO build_issue VALUES (?, ?, ?)", (account, symbol, str(e)))
            continue
        conn.executemany("INSERT INTO fact_lot_match VALUES (?, ?, ?, ?, ?)", matches)
        conn.executemany("INSERT INTO open_lot VALUES (?, ?, ?, ?, ?)",
                         [(key, account, symbol, qty, cost) for key, qty, cost in open_lots])


def build(conn, benchmark="SPY"):
    if not conn.execute("SELECT 1 FROM fact_price_daily WHERE symbol = ?", (benchmark,)).fetchone():
        raise ValueError(f"no prices for the benchmark {benchmark}")
    with conn:
        for table in DERIVED:
            conn.execute(f"DELETE FROM {table}")
        build_lots(conn)
        conn.execute(POSITIONS, {"benchmark": benchmark})
        conn.execute(ACCOUNTS, {"benchmark": benchmark})
