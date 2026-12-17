WITH day AS (
    SELECT prices.symbol, prices.day, prices.close_cents, LAG(prices.close_cents) OVER (PARTITION BY prices.symbol ORDER BY prices.day) AS prev_cents
    FROM prices
    ORDER BY symbol, day
)

SELECT symbol, day, close_cents, prev_cents, ROUND(100.0 * (close_cents - prev_cents) / prev_cents, 2) AS change_pct
FROM day
