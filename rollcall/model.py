"""LightGBM roll model with monotone constraints, the validation grid, and the freeze."""
import datetime
import hashlib
import itertools
import json
import sys

import lightgbm as lgb
import numpy as np
import pandas as pd

from rollcall import baseline, split
from rollcall.features import NUMERIC
from rollcall.split import CFG

X_COLS = [*NUMERIC, "state_rate"]


class StateEncoder:
    """Smoothed roll rate by state, fitted on train months only."""

    def fit(self, train, weight=CFG["state_smoothing"]):
        self.mean = float(train["rolled"].mean())
        g = train.groupby("state")["rolled"].agg(["sum", "count"])
        self.rate = ((g["sum"] + weight * self.mean) / (g["count"] + weight)).to_dict()
        return self

    def transform(self, d):
        return d["state"].map(self.rate).astype(float).fillna(self.mean)


def matrix(d, enc):
    x = d[NUMERIC].copy()
    x["state_rate"] = enc.transform(d)
    return x[X_COLS]


def lgb_params(settings=None, default=False):
    mono = [1 if c in CFG["monotone_increasing"] else 0 for c in X_COLS]
    p = {"objective": "binary", "seed": CFG["seed"], "deterministic": True, "num_threads": 1,
         "force_row_wise": True, "verbose": -1, "monotone_constraints": mono}
    if not default:
        f = CFG["lgbm_fixed"]
        p |= {"bagging_fraction": f["subsample"], "bagging_freq": f["subsample_freq"],
              "feature_fraction": f["colsample_bytree"], "num_leaves": settings["num_leaves"],
              "learning_rate": settings["learning_rate"], "min_data_in_leaf": settings["min_child_samples"]}
    return p


def fit(train, settings=None, default=False):
    enc = StateEncoder().fit(train)
    rounds = 100 if default else CFG["lgbm_fixed"]["n_estimators"]
    ds = lgb.Dataset(matrix(train, enc), train["rolled"].astype(int), free_raw_data=False)
    return lgb.train(lgb_params(settings, default), ds, num_boost_round=rounds), enc


def predict(model, d):
    booster, enc = model
    return booster.predict(matrix(d, enc))


def model_hash(model):
    booster, enc = model
    text = booster.model_to_string() + json.dumps(enc.rate, sort_keys=True) + repr(enc.mean)
    return hashlib.sha256(text.encode()).hexdigest()


def grid():
    g = CFG["lgbm_grid"]
    return [dict(zip(("num_leaves", "learning_rate", "min_child_samples"), v))
            for v in itertools.product(g["num_leaves"], g["learning_rate"], g["min_child_samples"])]


def queue_hash(d, score):
    """Hash of the test queue: every test row's month and loan id in ranked order."""
    lines = []
    for month, g in d.reset_index(drop=True).groupby("month", sort=True):
        o = baseline.order(g, np.asarray(score)[g.index])
        lines += [f"{month},{i}" for i in g["loan_id"].to_numpy()[o]]
    return hashlib.sha256("\n".join(lines).encode()).hexdigest()


def tune_and_freeze(d, out=split.FROZEN, model_path=None, power=split.POWER):
    if out.exists():
        raise FileExistsError(f"{out} exists; the freeze happens once")
    if not power.exists():
        raise RuntimeError("run the power check (make power) before the freeze")
    split.require_complete(d["month"])
    train = d[(d["set"] == "train") & d["rolled"].notna()]
    val = split.scoring_rows(d, "validation")
    test = d[d["set"] == "test"].reset_index(drop=True)
    assert test["rolled"].isna().all(), "test labels must be sealed at freeze time"
    comparator, rule_scores = baseline.pick_comparator(val)
    results = []
    for s in grid():
        m = fit(train, s)
        results.append({**s, "val_capture": capture_pb(val, predict(m, val))})
        print(results[-1], flush=True)
    best = max(range(len(results)), key=lambda i: (results[i]["val_capture"], -i))
    settings = grid()[best]
    model = fit(train, settings)
    sc = baseline.Scorecard().fit(train)
    p_test = predict(model, test)
    frozen = {
        "frozen_on": datetime.date.today().isoformat(),
        "model_sha256": model_hash(model),
        "settings": settings | {k: v for k, v in CFG["lgbm_fixed"].items()},
        "comparator": comparator,
        "comparator_name": baseline.RULE_NAMES[comparator],
        "validation_capture_rules": rule_scores,
        "validation_capture_grid": results,
        "validation_capture_candidate": results[best]["val_capture"],
        "validation_capture_scorecard": capture_pb(val, sc.predict(val)),
        "scorecard_coefficients": dict(zip(sc.cols, map(float, sc.lr.coef_[0]))),
        "train_rows": len(train), "validation_rows": len(val), "test_rows": len(test),
        "test_queue_sha256": queue_hash(test, p_test * test["balance"].to_numpy()),
    }
    out.write_text(json.dumps(frozen, indent=1) + "\n")
    if model_path:
        model[0].save_model(model_path)
    return frozen, model, sc


def capture_pb(d, p):
    return baseline.capture(d, p * d["balance"].to_numpy())[0]


if __name__ == "__main__":
    data = pd.read_parquet(sys.argv[1])
    f, _, _ = tune_and_freeze(data, model_path=sys.argv[2])
    print(json.dumps({k: f[k] for k in ("settings", "comparator", "validation_capture_rules",
                                        "validation_capture_candidate", "validation_capture_scorecard")}, indent=1))
