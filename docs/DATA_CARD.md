# Data card

**Source.** SEC EDGAR, Form ABS-EE, Exhibit 102 asset data files (Regulation AB, Schedule AL) for Drive Auto Receivables Trust 2024-1, CIK 0002009921. Depositor Santander Drive Auto Receivables LLC; sponsor Santander Consumer USA Inc. Field notes are in each filing's Exhibit 103.

**Coverage.** 35 monthly reports, report dates 31 Jan 2024 to 30 Nov 2026, one per month with no gaps (`config/filings.csv`). The files are 6.64 GB in all, 129 to 244 MB each; each file's SHA-256 is in `config/manifest.csv`.

**Licence and access.** EDGAR data is free to download, with no licence file attached. It is treated as public record: the raw XML and every row-level table stay outside the repo, and only aggregates are published. Downloads used at most 5 requests a second and a User-Agent with a contact address, as the SEC asks.

**Pool.** At cut-off: 68,196 loans with $1,642,638,445.90 of ending balance, matching the prospectus. By Nov 2026: 35,084 rows, of which 22,613 open loans with $414,166,570.80 of balance.

**Fields used.** Parsed to typed Parquet, one file per month; 56 fields appear. The plan's five once-unconfirmed fields (originationDate, originalLoanAmount, vehicleValueAmount, vehicleNewUsedCode, reportingPeriodActualEndBalanceAmount) are present on every row of every month, and the parser asserts them.

**Quirks found.**
- Charged-off and paid-off loans stay in later files with a zero-balance code; repurchased loans appear with every field blank.
- The Jul 2024 file omits the delinquency status when it is 0 (37,825 open loans). Those are treated as current; see Amendment 2 in `ANALYSIS_PLAN.md`.
- About 1% of open loans in a month have no total-paid amount; it is left missing.
- No-score borrowers carry a credit score of 0, treated as missing.
- Servicing moved from Santander Consumer USA to Santander Bank, N.A. on 1 Apr 2025, inside the train window.
- Filings arrive about 15 days after month end; a real team would use its own month-end data.

**Checks.** Month-to-month balances reconcile with a $0 gap (`artefacts/reconciliation.json`). Rows missing from the next file are at most 0.02% of a month's bucket (`artefacts/eligibility.json`).
