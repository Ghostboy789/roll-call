"""Loan-month panel in DuckDB, built from the monthly Parquet files, with a balance reconciliation."""
import json
import sys
from pathlib import Path

import duckdb

ROOT = Path(__file__).resolve().parents[1]
SQL = ROOT / "sql"


def build(parquet_dir, db=":memory:"):
    con = duckdb.connect(str(db))
    con.execute("SET VARIABLE parquet_glob = ?", [str(Path(parquet_dir) / "*.parquet")])
    con.execute((SQL / "panel.sql").read_text())
    return con


def reconcile(con):
    rows = con.execute((SQL / "reconcile.sql").read_text()).fetchall()
    out = [dict(zip(["month", "continuing", "off_by_more_than_1", "total_abs_gap"], r)) for r in rows]
    status = dict(con.execute("""SELECT month, {'rows': count(*), 'status_omitted_set_to_0': count(*) FILTER (WHERE
        dpd_omitted), 'explicit_zero_status': count(*) FILTER (WHERE currentDelinquencyStatus = 0 AND NOT
        dpd_omitted)} FROM panel GROUP BY month""").fetchall())
    for r in out:
        r |= status[r["month"]]
    return out


if __name__ == "__main__":
    con = build(sys.argv[1], sys.argv[2])
    rec = reconcile(con)
    (ROOT / "artefacts/reconciliation.json").write_text(json.dumps(rec, indent=1) + "\n")
    for r in rec:
        print(r)
