WITH mv AS (
    SELECT holdings.account_id, holdings.symbol, holdings.qty_milli * prices.close_cents / 1000 AS mv_cents
    FROM holdings
    JOIN prices ON prices.symbol = holdings.symbol
    WHERE day = '2026-12-04'
), ranked AS (
    SELECT account_id, symbol, mv_cents, RANK() OVER (PARTITION BY account_id ORDER BY mv_cents DESC) AS rnk FROM mv
)

SELECT account_id, symbol, mv_cents, rnk
FROM ranked
WHERE rnk <= 2
