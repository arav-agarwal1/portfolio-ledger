-- Losses that may be disallowed: the same symbol was bought within 30 days either
-- side of the sale, in any account. A flag for a human, not tax advice.
WITH loss AS (
    SELECT order_id, account_id, symbol, filled_at, realized_cents
    FROM orders
    WHERE side = 'sell' AND realized_cents < 0
)
SELECT s.filled_at AS sell_day, s.account_id AS sell_account, s.symbol,
       s.realized_cents AS loss_cents, b.filled_at AS buy_day, b.account_id AS buy_account,
       CAST(julianday(b.filled_at) - julianday(s.filled_at) AS INTEGER) AS day_gap
FROM loss s
JOIN orders b
    ON b.symbol = s.symbol
    AND b.side = 'buy'
    AND b.filled_at BETWEEN date(s.filled_at, '-30 days') AND date(s.filled_at, '+30 days')
-- Buying shares and then selling those same shares isn't a replacement. Compare cost,
-- not share count, because a split changes the count.
WHERE NOT EXISTS (
    SELECT 1 FROM fact_lot_match m
    WHERE m.sell_key = s.order_id AND m.buy_key = b.order_id AND m.cost_cents = b.amount_cents
)
ORDER BY s.filled_at, s.symbol, s.order_id, b.filled_at, b.order_id
