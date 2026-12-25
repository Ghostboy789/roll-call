from pathlib import Path

import pyarrow.parquet as pq
import pytest

from rollcall import parse

FIX = Path(__file__).parent / "fixtures"
COLS = ["assetNumber", "reportingPeriodEndingDate", "currentDelinquencyStatus",
        "reportingPeriodBeginningLoanBalanceAmount", "reportingPeriodActualEndBalanceAmount", "zeroBalanceCode",
        "obligorCreditScore", "repossessedIndicator", "originationDate"]
# Written by hand from the fixture design, not from the parser's output.
EXPECTED = {
    "2024-01": [("1001", "2024-01", 0, 10000.0, 9800.0, None, 580, False, "2023-03"),
                ("1002", "2024-01", 10, 5000.0, 4800.0, None, 580, False, "2023-03"),
                ("1003", "2024-01", 20, 7000.0, 7000.0, None, None, False, "2023-03")],
    "2024-03": [("1001", "2024-03", 25, 9800.0, 9650.0, None, 580, False, "2023-03"),
                ("1002", "2024-03", 0, 0.0, 0.0, "1", 580, False, "2023-03"),
                ("1003", "2024-03", None, None, None, None, None, None, None)],
    "2024-04": [("1001", "2024-04", None, 9650.0, 0.0, "4", 580, True, "2023-03"),
                ("1002", "2024-04", 0, 0.0, 0.0, "1", 580, False, "2023-03")],
}


@pytest.mark.parametrize("month", sorted(EXPECTED))
def test_fixture_parse_matches_hand_table(tmp_path, month):
    log = parse.parse(FIX / f"{month}.xml", tmp_path / "m.parquet")
    got = pq.read_table(tmp_path / "m.parquet").select(COLS).to_pylist()
    assert [tuple(r[c] for c in COLS) for r in got] == EXPECTED[month]
    assert log["rows"] == len(EXPECTED[month])


def test_missing_required_field_fails(tmp_path):
    bad = tmp_path / "bad.xml"
    bad.write_text("<assetData><assets><assetNumber>1</assetNumber></assets></assetData>")
    with pytest.raises(ValueError, match="required fields absent"):
        parse.parse(bad, tmp_path / "x.parquet")


def test_month_formats():
    assert parse.to_month("01-31-2024") == "2024-01"
    assert parse.to_month("08/2017") == "2017-08"
