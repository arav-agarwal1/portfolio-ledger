-- The first order that carried out each recommendation within 7 days, if any.
SELECT r.rec_id, r.symbol, r.action,
       MIN(f.filled_at) AS first_fill_day,
       CAST(julianday(MIN(f.filled_at)) - julianday(r.audit_day) AS INTEGER) AS days_to_act
FROM recommendations r
LEFT JOIN rec_fills f
    ON f.rec_id = r.rec_id
    AND f.filled_at <= date(r.audit_day, '+7 days')
WHERE r.action != 'hold'
GROUP BY r.rec_id, r.symbol, r.action
ORDER BY r.rec_id
