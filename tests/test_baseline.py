import numpy as np
import pandas as pd
import pytest

from rollcall import baseline

D = pd.DataFrame({
    "month": ["a"] * 8,
    "loan_id": [8, 7, 6, 5, 4, 3, 2, 1],
    "dpd": [25, 25, 10, 5, 5, 5, 1, 1],
    "balance": [100.0, 300.0, 50.0, 900.0, 200.0, 200.0, 10.0, 20.0],
    "rolled": [1, 0, 1, 1, 0, 1, 0, 1],
})


def test_dpd_rule_order_ties_by_balance_then_id():
    o = baseline.order(D, baseline.RULES["dpd"](D))
    assert D["loan_id"].to_numpy()[o].tolist() == [7, 8, 6, 5, 3, 4, 1, 2]


def test_capture_by_hand():
    # 25% of 8 accounts = 2. dpd rule calls loans 7 (not rolled) and 8 (rolled, 100).
    # Rolled balance in total: 100 + 50 + 900 + 200 + 20 = 1270.
    pooled, per = baseline.capture(D, baseline.RULES["dpd"](D))
    assert pooled == pytest.approx(100 * 100 / 1270) and per == {"a": pooled}
    # balance rule calls 5 (900, rolled) and 7 (300, not rolled).
    assert baseline.capture(D, baseline.RULES["balance"](D))[0] == pytest.approx(100 * 900 / 1270)


def test_pooled_is_ratio_of_sums():
    two = pd.concat([D, D.assign(month="b", balance=D["balance"] * 10)])
    pooled, per = baseline.capture(two, baseline.RULES["dpd"](two))
    assert pooled == pytest.approx(100 * (100 + 1000) / (1270 + 12700))
    assert per["a"] == pytest.approx(per["b"])


def test_curve_ends_at_100():
    assert baseline.pooled_curve(D, baseline.RULES["dpd"](D))[-1] == pytest.approx(100)


def test_comparator_tie_goes_to_earlier_rule():
    d = D.assign(balance=1.0)  # balance rule and dpd rule now rank the same way up to ties
    name, scores = baseline.pick_comparator(d)
    assert scores["dpd"] == max(scores.values()) and name == "dpd"


def test_scorecard_ranks_signal():
    rng = np.random.default_rng(0)
    n = 4000
    d = pd.DataFrame({c: rng.normal(size=n) for c in baseline.CFG["scorecard_features"]})
    d["rolled"] = (rng.uniform(size=n) < 1 / (1 + np.exp(-2 * d["dpd"]))).astype(int)
    d.loc[::7, "credit_score"] = np.nan
    p = baseline.Scorecard().fit(d).predict(d)
    assert np.corrcoef(p, d["dpd"])[0, 1] > 0.9
