import numpy as np
import pandas as pd
import pytest

from rollcall import model
from rollcall.features import NUMERIC


def fake(n=3000, seed=0, sets=("train",)):
    rng = np.random.default_rng(seed)
    d = pd.DataFrame({c: rng.normal(size=n) for c in NUMERIC})
    d["dpd"] = rng.integers(1, 30, n).astype(float)
    d["balance"] = rng.uniform(1e3, 3e4, n)
    d["state"] = rng.choice(["TX", "CA", "FL"], n)
    d["rolled"] = (rng.uniform(size=n) < d["dpd"] / 40).astype(float)
    d["month"] = rng.choice(["2025-01", "2025-02"], n)
    d["loan_id"] = np.arange(n)
    d["set"] = rng.choice(list(sets), n)
    return d


SETTINGS = {"num_leaves": 15, "learning_rate": 0.1, "min_child_samples": 100}


def test_same_seed_same_hash():
    d = fake()
    assert model.model_hash(model.fit(d, SETTINGS)) == model.model_hash(model.fit(d, SETTINGS))


def test_monotone_in_dpd():
    d = fake()
    m = model.fit(d, SETTINGS)
    row = d.iloc[[0] * 29].copy()
    row["dpd"] = np.arange(1, 30)
    p = model.predict(m, row)
    assert np.all(np.diff(p) >= -1e-12)


def test_state_encoding_uses_train_only():
    train = pd.DataFrame({"state": ["TX"] * 100 + ["CA"] * 100, "rolled": [1] * 100 + [0] * 100})
    enc = model.StateEncoder().fit(train)
    assert enc.rate["TX"] == pytest.approx((100 + 100 * 0.5) / 200)
    assert enc.transform(pd.DataFrame({"state": ["NV"]})).iloc[0] == 0.5


def test_grid_has_twelve():
    assert len(model.grid()) == 12


def test_freeze_happens_once(tmp_path):
    out = tmp_path / "frozen.json"
    out.write_text("{}")
    with pytest.raises(FileExistsError):
        model.tune_and_freeze(fake(), out=out)


def test_freeze_needs_power_check(tmp_path):
    with pytest.raises(RuntimeError, match="power check"):
        model.tune_and_freeze(fake(), out=tmp_path / "frozen.json", power=tmp_path / "power_check.json")


def test_power_check_refuses_test_labels():
    from rollcall import power
    d = fake(sets=("test",)).assign(outcome="30+ next month")
    with pytest.raises(ValueError, match="test labels"):
        power.run(d)
