-- Ledger shares vs the broker's latest snapshot. Any row returned is a difference.
WITH numbered AS (
    SELECT snapshot_day, account_id, symbol, qty_micro,
           ROW_NUMBER() OVER (PARTITION BY snapshot_day, account_id, symbol
                              ORDER BY loaded_at DESC) AS rn
    FROM raw_positions
), latest AS (
    SELECT account_id, MAX(snapshot_day) AS day FROM raw_positions GROUP BY account_id
), broker AS (
    SELECT n.account_id, n.symbol, n.qty_micro
    FROM numbered n
    JOIN latest l ON l.account_id = n.account_id AND l.day = n.snapshot_day
    WHERE n.rn = 1
), ledger AS (
    SELECT f.account_id, f.symbol,
           SUM(CASE WHEN f.kind = 'sell' THEN -f.qty_micro ELSE f.qty_micro END) AS qty_micro
    FROM fact_activity f
    JOIN latest l ON l.account_id = f.account_id AND f.day <= l.day
    WHERE f.kind IN ('buy', 'sell', 'split')
    GROUP BY f.account_id, f.symbol
)
SELECT account_id, symbol,
       COALESCE(l.qty_micro, 0) AS ledger_micro,
       COALESCE(b.qty_micro, 0) AS broker_micro
FROM ledger l
FULL JOIN broker b USING (account_id, symbol)
WHERE COALESCE(l.qty_micro, 0) <> COALESCE(b.qty_micro, 0)
ORDER BY account_id, symbol
