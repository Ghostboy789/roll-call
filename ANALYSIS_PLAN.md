# Roll Call: pre-registered analysis plan

Written and committed on 25 Dec 2026, before any loan-level file was downloaded or read. Every number here is also in `config/frozen.yaml`, and a test checks that the two agree. After this commit, a number may change only through the power check in section 9, by a dated amendment at the end of this file that Medhansh approves, committed before `artefacts/frozen.json` exists.

## 1. Question

At month end a vehicle-finance collections team has a few thousand accounts 1 to 29 days past due and can call about a quarter of them in the first week. Does a model score put more of the balance that will roll to 30+ days into that quarter than a simple sorting rule does?

## 2. Data

SEC EDGAR, Form ABS-EE, Exhibit 102 asset data files for Drive Auto Receivables Trust 2024-1 (CIK 0002009921). There are 35 monthly filings, with report dates from 31 Jan 2024 to 30 Nov 2026. The filing list comes from `https://data.sec.gov/submissions/CIK0002009921.json`. Raw XML stays outside the repo. Only aggregates are published.

The data does not record who was called. The score ranks risk under the servicer's existing treatment. It does not estimate what a call changes.

## 3. Unit and eligibility

The unit is a **loan-month**: a loan in the file for month *t*. A loan-month is **eligible** only if all of these hold:

- the loan is open at the end of *t*: it has no zero-balance code in the *t* file or any earlier file, and its reported ending balance (reportingPeriodActualEndBalanceAmount) is above 0;
- currentDelinquencyStatus at the end of *t* is between 1 and 29 days.

Charged-off and paid-off loans stay in every later file, so this filter runs every month. Rows that fail it are counted by reason, month by month, in `artefacts/eligibility.json`: zero-balance code (by code), zero balance with no code, days past due 0, days past due 30 or more.

## 4. Outcome

An eligible loan-month **rolls** if, in the *t*+1 file, any of these holds:

- currentDelinquencyStatus is 30 or more;
- zeroBalanceCode is 4 (charged off);
- repossessedIndicator is true.

Paid off or matured in *t*+1 (zeroBalanceCode 1) counts as **not rolled**. These are dropped and counted:

- repurchased or replaced (zeroBalanceCode 3);
- any other zero-balance code;
- loans missing from the *t*+1 file.

If more than **2%** of eligible rows in any month are missing from *t*+1, that is reported as a data finding.

**Balance** means the reported ending balance at the end of *t*. **Rolled balance** is the sum of balance over eligible loan-months that roll.

## 5. Metric

**Balance capture at capacity c.** In each month *t*, sort the eligible bucket by a ranking. The team calls the top k = floor(c × N_t) accounts, where N_t is the number of eligible accounts in that month. Capture is the rolled balance among those k accounts divided by the rolled balance of the whole bucket. To pool over months, take the ratio of sums: called rolled balance summed over months, divided by total rolled balance summed over months.

The headline capacity is **c = 25%**. Capture curves at c = 1%, 2%, ..., 100% are reported too, but they are not in the pass rule.

Every ranking breaks remaining ties by balance (highest first), then by loan id (ascending).

## 6. Rankings

**Simple rules** (no fitting):

1. **Days past due**: days past due, highest first, ties broken by balance. This is the rule many teams use.
2. **Balance**: balance, highest first.
3. **Days past due × balance**: the product, highest first.

**Comparator.** The candidate ranks by p × balance and the metric is balance caught, so the candidate could beat rule 1 just by weighting balance. So, on validation months only, before the test is opened, the simple rule with the highest pooled capture at 25% becomes the comparator. If two rules tie, the earlier rule in the list above wins. The choice is written into `artefacts/frozen.json`. All three rules are reported on the test.

**Candidate.** LightGBM (binary objective) predicts roll probability *p*. The queue is sorted by *p* × balance. The model is fitted on train months only, and settings are picked on validation months. It is not refitted later.

- Monotone increasing constraints on: dpd, dpd_prev, max_dpd_6m, n_30plus_6m, n_late_6m.
- Fixed settings: n_estimators 400, subsample 0.8 (bagging every iteration), colsample_bytree 0.8, seed 2024, deterministic mode, one thread.
- Grid of 12: num_leaves {15, 31, 63} × learning_rate {0.03, 0.1} × min_child_samples {100, 400}. The setting with the highest pooled validation capture at 25% wins. Ties go to the earlier setting in that order.

