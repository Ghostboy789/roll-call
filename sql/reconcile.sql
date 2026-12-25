-- Continuing loans: open at the end of t-1 and reported at t. Their starting balance at t
-- should equal their ending balance at t-1.
SELECT cur.month,
       count(*) AS continuing,
       count(*) FILTER (WHERE abs(cur.reportingPeriodBeginningLoanBalanceAmount
                                  - prev.reportingPeriodActualEndBalanceAmount) > 1) AS off_by_more_than_1,
       round(sum(abs(cur.reportingPeriodBeginningLoanBalanceAmount
                     - prev.reportingPeriodActualEndBalanceAmount)), 2) AS total_abs_gap
FROM panel cur
JOIN panel prev ON prev.assetNumber = cur.assetNumber AND prev.m = cur.m - 1
WHERE prev.zeroBalanceCode IS NULL AND NOT prev.closed_before
  AND cur.reportingPeriodBeginningLoanBalanceAmount IS NOT NULL
GROUP BY cur.month ORDER BY cur.month;
