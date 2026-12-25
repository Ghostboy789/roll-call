"""Monitoring pack: roll-rate matrices, score PSI, feature CSI and calibration, by month."""
import json
import sys

import numpy as np
import pandas as pd

from rollcall import model, panel, split
from rollcall.split import CFG, ROOT

STATES = ["current", "1-29", "30-59", "60-89", "90+", "paid off", "charged off", "repurchased", "other closed",
          "missing"]


def roll_rates(con, unsealed):
    con.execute("SET VARIABLE unsealed = ?", [unsealed])
    con.execute("SET VARIABLE test_first = ?", [CFG["months"]["test"][0]])
    con.execute("SET VARIABLE test_last = ?", [CFG["months"]["test"][1]])
    rows = con.execute((panel.SQL / "rollrate.sql").read_text()).fetchall()
    out = {}
    for month, f, t, n, bal in rows:
        out.setdefault(month, {}).setdefault(f, {})[t] = {"loans": n, "balance": bal}
    return out


def edges(train_values, bins=10):
    """Bin edges at train deciles; repeated edges are merged so discrete values still bin."""
    q = np.unique(np.nanquantile(train_values, np.linspace(0, 1, bins + 1)[1:-1]))
    return q


def shares(values, e):
    v = np.asarray(values, float)
    idx = np.where(np.isnan(v), len(e) + 1, np.searchsorted(e, v, side="right"))
    return np.bincount(idx, minlength=len(e) + 2) / len(v)


def psi(expected, actual, floor=1e-4):
    e, a = np.maximum(expected, floor), np.maximum(actual, floor)
    return float(np.sum((a - e) * np.log(a / e)))


def band(x):
    return "green" if x < CFG["psi_green"] else "amber" if x <= CFG["psi_red"] else "red"


def calib_band(r):
    lo, hi = CFG["calibration_green"]
    return "green" if r is not None and lo <= r <= hi else "amber"


def score_monitor(d, m, top5):
    train = d[d["set"] == "train"]
    p_train = model.predict(m, train)
    e_score = edges(p_train)
    base = shares(p_train, e_score)
    fe = {c: edges(train[c].to_numpy()) for c in top5}
    fbase = {c: shares(train[c].to_numpy(), fe[c]) for c in top5}
    out = {}
    for month, g in d.groupby("month", sort=True):
        if g["set"].iloc[0] in ("burn_in", "after"):
            continue
        p = model.predict(m, g)
        s = psi(base, shares(p, e_score))
        rec = {"set": g["set"].iloc[0], "rows": len(g), "score_psi": round(s, 4), "score_psi_band": band(s),
               "csi": {c: round(psi(fbase[c], shares(g[c].to_numpy(), fe[c])), 4) for c in top5}}
        rec["csi_band"] = {c: band(v) for c, v in rec["csi"].items()}
        lab = g["rolled"].notna().to_numpy()
        if lab.any():
            y, pl = g["rolled"].to_numpy()[lab].astype(float), p[lab]
            ratio = float(pl.mean() / y.mean()) if y.mean() > 0 else None
            q = pd.qcut(pd.Series(pl).rank(method="first"), 5, labels=False).to_numpy()
            by_q = []
            for k in range(5):
                obs = y[q == k].mean()
                by_q.append({"quintile": k + 1, "predicted": round(float(pl[q == k].mean()), 4),
                             "observed": round(float(obs), 4),
                             "ratio": round(float(pl[q == k].mean() / obs), 3) if obs > 0 else None})
            rec |= {"roll_rate": round(float(y.mean()), 4), "predicted_rate": round(float(pl.mean()), 4),
                    "calibration_ratio": round(ratio, 3) if ratio else None, "calibration_band": calib_band(ratio),
                    "by_quintile": by_q}
        out[month] = rec
    return out


def frozen_model(d):
    """Refit the frozen model from train months and check it reproduces the frozen hash."""
    f = json.loads(split.FROZEN.read_text())
    s = {k: f["settings"][k] for k in ("num_leaves", "learning_rate", "min_child_samples")}
    m = model.fit(d[(d["set"] == "train") & d["rolled"].notna()], s)
    if model.model_hash(m) != f["model_sha256"]:
        raise RuntimeError("refitted model does not match the frozen hash")
    return m, f


def run(parquet_dir, unsealed=False):
    d, con = split.build_dataset(parquet_dir, unsealed=unsealed)
    m, _ = frozen_model(d)
    gain = dict(zip(model.X_COLS, m[0].feature_importance("gain")))
    top5 = sorted(gain, key=gain.get, reverse=True)[:5]
    return {"top5_features": top5, "months": score_monitor(d, m, top5), "roll_rates": roll_rates(con, unsealed)}


if __name__ == "__main__":
    unsealed = split.opened()
    out = run(sys.argv[1], unsealed=unsealed)
    (ROOT / "artefacts/monitoring.json").write_text(json.dumps(out, indent=1) + "\n")
    for k, v in out["months"].items():
        print(k, v["set"], v["score_psi"], v.get("calibration_ratio"))
