WITH day AS (
    SELECT raw_positions.snapshot_day, raw_positions.account_id, raw_positions.symbol, raw_positions.qty_milli, ROW_NUMBER() OVER (PARTITION BY raw_positions.snapshot_day, raw_positions.account_id, raw_positions.symbol ORDER BY raw_positions.loaded_at DESC) AS rn
    FROM raw_positions
    ORDER BY snapshot_day, account_id, symbol
)
SELECT snapshot_day, account_id, symbol, qty_milli
FROM day
WHERE rn = 1