**Reference scorecard** (reported, not in the pass rule). A logistic regression on six variables: dpd, dpd_prev, n_30plus_6m, paid_to_sched, credit_score, pti. Missing values are filled with train medians, inputs are standardised on train months, and C = 1.0. It is fitted on train months and ranked by *p* × balance. It shows whether boosting beats a plain scorecard.

## 7. Features

All features for month *t* use only files dated *t* or earlier.

| Feature | Definition |
|---|---|
| dpd | currentDelinquencyStatus at *t* |
| dpd_prev | currentDelinquencyStatus at *t*−1 (0 if the loan was not in that file) |
| dpd_change | dpd − dpd_prev |
| max_dpd_6m | highest days past due over *t*−5 to *t* |
| n_30plus_6m | months with days past due 30+ over *t*−5 to *t* |
| n_late_6m | months with days past due 1+ over *t*−5 to *t* |
| paid_to_sched | totalActualAmountPaid ÷ reportingPeriodScheduledPaymentAmount at *t* |
| paid_to_sched_3m | the same ratio, summed over *t*−2 to *t* |
| balance | reportingPeriodActualEndBalanceAmount at *t* |
| balance_to_original | balance ÷ originalLoanAmount |
| sched_payment | reportingPeriodScheduledPaymentAmount at *t* |
| months_on_book | months from originationDate to *t* |
| term_left | remainingTermToMaturityNumber at *t* |
| apr | originalInterestRatePercentage |
| credit_score | obligorCreditScore |
| pti | paymentToIncomePercentage |
| ltv | originalLoanAmount ÷ vehicleValueAmount |
| used_vehicle | vehicleNewUsedCode is used |
| state_rate | obligorGeographicLocation, encoded as the smoothed roll rate on train months only (weight 100 toward the train mean) |
| ever_modified | any modificationTypeCode up to *t* |
| months_since_mod | months since the last modification (99 if never) |

