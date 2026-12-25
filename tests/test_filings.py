import yaml

from rollcall import fetch

CFG = yaml.safe_load((fetch.ROOT / "config/frozen.yaml").read_text())


def test_filings_contiguous_and_complete():
    rows = fetch.read_csv(fetch.FILINGS)
    months = fetch.check_months(rows)
    assert len(rows) == CFG["n_filings"]
    assert (months[0], months[-1]) == (CFG["first_report"], CFG["last_report"])
    assert len({r["accession"] for r in rows}) == len(rows)
    assert all(int(r["ex102_bytes"]) > 100_000_000 for r in rows)
