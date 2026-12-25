"""Month split from config/frozen.yaml, and the seal on test outcomes."""
import json
from pathlib import Path

import yaml

ROOT = Path(__file__).resolve().parents[1]
CFG = yaml.safe_load((ROOT / "config/frozen.yaml").read_text())
FROZEN = ROOT / "artefacts/frozen.json"
RESULT = ROOT / "artefacts/holdout_result.json"
POWER = ROOT / "artefacts/power_check.json"
# Eligible rows whose next-month outcome is dropped: they stay in the queue and catch no rolled balance.
DROPPED = ("missing next month", "repurchased", "other zero-balance code")


def set_of(month):
    for name, (a, b) in CFG["months"].items():
        if a <= month <= b:
            return name
    return "after"  # Nov 2026: features only, no outcome month after it


def months_in(name):
    a, b = CFG["months"][name]
    y, m = int(a[:4]), int(a[5:])
    out = []
    while f"{y}-{m:02d}" <= b:
        out.append(f"{y}-{m:02d}")
        y, m = (y + 1, 1) if m == 12 else (y, m + 1)
    return out


def unsealed(frozen=None):
    """True once frozen.json exists with the fields the plan requires before the test opens."""
    path = Path(frozen or FROZEN)
    if not path.exists():
        return False
    f = json.loads(path.read_text())
    need = {"model_sha256", "settings", "comparator", "test_queue_sha256"}
    if not need <= set(f):
        raise ValueError(f"frozen.json lacks {sorted(need - set(f))}")
    return True


def opened():
    """True once the test has been opened. Only then do monitoring and counts show test outcomes."""
    return RESULT.exists()


def all_months():
    import csv

    with open(ROOT / "config/filings.csv", newline="") as f:
        return [r["report_date"][:7] for r in csv.DictReader(f)]


def require_complete(months):
    """Refuse to freeze or test unless every expected month is present."""
    got, want = sorted(set(months)), all_months()
    if got != want:
        raise RuntimeError(f"months missing: {sorted(set(want) - set(got))}, unexpected: {sorted(set(got) - set(want))}")


def scoring_rows(d, name):
    """Every eligible row of a set, for ranking and the 25% cut. Rows whose outcome is dropped
    count as not rolled. Raises if any other label is missing (sealed)."""
    g = d[d["set"] == name].reset_index(drop=True)
    gap = g["rolled"].isna() & ~g["outcome"].isin(DROPPED)
    if gap.any():
        raise PermissionError(f"{name}: {int(gap.sum())} labels missing (sealed?)")
    return g.assign(rolled=g["rolled"].astype(float).fillna(0.0))


def require_unsealed(frozen=None):
    if not unsealed(frozen):
        raise PermissionError("test outcomes are sealed until artefacts/frozen.json exists")


def build_dataset(parquet_dir, unsealed=None, complete=True):
    """Eligible loan-months with features, set and label. Test labels are NULL while sealed."""
    from rollcall import features, outcomes, panel

    if complete:
        require_complete(Path(f).stem for f in Path(parquet_dir).glob("*.parquet"))
    con = panel.build(parquet_dir)
    outcomes.build(con, unsealed)
    p = con.execute("SELECT * FROM panel").df()
    lab = con.execute("SELECT assetNumber, month, outcome, rolled FROM labels WHERE drop_reason IS NULL").df()
    f = features.build(p).merge(lab, on=["assetNumber", "month"], how="inner", validate="1:1")
    f["set"] = f["month"].map(set_of)
    f["loan_id"] = f["assetNumber"].astype("int64")
    return f, con


def set_counts(d):
    """Rows, labelled rows, rolls and rolled balance per set (rolls only where labels exist)."""
    out = {}
    for name, g in d.groupby("set"):
        lab = g[g["rolled"].notna()]
        out[name] = {"months": int(g["month"].nunique()), "rows": len(g), "labelled": len(lab),
                     "rolled": int(lab["rolled"].sum()) if len(lab) else None,
                     "roll_rate": round(float(lab["rolled"].mean()), 4) if len(lab) else None,
                     "rolled_balance": round(float((lab["balance"] * lab["rolled"]).sum()), 2) if len(lab) else None}
    return out


if __name__ == "__main__":
    import sys

    d, _ = build_dataset(sys.argv[1], unsealed=False)
    d.to_parquet(sys.argv[2])
    (ROOT / "artefacts/split_counts.json").write_text(json.dumps(set_counts(d), indent=1) + "\n")
    print(json.dumps(set_counts(d), indent=1))
