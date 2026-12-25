# Roll Call

A month-end collections queue for subprime auto loans 1 to 29 days past due, tested against simple sorting rules on real loan-level filings, with a monitoring pack beside it.

**Result: PASS.** At 25% calling capacity the score caught 53.4% of the balance that rolled to 30+ days, against 40.0% for sorting by balance, the strongest simple rule on validation months: +13.4 points, 95% interval +11.8 to +15.0, in all nine test months (Feb to Oct 2026). Sorting by days past due caught 28.3%. The test was run once, under the plan in [`ANALYSIS_PLAN.md`](ANALYSIS_PLAN.md), which was the first commit, before any loan file was read. Details: [`docs/FINDINGS.md`](docs/FINDINGS.md), [`artefacts/holdout_result.json`](artefacts/holdout_result.json).

## The question

On the last day of the month a collections team has a few thousand accounts 1 to 29 days late and can reach about a quarter of them in the first week. Does a score put more of the balance that will roll to 30+ days into that quarter than the strongest simple rule?

## Data

SEC EDGAR Form ABS-EE, Exhibit 102 asset-level files for Drive Auto Receivables Trust 2024-1 (CIK 0002009921, sponsor Santander Consumer USA). There are 35 monthly reports, 31 Jan 2024 to 30 Nov 2026, listed in [`config/filings.csv`](config/filings.csv) and hashed in [`config/manifest.csv`](config/manifest.csv). The raw XML (about 6.5 GB) and all row-level tables stay outside the repo; only aggregates are committed. See [`docs/DATA_CARD.md`](docs/DATA_CARD.md).

## Rebuild

```bash
make env                                    # Python 3.12 venv with pinned packages
export SEC_USER_AGENT="Your Name you@example.com"   # the SEC asks for a contact; never committed
make filings download                       # 35 files, at most 5 requests a second
make parse panel dataset                    # Parquet per month, panel, labels, features
make baseline power freeze                  # rules on validation, power check, grid and frozen.json
make test-open                              # once: writes artefacts/holdout_result.json
make monitor site                           # monitoring pack and the static site in site/
make check                                  # ruff and the fixture tests
```

Data goes to `../roll-call-internal` by default; set `DATA=` to change it. `make site` and `make check` need no data: they work from the committed artefacts and the hand-made fixtures in `tests/fixtures`.

## Layout

| Path | What it does |
|---|---|
| `rollcall/fetch.py` | filing list from the SEC submissions file; polite, resumable downloads with a SHA-256 manifest |
| `rollcall/parse.py` | streams each XML file into a typed Parquet file; asserts the fields the plan needs |
| `rollcall/panel.py`, `sql/panel.sql`, `sql/reconcile.sql` | loan-month panel in DuckDB, and the month-to-month balance reconciliation |
| `rollcall/outcomes.py`, `sql/outcomes.sql` | eligibility, drop reasons and roll labels: the only code that reads next-month outcome fields |
| `rollcall/features.py` | 21 point-in-time features |
| `rollcall/split.py` | month split, completeness check and the seal on test outcomes |
| `rollcall/baseline.py` | the three simple rules, the capture metric and the six-variable scorecard |
| `rollcall/power.py` | the pre-freeze power check |
| `rollcall/model.py` | LightGBM with monotone constraints, the 12-setting grid and the freeze |
| `rollcall/evaluate.py` | t-interval, loan-cluster bootstrap and the one-time test |
| `rollcall/monitor.py`, `sql/rollrate.sql` | roll-rate matrices, PSI, CSI and calibration |
| `rollcall/render.py` | the static site, built from `artefacts/` |

## Limits

The filings do not record who was called, so the score ranks who rolls under the servicer's existing treatment, not what a call changes. One pool, one servicer, US borrowers.
