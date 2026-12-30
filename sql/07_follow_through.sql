-- The first order that carried out each recommendation within 7 days, if any.
SELECT r.rec_id, r.symbol, r.action,
       MIN(o.filled_at) AS first_fill_day,
       CAST(julianday(MIN(o.filled_at)) - julianday(r.audit_day) AS INTEGER) AS days_to_act
FROM recommendations r
LEFT JOIN orders o
    ON o.side = CASE WHEN r.action = 'buy' THEN 'buy' ELSE 'sell' END
    AND r.account_id = o.account_id
    AND r.symbol = o.symbol
    AND o.state = 'filled'
    AND o.filled_at BETWEEN r.audit_day AND date(r.audit_day, '+7 days')
WHERE r.action != 'hold'
GROUP BY r.rec_id, r.symbol, r.action
ORDER BY r.rec_id
