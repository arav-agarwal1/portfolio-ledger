SELECT account_id,
       SUM(CASE WHEN side = 'buy'  THEN amount_cents ELSE 0 END) AS buy_cents,
       SUM(CASE WHEN side = 'sell' THEN amount_cents ELSE 0 END) AS sell_cents,
       ROUND(100.0 * SUM(CASE WHEN side = 'sell' THEN amount_cents ELSE 0 END)
             / SUM(amount_cents), 1) AS sell_pct
FROM orders
WHERE state = 'filled'
GROUP BY account_id
ORDER BY account_id
