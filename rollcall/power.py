"""Power check (ANALYSIS_PLAN.md section 9): likely interval width at 25% over 9 test months,
from train and validation months only."""
import json
import sys

import numpy as np
import pandas as pd
from scipy import stats

from rollcall import baseline, evaluate, model, split
from rollcall.split import CFG, ROOT


def run(d):
    lab = d[d["rolled"].notna()]
    if (lab["set"] == "test").any():
        raise ValueError("power check must not see test labels")
    fit_rows = lab[lab["month"].between("2024-07", "2024-12")]
    pool = d[d["month"].between("2025-01", "2025-06") | (d["set"] == "validation")]
    score_rows = pool.assign(rolled=pool["rolled"].astype(float).fillna(0.0)).reset_index(drop=True)
    assert pool.loc[pool["rolled"].isna(), "outcome"].isin(split.DROPPED).all()
    m = model.fit(fit_rows, default=True)
    cand = model.predict(m, score_rows) * score_rows["balance"].to_numpy()
    best, rule_scores = baseline.pick_comparator(score_rows)
    rule = baseline.RULES[best](score_rows).to_numpy()
    _, per_c = baseline.capture(score_rows, cand)
    _, per_r = baseline.capture(score_rows, rule)
    diffs = {k: per_c[k] - per_r[k] for k in per_c}
    sd = float(np.std(list(diffs.values()), ddof=1))
    t_half = float(stats.t.ppf(0.975, 8) * sd / np.sqrt(9))

    val = score_rows[score_rows["set"] == "validation"].reset_index(drop=True)
    vc = model.predict(m, val) * val["balance"].to_numpy()
    vr = baseline.RULES[best](val).to_numpy()
    boot = evaluate.cluster_bootstrap(val, vc, vr)
    lo, hi = evaluate.percentile_interval(boot)
    jan = int((d["month"] == split.months_in("gap2")[0]).sum())
    expected_test_rows = 9 * jan
    c_half = float((hi - lo) / 2 * np.sqrt(len(val) / expected_test_rows))
    wider = max(t_half, c_half)
    return {
        "fit_months": "2024-07 to 2024-12", "scored_months": sorted(diffs),
        "untuned_model_capture_minus_best_rule": {k: round(v, 3) for k, v in sorted(diffs.items())},
        "best_rule_on_scored_months": best, "rule_capture_on_scored_months": rule_scores,
        "sd_monthly_difference": round(sd, 3),
        "expected_t_halfwidth": round(t_half, 3),
        "validation_rows": len(val), "jan_2026_eligible": jan, "expected_test_rows": expected_test_rows,
        "validation_cluster_interval": [round(lo, 3), round(hi, 3)],
        "expected_cluster_halfwidth": round(c_half, 3),
        "expected_wider_halfwidth": round(wider, 3),
        "limit": CFG["power_halfwidth_limit"],
        "floor_reachable_at_plus_5": bool(wider < CFG["power_halfwidth_limit"]),
        "lower_end_if_true_effect_is_5": round(5 - wider, 3),
    }


if __name__ == "__main__":
    out = run(pd.read_parquet(sys.argv[1]))
    (ROOT / "artefacts/power_check.json").write_text(json.dumps(out, indent=1) + "\n")
    print(json.dumps(out, indent=1))
