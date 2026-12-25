"""Point-in-time features: a row for month t uses only files dated t or earlier.

This module must never name an outcome field; tests/test_features.py checks that.
"""
import numpy as np
import pandas as pd

COLS = {
    "currentDelinquencyStatus": "dpd", "reportingPeriodActualEndBalanceAmount": "balance",
    "reportingPeriodScheduledPaymentAmount": "sched", "totalActualAmountPaid": "paid",
    "originalLoanAmount": "orig_amount", "originationDate": "orig_month", "remainingTermToMaturityNumber": "term_left",
    "originalInterestRatePercentage": "apr", "obligorCreditScore": "credit_score", "paymentToIncomePercentage": "pti",
    "vehicleValueAmount": "vehicle_value", "vehicleNewUsedCode": "new_used", "obligorGeographicLocation": "state",
    "modificationTypeCode": "mod_code",
}
FEATURES = ["dpd", "dpd_prev", "dpd_change", "max_dpd_6m", "n_30plus_6m", "n_late_6m", "paid_to_sched",
            "paid_to_sched_3m", "balance", "balance_to_original", "sched_payment", "months_on_book", "term_left", "apr",
            "credit_score", "pti", "ltv", "used_vehicle", "state", "ever_modified", "months_since_mod"]
NUMERIC = [f for f in FEATURES if f != "state"]


def month_index(s):
    return s.str[:4].astype(float) * 12 + s.str[5:7].astype(float)


def build(panel):
    """panel: DataFrame with assetNumber, month, m and the raw fields in COLS. Returns one row per
    (assetNumber, month) with FEATURES."""
    p = panel[["assetNumber", "month", "m", *COLS]].rename(columns=COLS).sort_values(["assetNumber", "m"])
    p = p.reset_index(drop=True)
    idx = pd.MultiIndex.from_arrays([p["assetNumber"], p["m"]])
    hist = p[["dpd", "sched", "paid"]].set_axis(idx)

    def lag(col, k):
        return hist[col].reindex(pd.MultiIndex.from_arrays([p["assetNumber"], p["m"] - k])).to_numpy()

    dpd = np.column_stack([lag("dpd", k) for k in range(6)]).astype(float)
    f = p[["assetNumber", "month"]].copy()
    f["dpd"] = p["dpd"].astype(float)
    f["dpd_prev"] = np.nan_to_num(dpd[:, 1], nan=0.0)
    f["dpd_change"] = f["dpd"] - f["dpd_prev"]
    f["max_dpd_6m"] = np.where(np.isnan(dpd), -1, dpd).max(axis=1)
    f["n_30plus_6m"] = (dpd >= 30).sum(axis=1)
    f["n_late_6m"] = (dpd >= 1).sum(axis=1)
    sched, paid = p["sched"].where(p["sched"] > 0), p["paid"]
    f["paid_to_sched"] = paid / sched
    s3 = np.nansum([lag("sched", k) for k in range(3)], axis=0)
    p3 = np.nansum([lag("paid", k) for k in range(3)], axis=0)
    f["paid_to_sched_3m"] = np.where(s3 > 0, p3 / np.where(s3 > 0, s3, 1), np.nan)
    f["balance"] = p["balance"]
    f["balance_to_original"] = p["balance"] / p["orig_amount"].where(p["orig_amount"] > 0)
    f["sched_payment"] = p["sched"]
    f["months_on_book"] = p["m"] - month_index(p["orig_month"])
    f["term_left"] = p["term_left"]
    f["apr"] = p["apr"]
    f["credit_score"] = p["credit_score"].where(p["credit_score"] > 0)  # 0 means no score
    f["pti"] = p["pti"]
    f["ltv"] = p["orig_amount"] / p["vehicle_value"].where(p["vehicle_value"] > 0)
    f["used_vehicle"] = (p["new_used"] == "2").astype(float).where(p["new_used"].notna())
    f["state"] = p["state"]
    modded = p["mod_code"].notna()
    f["ever_modified"] = modded.groupby(p["assetNumber"]).cummax().astype(float)
    last_mod = p["m"].where(modded).groupby(p["assetNumber"]).ffill()
    f["months_since_mod"] = (p["m"] - last_mod).fillna(99)
    for c in NUMERIC:
        f[c] = f[c].astype(float)
    return f
