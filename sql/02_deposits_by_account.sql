SELECT accounts.account_id, COALESCE(SUM(deposits.amount_cents), 0) AS dec_cents
FROM accounts
LEFT JOIN deposits ON deposits.account_id = accounts.account_id AND deposits.day BETWEEN '2026-12-01' AND '2026-12-31'
GROUP BY accounts.account_id
ORDER BY accounts.account_id
