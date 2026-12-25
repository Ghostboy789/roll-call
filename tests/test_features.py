import re
from pathlib import Path

import numpy as np
import pandas as pd
import pytest

from rollcall import features, panel, parse

FIX = Path(__file__).parent / "fixtures"
OUTCOME_FIELDS = ["zeroBalanceCode", "zeroBalanceEffectiveDate", "chargedoffPrincipalAmount", "recoveredAmount",
                  "repossessedIndicator", "repossessedProceedsAmount", "labels", "rolled", "outcome"]


def fake_panel(n_loans=40, n_months=9, seed=0):
    rng = np.random.default_rng(seed)
    rows = []
    for loan in range(n_loans):
        for k in range(rng.integers(3, n_months + 1)):
            m = 2024 * 12 + 1 + k
            rows.append({"assetNumber": str(loan), "month": f"{(m - 1) // 12}-{(m - 1) % 12 + 1:02d}", "m": m,
                         "currentDelinquencyStatus": int(rng.choice([0, 0, 5, 15, 35, 65])),
                         "reportingPeriodActualEndBalanceAmount": float(rng.uniform(1e3, 2e4)),
                         "reportingPeriodScheduledPaymentAmount": float(rng.choice([0, 300, 450])),
                         "totalActualAmountPaid": float(rng.choice([0, 150, 300, 900])),
                         "originalLoanAmount": 20000.0, "originationDate": "2023-05",
                         "remainingTermToMaturityNumber": 60 - k, "originalInterestRatePercentage": 0.2,
                         "obligorCreditScore": int(rng.choice([0, 560, 610])), "paymentToIncomePercentage": 0.1,
                         "vehicleValueAmount": float(rng.choice([0, 18000])), "vehicleNewUsedCode": "2",
                         "obligorGeographicLocation": rng.choice(["TX", "CA"]),
                         "modificationTypeCode": rng.choice([None, None, None, "4"])})
    return pd.DataFrame(rows)


@pytest.mark.parametrize("t", [2024 * 12 + 3, 2024 * 12 + 6])
def test_scrambling_the_future_changes_no_feature(t):
    p = fake_panel()
    before = features.build(p)
    rng = np.random.default_rng(1)
    fut = p["m"] > t
    scrambled = p.copy()
    for c in features.COLS:
        scrambled.loc[fut, c] = rng.permutation(p.loc[fut, c].to_numpy())
    after = features.build(scrambled)
    key = before.loc[p.sort_values(["assetNumber", "m"])["m"].to_numpy() == t].set_index(["assetNumber", "month"])
    key2 = after.set_index(["assetNumber", "month"]).loc[key.index]
    pd.testing.assert_frame_equal(key, key2)
    assert len(key) > 10


def test_features_module_names_no_outcome_field():
    src = (Path(features.__file__)).read_text()
    code = re.sub(r'""".*?"""', "", src, flags=re.DOTALL)
    hits = [f for f in OUTCOME_FIELDS if re.search(rf"\b{f}\b", code)]
    assert hits == []


def test_fixture_features(tmp_path):
    for xml in FIX.glob("*.xml"):
        parse.parse(xml, tmp_path / f"{xml.stem}.parquet")
    p = panel.build(tmp_path).execute("SELECT * FROM panel").df()
    f = features.build(p).set_index(["assetNumber", "month"])
    r = f.loc[("1001", "2024-03")]
    assert (r.dpd, r.dpd_prev, r.max_dpd_6m, r.n_late_6m, r.n_30plus_6m) == (25, 15, 25, 2, 0)
    assert r.paid_to_sched == 1.0 and r.paid_to_sched_3m == pytest.approx(600 / 900)
    assert r.months_on_book == 12 and r.ltv == pytest.approx(0.8)
    assert (r.ever_modified, r.months_since_mod) == (1, 0)
    assert f.loc[("1001", "2024-04")].months_since_mod == 1
    assert np.isnan(f.loc[("1003", "2024-01")].credit_score) and np.isnan(f.loc[("1003", "2024-01")].ltv)
    assert f.loc[("1002", "2024-01")].months_since_mod == 99
    assert list(f.columns) == features.FEATURES
