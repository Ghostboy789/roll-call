# Memo: a month-end calling queue for 1 to 29 days past due

**To:** early-collections strategy. **Re:** which quarter of the bucket to call first.

**Recommendation.** Rank the 1 to 29 days past due bucket by predicted roll probability × balance, not by days past due. On nine untouched months of a 2024 US subprime auto pool, calling the top quarter by the score caught 53.4% of the balance that rolled to 30+ days. Sorting by balance caught 40.0% and sorting by days past due 28.3%.

**How sure.** The bar was set before the data was opened: at least 5 points over the strongest simple rule, with the bottom of the 95% interval above +2. The score beat sorting by balance by +13.4 points (95% interval +11.8 to +15.0), and it won in all nine months.

**Cheaper option.** A six-variable logistic scorecard (days past due now and last month, months 30+ in the last six, paid-to-scheduled ratio, credit score, payment-to-income), also ranked by *p* × balance, caught 50.4%. Most of the gain is in ranking risk × balance at all.

**When to stop trusting it.** Watch score PSI monthly against the training months: it ran 0.066 to 0.108 in the test months, with four months amber and none red. Watch calibration: it was within 0.85 to 1.15 in eight of nine months. Expect `balance_to_original` to drift as the book ages, and expect a February flag on days-past-due features (a calendar effect). Retrain when score PSI goes red or calibration leaves the band two months running.

**Limits.** The data does not say who was called, so this ranks risk under the existing treatment, not the effect of a call. One pool, one US servicer. Indian two-wheeler and car finance leans on field and cash collection, so the RBI SMA-0 bucket maps across but the numbers need not.
