from pathlib import Path

import pytest

from rollcall import panel, parse

FIX = Path(__file__).parent / "fixtures"


@pytest.fixture(scope="session")
def con(tmp_path_factory):
    d = tmp_path_factory.mktemp("pq")
    for xml in FIX.glob("*.xml"):
        parse.parse(xml, d / f"{xml.stem}.parquet")
    return panel.build(d)


def test_closed_flag_carries_forward(con):
    got = dict(con.execute("SELECT assetNumber || ' ' || month, closed_before FROM panel").fetchall())
    # 1002 paid off in Feb; 1003 repurchased in Feb; 1001 charged off in Apr (last file).
    assert got["1002 2024-02"] is False and got["1002 2024-03"] is True and got["1002 2024-04"] is True
    assert got["1003 2024-02"] is False and got["1003 2024-03"] is True
    assert not any(got[f"1001 2024-0{i}"] for i in range(1, 5))


def test_reconciliation_reports_the_gap(con):
    rec = {r["month"]: r for r in panel.reconcile(con)}
    # Feb: 1001 matches (9800), 1002 starts at 4790 against 4800 last month, 1003 matches.
    assert {k: rec["2024-02"][k] for k in ("continuing", "off_by_more_than_1", "total_abs_gap")} == {
        "continuing": 3, "off_by_more_than_1": 1, "total_abs_gap": 10.0}
    # Mar: only 1001 is still open at the end of Feb.
    assert rec["2024-03"]["continuing"] == 1 and rec["2024-03"]["off_by_more_than_1"] == 0


def test_omitted_status_on_open_loan_is_zero(tmp_path):
    xml = (FIX / "2024-01.xml").read_text().replace("<currentDelinquencyStatus>0</currentDelinquencyStatus>", "")
    (tmp_path / "x").mkdir()
    (tmp_path / "x" / "2024-01.xml").write_text(xml)
    parse.parse(tmp_path / "x" / "2024-01.xml", tmp_path / "2024-01.parquet")
    c = panel.build(tmp_path)
    got = c.execute("SELECT assetNumber, currentDelinquencyStatus, dpd_omitted FROM panel ORDER BY 1").fetchall()
    assert got == [("1001", 0, True), ("1002", 10, False), ("1003", 20, False)]


def test_blank_row_after_repurchase_keeps_null_status(con):
    got = con.execute("SELECT currentDelinquencyStatus, dpd_omitted FROM panel WHERE assetNumber = '1003' "
                      "AND month = '2024-03'").fetchall()
    assert got == [(None, False)]
