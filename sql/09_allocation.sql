-- Each holding's share of its account's invested value on :day.
SELECT account_id, symbol, value_cents,
       ROUND(100.0 * value_cents / SUM(value_cents) OVER (PARTITION BY account_id), 1) AS pct_of_account
FROM fact_position_daily
WHERE day = :day
ORDER BY account_id, pct_of_account DESC, symbol
