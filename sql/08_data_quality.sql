-- Everything that should make you doubt a number.
SELECT account_id, symbol, issue FROM build_issue

UNION ALL
SELECT DISTINCT p.account_id, p.symbol, 'no price for this symbol'
FROM fact_position_daily p
WHERE NOT EXISTS (SELECT 1 FROM fact_price_daily d WHERE d.symbol = p.symbol)

UNION ALL
SELECT DISTINCT p.account_id, p.symbol, 'no theme label'
FROM fact_position_daily p
WHERE NOT EXISTS (SELECT 1 FROM dim_theme t WHERE t.symbol = p.symbol)

UNION ALL
SELECT account_id, NULL, 'cash went negative (margin, or missing history) from ' || MIN(day)
FROM (
    SELECT a.account_id, a.day, a.value_cents - COALESCE(SUM(p.value_cents), 0) AS cash_cents
    FROM fact_account_daily a
    LEFT JOIN fact_position_daily p ON p.account_id = a.account_id AND p.day = a.day
    GROUP BY a.account_id, a.day
)
WHERE cash_cents < 0
GROUP BY account_id

UNION ALL
SELECT account_id, NULL, COUNT(*) || ' rows rejected: ' || reason
FROM rejects
GROUP BY account_id, reason

ORDER BY 1, 2, 3
