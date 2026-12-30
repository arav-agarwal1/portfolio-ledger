WITH changes AS (
    SELECT symbol, day, close_cents,
           LAG(close_cents) OVER (PARTITION BY symbol ORDER BY day) AS prev_cents
    FROM prices
)
SELECT symbol, day, close_cents, prev_cents,
       ROUND(100.0 * (close_cents - prev_cents) / prev_cents, 2) AS change_pct
FROM changes
ORDER BY symbol, day
