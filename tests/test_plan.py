"""The frozen numbers in ANALYSIS_PLAN.md and config/frozen.yaml must agree."""
import re
from pathlib import Path

import yaml

ROOT = Path(__file__).resolve().parents[1]
PLAN = (ROOT / "ANALYSIS_PLAN.md").read_text()
CFG = yaml.safe_load((ROOT / "config/frozen.yaml").read_text())
MON = {m: i for i, m in enumerate(["Jan", "Feb", "Mar", "Apr", "May", "Jun", "Jul", "Aug", "Sep", "Oct", "Nov", "Dec"], 1)}


def has(text):
    assert text in PLAN, f"plan is missing: {text!r}"


def ym(word, year):
    return f"{year}-{MON[word]:02d}"


def test_headline_numbers():
    has(f"c = {CFG['capacity']:.0%}")
    has(f"at least **+{CFG['bar_points']:.1f}** points")
    has(f"above **+{CFG['floor_points']:.1f}** points")
    has(f"seed **{CFG['seed']}**")
    has(f"{CFG['bootstrap_draws']:,} draws")
    has(f"more than **{CFG['missing_flag_share']:.0%}**")
    has(f"**{CFG['power_halfwidth_limit']:.1f} points or more**")
    has(f"There are {CFG['n_filings']} monthly filings")
    has(f"CIK {CFG['cik']}")
    has(f"weight {CFG['state_smoothing']} toward")
    has(f"C = {CFG['scorecard_C']}")
    has(f"between {CFG['dpd_min']} and {CFG['dpd_max']} days")
    has(f"is {CFG['roll_dpd']} or more")


def test_month_split():
    for name, key in [("Burn-in", "burn_in"), ("Train", "train"), ("Validation", "validation"), ("Test", "test")]:
        m = re.search(rf"^\| \**{name}\** \| \**(\w{{3}}) (\d{{4}})? ?to (\w{{3}}) (\d{{4}})", PLAN, re.MULTILINE)
        assert m, name
        a, ya, b, yb = m.groups()
        assert [ym(a, ya or yb), ym(b, yb)] == CFG["months"][key], name
    for key in ("gap1", "gap2"):
        word, year = re.findall(r"^\| Gap \| (\w{3}) (\d{4})", PLAN, re.MULTILINE)[0 if key == "gap1" else 1]
        assert [ym(word, year)] * 2 == CFG["months"][key]


def test_model_settings():
    g = CFG["lgbm_grid"]
    has(f"num_leaves {{{', '.join(map(str, g['num_leaves']))}}}")
    has(f"learning_rate {{{', '.join(map(str, g['learning_rate']))}}}")
    has(f"min_child_samples {{{', '.join(map(str, g['min_child_samples']))}}}")
    n = len(g["num_leaves"]) * len(g["learning_rate"]) * len(g["min_child_samples"])
    assert n <= 12
    has(f"Grid of {n}")
    f = CFG["lgbm_fixed"]
    has(f"n_estimators {f['n_estimators']}, subsample {f['subsample']}")
    has(f"colsample_bytree {f['colsample_bytree']}, seed {CFG['seed']}")
    has("Monotone increasing constraints on: " + ", ".join(CFG["monotone_increasing"]) + ".")
    has("six variables: " + ", ".join(CFG["scorecard_features"]) + ".")


def test_monitoring_thresholds():
    has(f"under {CFG['psi_green']:.2f} green, {CFG['psi_green']:.2f} to {CFG['psi_red']:.2f} amber")
    lo, hi = CFG["calibration_green"]
    has(f"{lo:.2f} to {hi:.2f} green")
