-- Roll-rate matrix: open loans at the end of t by delinquency bucket, against their state at t+1.
-- Months in the sealed test window are left out unless unsealed.
WITH b AS (
  SELECT *, CASE WHEN currentDelinquencyStatus = 0 THEN 'current'
                 WHEN currentDelinquencyStatus < 30 THEN '1-29'
                 WHEN currentDelinquencyStatus < 60 THEN '30-59'
                 WHEN currentDelinquencyStatus < 90 THEN '60-89'
                 ELSE '90+' END AS bucket
  FROM panel
)
SELECT f.month,
  f.bucket AS from_state,
  CASE WHEN n.assetNumber IS NULL OR (n.zeroBalanceCode IS NULL AND n.currentDelinquencyStatus IS NULL) THEN 'missing'
       WHEN n.zeroBalanceCode = '4' THEN 'charged off'
       WHEN n.zeroBalanceCode = '1' THEN 'paid off'
       WHEN n.zeroBalanceCode = '3' THEN 'repurchased'
       WHEN n.zeroBalanceCode IS NOT NULL THEN 'other closed'
       ELSE n.bucket END AS to_state,
  count(*) AS loans,
  round(sum(f.reportingPeriodActualEndBalanceAmount), 2) AS balance
FROM b f
LEFT JOIN b n ON n.assetNumber = f.assetNumber AND n.m = f.m + 1
WHERE NOT f.closed_before AND f.zeroBalanceCode IS NULL AND f.reportingPeriodActualEndBalanceAmount > 0
  AND f.currentDelinquencyStatus IS NOT NULL
  AND f.month < (SELECT max(month) FROM panel)
  AND (getvariable('unsealed') OR f.month NOT BETWEEN getvariable('test_first') AND getvariable('test_last'))
GROUP BY ALL ORDER BY ALL;
