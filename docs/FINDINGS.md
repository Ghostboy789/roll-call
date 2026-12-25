# Findings

Every number here comes from a file in `artefacts/`; `tests/test_docs.py` checks that.

## The test: PASS

At 25% capacity the score caught +13.4 points more rolled balance than sorting by balance, the strongest simple rule on validation months (95% interval +11.8 to +15.0), clearing the 5-point bar set in advance.

- **Test:** observation months Feb to Oct 2026, outcomes to Nov 2026. 56,063 eligible loan-months from 17,010 loans; 22.4% of them rolled, carrying $245,769,874 of balance.
- **Intervals:** the t-interval on the nine monthly differences runs from +11.8 to +15.0. The loan-cluster bootstrap (2,000 draws) runs from +12.4 to +14.6. The pass rule used the wider one, the t-interval.
- **Every month was positive,** from +9.7 (Jul 2026) to +16.4 (May 2026).
- **Dropped outcomes:** only 2 of the eligible test loan-months had theirs dropped (one repurchase, one loan missing from the next file). Under Amendment 1 they stayed in the queue as not rolled.

| Ranking at 25% capacity | Rolled balance caught (test) | Validation |
|---|---|---|
| Score: LightGBM *p* × balance | 53.4% | 54.7% |
| Six-variable scorecard × balance | 50.4% | 51.6% |
| Sorting by balance (comparator) | 40.0% | 40.6% |
| Days past due × balance | 35.1% | 37.2% |
| Days past due, ties by balance | 28.3% | 28.9% |

## What the result says

1. **Balance carries much of the signal; the rule most teams use leaves the most on the table.** Sorting by days past due caught 28.3% of rolled balance; sorting by balance alone caught 40.0%. The metric is balance caught, so a fair comparison had to include a balance rule. The comparator rule was written into the plan before any data was read, and it is why the bar was set against 40.0% and not 28.3%.
2. **Most of the gain comes from ranking risk at all, not from boosting.** A plain six-variable logistic scorecard, ranked by *p* × balance, caught 50.4%. LightGBM added about 3 points on top. A team that cannot run a boosted model gets most of the benefit from a scorecard.
3. **The gain held in every month,** and the two intervals agree closely, so it is not carried by one month or a few large loans.

What it does not say: the filings do not record who was called. The score ranks who rolls under the servicer's existing treatment; it says nothing about what a call changes.

## Monitoring findings

- **Score drift is mild.** Score PSI against the training months stayed at 0.05 or below through validation, then ran 0.066 to 0.108 in test months. Four test months (Feb, Mar, May and Oct 2026) were amber, just over 0.10; none was red. That fits a pool that is ageing.
- **Calibration held.** Predicted over observed roll rate was green (0.85 to 1.15) in eight of nine test months. Feb 2026 was amber at 1.16: the score over-predicted that month, when the observed roll rate was 20.3%.
- **One feature drifts by design.** `balance_to_original` is red in every test month (CSI 2.28 in Feb 2026, rising to 3.45 by Oct 2026), because loans amortise and the pool only gets older. A real monitoring pack should judge it against a same-age reference, not the training months.
- **February is a calendar artefact.** CSI for `max_dpd_6m` is red in Feb 2026 (0.665) and in Feb 2025 (0.627), which is a training month. February ends on the 28th, so no loan sits at 1 or 2 days past due at month end and the lowest bin is empty. Treat it as a known seasonal flag, not drift.

## Data findings

- **Balances reconcile exactly.** For every loan open in two consecutive files, the starting balance equals the previous ending balance, with a total gap of $0 in every month. The cut-off balance, $1,642,638,445.90 over 68,196 loans, matches the prospectus.
- **One file drops a field.** The Jul 2024 file leaves out the delinquency status when it is 0; 37,825 open loans have none. Read literally, the plan would have dropped 18% of June's bucket as "missing". Amendment 2 treats an open loan with no status as current. No other month or field shows this.
- **Closed loans stay in the files.** In the Nov 2026 file, 12,074 of 35,084 rows carry zero-balance code 4 (charged off) and 384 carry code 1 (paid off). The eligibility filter removes them every month; counts by reason are in `artefacts/eligibility.json`.
- **Missing next month is negligible:** at most 0.02% of a month's bucket, far under the 2% data-finding threshold.
