-- One row per loan per monthly file. `m` is a month index (year * 12 + month) for lag joins.
-- `closed_before` is true once any earlier file gave the loan a zero-balance code.
-- The Jul 2024 file omits currentDelinquencyStatus when it is 0 (that file writes no explicit 0;
-- the others do). An open, reported loan with no status is therefore 0 days past due;
-- `dpd_omitted` marks those rows so they can be counted.
CREATE OR REPLACE TABLE panel AS
WITH raw AS (
  SELECT *, regexp_extract(filename, '(\d{4}-\d{2})\.parquet$', 1) AS month
  FROM read_parquet(getvariable('parquet_glob'), filename = true)
), fixed AS (
  SELECT * EXCLUDE (filename, currentDelinquencyStatus),
    currentDelinquencyStatus IS NULL AND zeroBalanceCode IS NULL
      AND reportingPeriodActualEndBalanceAmount IS NOT NULL AS dpd_omitted,
    CASE WHEN currentDelinquencyStatus IS NULL AND zeroBalanceCode IS NULL
              AND reportingPeriodActualEndBalanceAmount IS NOT NULL THEN 0
         ELSE currentDelinquencyStatus END AS currentDelinquencyStatus
  FROM raw
)
SELECT *,
  CAST(left(month, 4) AS INT) * 12 + CAST(right(month, 2) AS INT) AS m,
  coalesce(bool_or(zeroBalanceCode IS NOT NULL) OVER (
    PARTITION BY assetNumber ORDER BY month ROWS BETWEEN UNBOUNDED PRECEDING AND 1 PRECEDING), false)
    AS closed_before
FROM fixed;
