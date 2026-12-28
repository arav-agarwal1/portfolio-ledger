SELECT o.account_id, o.symbol
FROM orders o
WHERE NOT EXISTS (
    SELECT 1
    FROM accounts a
    WHERE o.account_id = a.account_id
)
ORDER BY account_id, symbol
