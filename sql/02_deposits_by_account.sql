-- Money added per account in a date range. The range sits in ON, not WHERE, so
-- accounts with no deposits still get a row.
SELECT accounts.account_id, COALESCE(SUM(deposits.amount_cents), 0) AS deposit_cents
FROM accounts
LEFT JOIN deposits
    ON deposits.account_id = accounts.account_id
    AND deposits.day BETWEEN :start AND :end
GROUP BY accounts.account_id
ORDER BY accounts.account_id
