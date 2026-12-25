"""Intervals for the capture difference, and the one-time opening of the test."""
import json
import sys
from pathlib import Path

import numpy as np
from scipy import stats

from rollcall import baseline, split
from rollcall.split import CFG, ROOT


def t_interval(diffs, level=0.95):
    d = np.asarray(list(diffs), float)
    half = stats.t.ppf(0.5 + level / 2, len(d) - 1) * d.std(ddof=1) / np.sqrt(len(d))
    return float(d.mean() - half), float(d.mean() + half)


def _month_parts(d, score):
    """Per month: loan positions and rolled balance, in ranked order."""
    loans, codes = np.unique(d["loan_id"].to_numpy(), return_inverse=True)
    d = d.reset_index(drop=True)
    score = np.asarray(score, float)
    parts = []
    for _, pos in sorted(d.groupby("month").indices.items()):
        g = d.iloc[pos]
        o = baseline.order(g, score[pos])
        parts.append((codes[pos][o], (g["balance"] * g["rolled"]).to_numpy()[o]))
    return parts, len(loans)


def cluster_bootstrap(d, score_a, score_b, c=CFG["capacity"], draws=CFG["bootstrap_draws"], seed=CFG["seed"],
                      chunk=200):
    """Pooled capture of a minus b (points) over resampled loans. Each draw takes loans with
    replacement, with all their months; the cut at c is redone in each month, every copy of a
    loan counting as one account."""
    pa, n = _month_parts(d, score_a)
    pb, _ = _month_parts(d, score_b)
    rng = np.random.default_rng(seed)
    out = []
    for start in range(0, draws, chunk):
        w = rng.multinomial(n, np.full(n, 1 / n), size=min(chunk, draws - start)).astype(float)
        caught_a = caught_b = total = 0.0
        for (ia, ra), (ib, rb) in zip(pa, pb):
            wa, wb = w[:, ia], w[:, ib]
            k = np.floor(c * wa.sum(axis=1) + 1e-9)[:, None]
            take_a = np.clip(k - (np.cumsum(wa, axis=1) - wa), 0, wa)
            take_b = np.clip(k - (np.cumsum(wb, axis=1) - wb), 0, wb)
            caught_a = caught_a + take_a @ ra
            caught_b = caught_b + take_b @ rb
            total = total + wa @ ra
        out.append(100 * (caught_a - caught_b) / total)
    return np.concatenate(out)


def percentile_interval(samples, level=0.95):
    lo, hi = np.percentile(samples, [50 * (1 - level), 50 * (1 + level)])
    return float(lo), float(hi)


RESULT = ROOT / "artefacts/holdout_result.json"


def open_test(parquet_dir, result=RESULT):
    """Run once. Refuses before the freeze and after a result exists."""
    from rollcall import model, monitor

    if Path(result).exists():
        raise FileExistsError(f"{result} exists: the test is opened once")
    split.require_unsealed()
    d, _ = split.build_dataset(parquet_dir, unsealed=True)
    m, frozen = monitor.frozen_model(d)
    sc = baseline.Scorecard().fit(d[(d["set"] == "train") & d["rolled"].notna()])
    test_all = d[d["set"] == "test"].reset_index(drop=True)
    if model.queue_hash(test_all, model.predict(m, test_all) * test_all["balance"].to_numpy()) \
            != frozen["test_queue_sha256"]:
        raise RuntimeError("test queue differs from the frozen queue")
    t = split.scoring_rows(d, "test")
    if sorted(t["month"].unique()) != split.months_in("test"):
        raise RuntimeError(f"test months present: {sorted(t['month'].unique())}")
    bal = t["balance"].to_numpy()
    scores = {"candidate": model.predict(m, t) * bal, "scorecard": sc.predict(t) * bal}
    scores |= {name: f(t).to_numpy() for name, f in baseline.RULES.items()}
    comp = frozen["comparator"]
    cap = {k: baseline.capture(t, s) for k, s in scores.items()}
    point = cap["candidate"][0] - cap[comp][0]
    diffs = {mo: cap["candidate"][1][mo] - cap[comp][1][mo] for mo in cap["candidate"][1]}
    t_lo, t_hi = t_interval(diffs.values())
    boot = cluster_bootstrap(t, scores["candidate"], scores[comp])
    b_lo, b_hi = percentile_interval(boot)
    wider = "t_interval" if (t_hi - t_lo) >= (b_hi - b_lo) else "loan_cluster_bootstrap"
    lo, hi = (t_lo, t_hi) if wider == "t_interval" else (b_lo, b_hi)
    passed = bool(point >= CFG["bar_points"] and lo > CFG["floor_points"])
    out = {
        "verdict": "PASS" if passed else "FAIL",
        "comparator": comp, "comparator_name": baseline.RULE_NAMES[comp],
        "capacity": CFG["capacity"], "bar_points": CFG["bar_points"], "floor_points": CFG["floor_points"],
        "difference_points": round(point, 3),
        "interval_used": wider, "interval": [round(lo, 3), round(hi, 3)],
        "t_interval": [round(t_lo, 3), round(t_hi, 3)], "mean_monthly_difference": round(float(np.mean(
            list(diffs.values()))), 3),
        "loan_cluster_bootstrap": [round(b_lo, 3), round(b_hi, 3)], "bootstrap_draws": len(boot),
        "monthly_difference": {k: round(v, 3) for k, v in sorted(diffs.items())},
        "capture_at_25": {k: round(v[0], 3) for k, v in cap.items()},
        "capture_by_month": {k: {mo: round(x, 3) for mo, x in v[1].items()} for k, v in cap.items()},
        "curves": {k: [round(float(x), 3) for x in baseline.pooled_curve(t, s)] for k, s in scores.items()},
        "test_months": sorted(t["month"].unique().tolist()), "test_rows_eligible": len(t),
        "test_rows_outcome_dropped": int(t["outcome"].isin(split.DROPPED).sum()), "test_loans": int(t["loan_id"].nunique()),
        "rolled_balance": round(float((t["balance"] * t["rolled"]).sum()), 2),
        "roll_rate": round(float(t["rolled"].mean()), 4),
        "model_sha256": frozen["model_sha256"],
    }
    with open(result, "x") as f:  # exclusive create: a second run cannot overwrite
        f.write(json.dumps(out, indent=1) + "\n")
    return out


if __name__ == "__main__":
    r = open_test(sys.argv[1])
    print(f"{r['verdict']}: candidate minus {r['comparator_name']} = {r['difference_points']:+.2f} points at 25%, "
          f"95% interval {r['interval'][0]:+.2f} to {r['interval'][1]:+.2f} ({r['interval_used']})")
