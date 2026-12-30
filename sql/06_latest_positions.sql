-- The broker snapshot job reruns, so keep the last load of each position per day.
WITH numbered AS (
    SELECT snapshot_day, account_id, symbol, qty_micro,
           ROW_NUMBER() OVER (PARTITION BY snapshot_day, account_id, symbol
                              ORDER BY loaded_at DESC) AS rn
    FROM raw_positions
)
SELECT snapshot_day, account_id, symbol, qty_micro
FROM numbered
WHERE rn = 1
ORDER BY snapshot_day, account_id, symbol
