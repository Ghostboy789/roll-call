-- Eligibility at t and the roll label from t+1. Test-month labels stay NULL unless unsealed.
CREATE OR REPLACE TABLE labels AS
WITH p AS (
  SELECT *, last_value(zeroBalanceCode IGNORE NULLS) OVER (
      PARTITION BY assetNumber ORDER BY month ROWS BETWEEN UNBOUNDED PRECEDING AND CURRENT ROW) AS zb_any
  FROM panel
), r AS (
  SELECT *,
    CASE
      WHEN zb_any IS NOT NULL THEN 'zero-balance code ' || zb_any
      WHEN reportingPeriodActualEndBalanceAmount IS NULL THEN 'no balance reported'
      WHEN reportingPeriodActualEndBalanceAmount <= 0 THEN 'zero balance, no code'
      WHEN currentDelinquencyStatus IS NULL THEN 'no delinquency status'
      WHEN currentDelinquencyStatus < getvariable('dpd_min') THEN 'current (0 days past due)'
      WHEN currentDelinquencyStatus > getvariable('dpd_max') THEN '30+ days past due'
    END AS drop_reason
  FROM p
)
SELECT r.assetNumber, r.month, r.m, r.drop_reason,
  r.currentDelinquencyStatus AS dpd, r.reportingPeriodActualEndBalanceAmount AS balance,
  CASE
    WHEN r.drop_reason IS NOT NULL THEN NULL
    WHEN r.month = getvariable('last_month') THEN 'no next file'
    WHEN n.assetNumber IS NULL OR (n.zeroBalanceCode IS NULL AND n.currentDelinquencyStatus IS NULL
                                   AND NOT coalesce(n.repossessedIndicator, false))
      THEN 'missing next month'
    WHEN n.zeroBalanceCode = '3' THEN 'repurchased'
    WHEN n.zeroBalanceCode = '4' THEN 'charged off'
    WHEN n.zeroBalanceCode IS NOT NULL AND n.zeroBalanceCode NOT IN ('1') THEN 'other zero-balance code'
    WHEN coalesce(n.repossessedIndicator, false) THEN 'repossessed'
    WHEN n.currentDelinquencyStatus >= getvariable('roll_dpd') THEN '30+ next month'
    WHEN n.zeroBalanceCode = '1' THEN 'paid off'
    ELSE 'under 30 next month'
  END AS outcome
FROM r
LEFT JOIN panel n ON n.assetNumber = r.assetNumber AND n.m = r.m + 1;

ALTER TABLE labels ADD COLUMN rolled BOOLEAN;
UPDATE labels SET rolled = outcome IN ('charged off', 'repossessed', '30+ next month')
WHERE outcome IN ('charged off', 'repossessed', '30+ next month', 'paid off', 'under 30 next month')
  AND (getvariable('unsealed') OR month NOT BETWEEN getvariable('test_first') AND getvariable('test_last'));
