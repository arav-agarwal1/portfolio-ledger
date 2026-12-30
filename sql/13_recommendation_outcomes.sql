-- How each recommendation turned out against the benchmark after 5 and 20 trading days.
-- Entry is the first close AFTER the audit day, so nothing known only later is used.
-- edge_pct is signed by the advice: a sell is right when the stock then lags.
WITH calendar AS (
    SELECT day, adj_close, ROW_NUMBER() OVER (ORDER BY day) AS n
    FROM fact_price_daily
    WHERE symbol = :benchmark
), entry AS (
    SELECT r.rec_id, r.audit_day, r.account_id, r.symbol, r.action, MIN(c.n) AS n
    FROM recommendations r
    LEFT JOIN calendar c ON c.day > r.audit_day
    WHERE r.action <> 'hold'
    GROUP BY r.rec_id
), horizon (days) AS (
    VALUES (5), (20)
)
SELECT e.rec_id, e.audit_day, e.account_id, e.symbol, e.action, h.days AS horizon,
       EXISTS (
           SELECT 1 FROM orders o
           WHERE o.account_id = e.account_id AND o.symbol = e.symbol
             AND o.side = CASE WHEN e.action = 'buy' THEN 'buy' ELSE 'sell' END
             AND o.filled_at BETWEEN e.audit_day AND date(e.audit_day, '+7 days')
       ) AS followed,
       ROUND(100.0 * ((s1.adj_close / s0.adj_close) - (b1.adj_close / b0.adj_close))
             * CASE WHEN e.action = 'buy' THEN 1 ELSE -1 END, 2) AS edge_pct
FROM entry e
CROSS JOIN horizon h
LEFT JOIN calendar b0 ON b0.n = e.n
LEFT JOIN calendar b1 ON b1.n = e.n + h.days
LEFT JOIN fact_price_daily s0 ON s0.symbol = e.symbol AND s0.day = b0.day
LEFT JOIN fact_price_daily s1 ON s1.symbol = e.symbol AND s1.day = b1.day
ORDER BY e.audit_day, e.rec_id, h.days
