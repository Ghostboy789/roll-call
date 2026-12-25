"""Simple ranking rules, the capture metric, and the six-variable reference scorecard."""
import numpy as np
from sklearn.linear_model import LogisticRegression

from rollcall.split import CFG

RULES = {
    "dpd": lambda d: d["dpd"],
    "balance": lambda d: d["balance"],
    "dpd_x_balance": lambda d: d["dpd"] * d["balance"],
}
RULE_NAMES = {"dpd": "sorting by days past due", "balance": "sorting by balance",
              "dpd_x_balance": "sorting by days past due × balance"}


def order(d, score):
    """Row positions of d sorted best-first by score, then balance (high), then loan id (low)."""
    return np.lexsort((d["loan_id"].to_numpy(), -d["balance"].to_numpy(), -np.asarray(score, float)))


def month_curves(d, score, grid=None):
    """Per month: rolled balance caught at each capacity in grid, and total rolled balance.
    d needs month, balance, rolled, loan_id. Returns {month: (caught array, total)}."""
    grid = np.arange(1, 101) / 100 if grid is None else np.asarray(grid)
    d, score = d.reset_index(drop=True), np.asarray(score, float)
    out = {}
    for month, pos in sorted(d.groupby("month").indices.items()):
        g = d.iloc[pos]
        rb = (g["balance"] * g["rolled"]).to_numpy()[order(g, score[pos])]
        cum = np.concatenate([[0.0], np.cumsum(rb)])
        k = np.floor(grid * len(g) + 1e-9).astype(int)
        out[month] = (cum[k], cum[-1])
    return out


def capture(d, score, c=CFG["capacity"]):
    """Pooled capture (ratio of sums) at capacity c, and per-month captures, in percent."""
    curves = month_curves(d, score, [c])
    caught = sum(v[0][0] for v in curves.values())
    total = sum(v[1] for v in curves.values())
    per_month = {m: 100 * v[0][0] / v[1] for m, v in curves.items()}
    return 100 * caught / total, per_month


def pooled_curve(d, score):
    curves = month_curves(d, score)
    total = sum(v[1] for v in curves.values())
    return 100 * sum(v[0] for v in curves.values()) / total


def pick_comparator(val):
    """Strongest simple rule on validation months; ties go to the earlier rule in RULES."""
    scores = {name: capture(val, f(val))[0] for name, f in RULES.items()}
    best = max(scores.values())
    return next(n for n in RULES if scores[n] == best), scores


class Scorecard:
    """Logistic regression on six variables, train medians for gaps, standardised on train."""

    def __init__(self, cols=tuple(CFG["scorecard_features"]), C=CFG["scorecard_C"]):
        self.cols, self.C = list(cols), C

    def fit(self, train):
        x = train[self.cols]
        self.med = x.median()
        x = x.fillna(self.med)
        self.mu, self.sd = x.mean(), x.std().replace(0, 1)
        self.lr = LogisticRegression(alpha=1 / self.C, max_iter=1000).fit((x - self.mu) / self.sd, train["rolled"])
        return self

    def predict(self, d):
        x = (d[self.cols].fillna(self.med) - self.mu) / self.sd
        return self.lr.predict_proba(x)[:, 1]


if __name__ == "__main__":
    import json
    import sys

    import pandas as pd

    from rollcall import split

    data = pd.read_parquet(sys.argv[1])
    val = split.scoring_rows(data, "validation")
    train = data[(data["set"] == "train") & data["rolled"].notna()]
    comp, scores = pick_comparator(val)
    sc = Scorecard().fit(train)
    out = {"validation_capture_at_25": scores, "comparator": comp, "comparator_name": RULE_NAMES[comp],
           "scorecard_validation_capture_at_25": capture(val, sc.predict(val) * val["balance"].to_numpy())[0],
           "validation_rows": len(val), "validation_months": sorted(val["month"].unique().tolist())}
    (split.ROOT / "artefacts/baseline_validation.json").write_text(json.dumps(out, indent=1) + "\n")
    print(json.dumps(out, indent=1))
