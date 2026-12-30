-- Each account's :n largest holdings on :day. Ties share a rank and all appear.
WITH ranked AS (
    SELECT account_id, symbol, value_cents,
           RANK() OVER (PARTITION BY account_id ORDER BY value_cents DESC) AS rnk
    FROM fact_position_daily
    WHERE day = :day
)
SELECT account_id, symbol, value_cents, rnk
FROM ranked
WHERE rnk <= :n
ORDER BY account_id, rnk, symbol