Outcome fields (next month's days past due, charge-off, repossession, zero-balance codes from *t*+1) are read only in `rollcall/outcomes.py`.

## 8. Month split

Months are observation months *t*. The outcome of month *t* is in the *t*+1 file.

| Set | Months *t* | Note |
|---|---|---|
| Burn-in | Jan to Jun 2024 | features only, so every training row has six months of history |
| Train | Jul 2024 to Jun 2025 | 12 months |
| Gap | Jul 2025 | its outcomes fall in August, so it is dropped |
| Validation | Aug to Dec 2025 | 5 months: tuning, comparator choice, freezing |
| Gap | Jan 2026 | dropped |
| **Test** | **Feb to Oct 2026** | **9 months, outcomes to Nov 2026; opened once** |

## 9. Power check (before freezing)

This runs after the features exist and before the grid in section 6, on train and validation months only, never on a test outcome.

1. Fit an untuned LightGBM (library defaults plus the monotone constraints and seed 2024) on Jul to Dec 2024. Score Jan to Jun 2025 and the validation months, and rank by *p* × balance.
2. On those 11 months, take the monthly capture difference at 25% against the best simple rule on the same months.
3. Expected t-interval half-width = t(0.975, 8) × SD of those monthly differences / √9.
4. Expected loan-cluster half-width = the half-width of the loan-cluster bootstrap (section 10) on the validation months × √(eligible validation rows / expected eligible test rows). Expected eligible test rows = 9 × the eligible count in Jan 2026, which is a gap month and needs no outcome. The pool shrinks through 2026, so this estimate is if anything too narrow.
5. If the wider expected half-width is **3.0 points or more**, a true +5 effect would usually leave the lower end below +2.0. Medhansh is then told, and a change is offered as a dated amendment.

The result goes to `artefacts/power_check.json` either way. Without an amendment the bar and the floor stay as in section 10.

## 10. Pass rule

Let D be the pooled capture of the candidate minus the pooled capture of the comparator, at 25% capacity, over the 9 test months, in percentage points.

**PASS** if both of these hold:

- D is at least **+5.0** points;
- the lower end of the **wider** of the two 95% intervals below is above **+2.0** points.

Anything else is **FAIL**.

Five points is roughly what would justify re-planning a calling floor. Two points is the least worth defending at the bottom of the interval. Both are judgement calls, fixed now.

**Intervals.** The same loan appears in many months, and all loans share each month's conditions. So there are two intervals:

- **t-interval on per-month differences**: d_m = capture of the candidate minus capture of the comparator in test month m. The interval is mean(d) ± t(0.975, 8) × SD(d) / √9.
- **Loan-cluster bootstrap**: resample test loans with replacement, each with all its eligible test months, 2,000 draws, seed **2024**. Redo the 25% cut within each resampled month, counting each copy of a loan as a separate account. Recompute D. The interval runs from the 2.5th to the 97.5th percentile.

"Wider" means the larger upper minus lower. The per-month differences are shown too.

## 11. Leakage guards

1. Features for month *t* use only files dated up to *t*. A test scrambles every *t*+1 field and checks that no feature changes.
2. Outcome fields are read only in `outcomes.py`. A test fails the build if `features.py` names them.
3. One-month gaps between train, validation and test.
4. The state encoding is fitted on train months only.
5. Test outcomes are sealed. No test metric, roll label, roll count or roll-rate matrix for a test month is computed until `artefacts/frozen.json` holds the model hash, settings, comparator and a hash of the test queue. `holdout_result.json` cannot be overwritten. Data-quality counts (missing rows, repurchases) are allowed for every month.
6. No outside macro data.
7. Filings arrive about 15 days after month end. The site says a real team would use its own month-end data.

## 12. Monitoring checks (fixed thresholds, not pass/fail)

- **Score PSI**, train against each test month, 10 bins at train deciles: under 0.10 green, 0.10 to 0.25 amber, above 0.25 red.
- **Calibration**: predicted over observed roll rate, overall and by score quintile: 0.85 to 1.15 green, otherwise amber.
- **CSI** for the top five features by gain, using the same bins and thresholds as PSI.
- **Roll-rate matrix** every month, from states current, 1-29, 30-59, 60-89, 90+, to the same states plus charged off and paid off.

## 13. Words fixed now

If it fails, the front page says: "At 25% capacity the score caught __ points more rolled balance than __, the strongest simple rule on validation months (95% interval __ to __), short of the bar set in advance. On this evidence a collections team should keep __." The capture chart, the slider and the monitoring pack stay, because they are useful either way. Nothing is retuned after the test is opened.

If it passes, the front page says: "At 25% capacity the score caught __ points more rolled balance than __, the strongest simple rule on validation months (95% interval __ to __), clearing the 5-point bar set in advance."

## Amendments

### Amendment 1, 25 Dec 2026: clarification, no frozen number changes

Written after a code review before the freeze, and before any train, validation or test outcome was read. Only burn-in files (Jan to Mar 2024) had been profiled.

1. **Rows whose outcome is dropped stay in the queue.** The plan did not say how an eligible loan-month enters the queue when its *t*+1 outcome is dropped (repurchased, another zero-balance code, or missing from the *t*+1 file). Section 5 defines N_t as the eligible accounts, and section 3's eligibility uses month *t* only. So these rows stay in the bucket, are ranked, can take a call slot and count as not rolled: they add no rolled balance. Model and scorecard fitting leave them out, because those need a label. This applies to validation (comparator, grid), the power check and the test alike.
2. **Completeness.** The freeze and the test refuse to run unless all 35 monthly files are present and the test covers all 9 months.
3. **Opened once.** Test-month roll counts, roll-rate matrices and calibration appear in monitoring and counts only after `holdout_result.json` exists. The freeze refuses to run before `artefacts/power_check.json` exists.
4. **Repossession with no delinquency status.** A *t*+1 row with repossessedIndicator true, no zero-balance code and no delinquency status counts as rolled, not as missing.

### Amendment 2, 25 Dec 2026: data fact, no frozen number changes

Found while sanity-checking burn-in months (Jan to Jul 2024), before any train, validation or test outcome was read. From the Jul 2024 file on, the filer leaves out currentDelinquencyStatus when it is 0. The Jun 2024 file has 40,618 explicit zeros; the Jul 2024 file has none, and 37,825 open loans have no status. Read literally, sections 3 and 4 would drop those loans as "no delinquency status" and count 18% of June's bucket as missing in July. So an open loan with a reported balance, no zero-balance code and no status counts as 0 days past due. The panel marks these rows and `artefacts/reconciliation.json` counts them by month. Blank rows after a repurchase have no balance and are unaffected. Other omitted fields (for example totalActualAmountPaid on about 1% of open loans) stay missing.

Correction to Amendment 2, same day, still before any train, validation or test outcome was read: the omission is in the **Jul 2024 file only**. From Aug 2024 the files write explicit zeros again (36,582 open loans at 0 in Aug 2024). Of the 37,825 open loans with no status in July, 31,692 were at 0 days past due in both June and August. The rule above is unchanged and applies wherever it is needed.
