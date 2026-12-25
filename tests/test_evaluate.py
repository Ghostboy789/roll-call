import numpy as np
import pandas as pd
import pytest

from rollcall import baseline, evaluate


def toy(n=300, months=3, seed=0):
    rng = np.random.default_rng(seed)
    rows = []
    for m in range(months):
        for i in range(n):
            dpd = int(rng.integers(1, 30))
            rows.append({"month": f"2026-0{m + 2}", "loan_id": i, "dpd": dpd, "balance": float(rng.uniform(1e3, 3e4)),
                         "rolled": int(rng.uniform() < dpd / 40)})
    return pd.DataFrame(rows)


def test_t_interval_matches_formula():
    lo, hi = evaluate.t_interval([1, 2, 3, 4, 5, 6, 7, 8, 9])
    half = 2.306004 * np.std(range(1, 10), ddof=1) / 3
    assert (lo, hi) == pytest.approx((5 - half, 5 + half), abs=1e-5)


def test_bootstrap_with_unit_weights_reproduces_point_estimate():
    d = toy()
    a, b = baseline.RULES["dpd_x_balance"](d), baseline.RULES["dpd"](d)
    point = baseline.capture(d, a)[0] - baseline.capture(d, b)[0]
    parts_a, n = evaluate._month_parts(d, a)
    parts_b, _ = evaluate._month_parts(d, b)
    w = np.ones((1, n))
    tot = sum(w[:, i] @ r for i, r in parts_a)
    ca = sum(np.clip(np.floor(0.25 * w[:, i].sum()) - (np.cumsum(w[:, i]) - w[:, i]), 0, w[:, i]) @ r for i, r in parts_a)
    cb = sum(np.clip(np.floor(0.25 * w[:, i].sum()) - (np.cumsum(w[:, i]) - w[:, i]), 0, w[:, i]) @ r for i, r in parts_b)
    assert 100 * (ca - cb) / tot == pytest.approx(point)


def test_bootstrap_is_seeded_and_centred():
    d = toy()
    a, b = baseline.RULES["dpd_x_balance"](d), baseline.RULES["dpd"](d)
    s1 = evaluate.cluster_bootstrap(d, a, b, draws=300)
    s2 = evaluate.cluster_bootstrap(d, a, b, draws=300)
    assert np.array_equal(s1, s2) and len(s1) == 300
    point = baseline.capture(d, a)[0] - baseline.capture(d, b)[0]
    lo, hi = evaluate.percentile_interval(s1)
    assert lo < point < hi and hi - lo > 0.5


def test_open_test_refuses_without_freeze(tmp_path, monkeypatch):
    from rollcall import split
    monkeypatch.setattr(split, "FROZEN", tmp_path / "frozen.json")
    with pytest.raises(PermissionError):
        evaluate.open_test(tmp_path, result=tmp_path / "holdout_result.json")


def test_open_test_refuses_second_run(tmp_path):
    (tmp_path / "holdout_result.json").write_text("{}")
    with pytest.raises(FileExistsError):
        evaluate.open_test(tmp_path, result=tmp_path / "holdout_result.json")
