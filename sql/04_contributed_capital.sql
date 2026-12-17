WITH daily AS (
    SELECT deposits.account_id, deposits.day, SUM(deposits.amount_cents) AS day_cents
    FROM deposits
    GROUP BY day, account_id
)
SELECT account_id, day, day_cents, SUM(day_cents) OVER (PARTITION BY account_id ORDER BY day) AS contributed_cents
FROM daily
ORDER BY account_id, day
