-- Invested value by theme, using the label that applied on that day (SCD Type 2).
SELECT p.account_id, p.day, COALESCE(t.theme, 'unlabeled') AS theme, SUM(p.value_cents) AS value_cents
FROM fact_position_daily p
LEFT JOIN dim_theme t
    ON t.symbol = p.symbol
    AND p.day >= t.valid_from
    AND p.day <  t.valid_to
GROUP BY p.account_id, p.day, 3
ORDER BY p.account_id, p.day, 3
