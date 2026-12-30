-- What the newest audit says to do, when each item was first advised, and whether I've done it.
SELECT c.account_id, c.symbol, c.action, c.size_cents, c.reason, c.audit_day,
       r.audit_day AS first_advised,
       (SELECT MIN(o.filled_at) FROM orders o
        WHERE o.account_id = c.account_id AND o.symbol = c.symbol
          AND o.side = CASE WHEN c.action = 'buy' THEN 'buy' ELSE 'sell' END
          AND c.action <> 'hold'
          AND o.filled_at >= r.audit_day) AS done_day
FROM current_advice c
JOIN recommendations r USING (rec_id)
ORDER BY CASE c.action WHEN 'sell' THEN 0 WHEN 'trim' THEN 1 WHEN 'buy' THEN 2 ELSE 3 END, c.rec_id
