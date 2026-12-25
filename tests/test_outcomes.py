"""One test per outcome path. Fixture loans cover pay-off, charge-off and repurchase; the rest use
small hand-made panels."""
from pathlib import Path

import duckdb
import pytest

from rollcall import outcomes, panel, parse, split

FIX = Path(__file__).parent / "fixtures"


@pytest.fixture(scope="module")
def con(tmp_path_factory):
    d = tmp_path_factory.mktemp("pq")
    for xml in FIX.glob("*.xml"):
        parse.parse(xml, d / f"{xml.stem}.parquet")
    c = panel.build(d)
    outcomes.build(c, unsealed=False)
    return c


def lab(c):
    return {f"{a} {m}": (r, o, rolled) for a, m, r, o, rolled in
            c.execute("SELECT assetNumber, month, drop_reason, outcome, rolled FROM labels").fetchall()}


def test_fixture_paths(con):
    got = lab(con)
    assert got["1002 2024-01"] == (None, "paid off", False)          # 10 dpd, paid off next month
    assert got["1003 2024-01"] == (None, "repurchased", None)        # dropped and counted
    assert got["1001 2024-02"] == (None, "under 30 next month", False)
    assert got["1001 2024-03"] == (None, "charged off", True)
    assert got["1001 2024-01"][0] == "current (0 days past due)"
    assert got["1002 2024-02"][0] == "zero-balance code 1"
    assert got["1003 2024-03"][0] == "zero-balance code 3"           # blanked after repurchase
    assert got["1001 2024-04"][0] == "zero-balance code 4"


def mini(rows, unsealed=False, months=("2024-01", "2024-02")):
    """rows: (loan, month, dpd, balance, zbc, repossessed)"""
    c = duckdb.connect()
    c.execute("""CREATE TABLE panel (assetNumber VARCHAR, month VARCHAR, m INT, currentDelinquencyStatus INT,
                 reportingPeriodActualEndBalanceAmount DOUBLE, zeroBalanceCode VARCHAR,
                 repossessedIndicator BOOLEAN, closed_before BOOLEAN)""")
    for loan, month, dpd, bal, zbc, rep in rows:
        c.execute("INSERT INTO panel VALUES (?, ?, ?, ?, ?, ?, ?, false)",
                  [loan, month, int(month[:4]) * 12 + int(month[5:]), dpd, bal, zbc, rep])
    c.execute("INSERT INTO panel VALUES ('pad', ?, ?, 0, 1, NULL, false, false)",
              [months[-1], int(months[-1][:4]) * 12 + int(months[-1][5:]) + 1])
    outcomes.build(c, unsealed=unsealed)
    return lab(c)


def test_thirty_plus_rolls():
    assert mini([("a", "2024-01", 20, 100, None, False), ("a", "2024-02", 50, 100, None, False)])[
        "a 2024-01"] == (None, "30+ next month", True)


def test_repossessed_rolls():
    assert mini([("a", "2024-01", 20, 100, None, False), ("a", "2024-02", 25, 100, None, True)])[
        "a 2024-01"] == (None, "repossessed", True)


def test_missing_next_month_dropped():
    assert mini([("a", "2024-01", 20, 100, None, False)])["a 2024-01"] == (None, "missing next month", None)


def test_other_zero_balance_dropped():
    assert mini([("a", "2024-01", 20, 100, None, False), ("a", "2024-02", None, 0, "2", False)])[
        "a 2024-01"] == (None, "other zero-balance code", None)


def test_zero_balance_without_code_not_eligible():
    assert mini([("a", "2024-01", 20, 0, None, False)])["a 2024-01"][0] == "zero balance, no code"


def test_test_month_labels_sealed():
    rows = [("a", "2026-03", 20, 100, None, False), ("a", "2026-04", 50, 100, None, False)]
    months = ("2026-03", "2026-04")
    assert mini(rows, months=months)["a 2026-03"] == (None, "30+ next month", None)
    assert mini(rows, unsealed=True, months=months)["a 2026-03"] == (None, "30+ next month", True)


def test_counts_hide_sealed_rolls():
    c = duckdb.connect()
    c.execute("CREATE TABLE labels AS SELECT * FROM (VALUES ('2026-03', NULL, '30+ next month', NULL::BOOLEAN)) "
              "t(month, drop_reason, outcome, rolled)")
    assert outcomes.counts(c)["2026-03"]["outcomes"] == {"labelled (sealed)": 1}


def test_split_and_seal(tmp_path):
    assert split.set_of("2024-03") == "burn_in" and split.set_of("2025-07") == "gap1"
    assert split.set_of("2026-10") == "test" and split.set_of("2026-11") == "after"
    assert len(split.months_in("test")) == 9 and len(split.months_in("train")) == 12
    with pytest.raises(PermissionError):
        split.require_unsealed(tmp_path / "frozen.json")


def test_dataset_from_fixture(tmp_path):
    for xml in FIX.glob("*.xml"):
        parse.parse(xml, tmp_path / f"{xml.stem}.parquet")
    d, _ = split.build_dataset(tmp_path, unsealed=False, complete=False)
    assert sorted(zip(d["assetNumber"], d["month"], d["outcome"])) == [
        ("1001", "2024-02", "under 30 next month"), ("1001", "2024-03", "charged off"),
        ("1002", "2024-01", "paid off"), ("1003", "2024-01", "repurchased")]
    c = split.set_counts(d)["burn_in"]
    assert (c["rows"], c["labelled"], c["rolled"]) == (4, 3, 1)


def test_incomplete_months_refused():
    with pytest.raises(RuntimeError, match="months missing"):
        split.require_complete(split.all_months()[:-1])
    split.require_complete(split.all_months())


def test_scoring_rows_keep_dropped_outcomes_as_not_rolled():
    import pandas as pd
    d = pd.DataFrame({"set": ["test"] * 3, "rolled": [1.0, None, 0.0],
                      "outcome": ["30+ next month", "repurchased", "paid off"]})
    assert split.scoring_rows(d, "test")["rolled"].tolist() == [1.0, 0.0, 0.0]
    with pytest.raises(PermissionError):
        split.scoring_rows(d.assign(outcome="30+ next month"), "test")


def test_repossessed_with_blank_status_rolls():
    assert mini([("a", "2024-01", 20, 100, None, False), ("a", "2024-02", None, 100, None, True)])[
        "a 2024-01"] == (None, "repossessed", True)
