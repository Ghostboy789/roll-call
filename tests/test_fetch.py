import io
import urllib.error

import pytest

from rollcall import fetch


class Clock:
    def __init__(self):
        self.t, self.sleeps = 0.0, []

    def sleep(self, s):
        self.sleeps.append(s)
        self.t += s

    def __call__(self):
        return self.t


def make(responses, clock=None):
    clock = clock or Clock()
    seen = []

    def opener(req, timeout):
        seen.append((req.full_url, req.get_header("User-agent")))
        r = responses.pop(0)
        if isinstance(r, Exception):
            raise r
        return r if isinstance(r, io.BytesIO) else io.BytesIO(r)

    return fetch.Client("Test tester@example.com", opener, clock.sleep, clock), seen, clock


def http(code):
    return urllib.error.HTTPError("u", code, "x", {}, None)


def test_needs_contact(monkeypatch):
    monkeypatch.delenv("SEC_USER_AGENT", raising=False)
    with pytest.raises(SystemExit):
        fetch.Client()


def test_retries_429_and_5xx_then_succeeds():
    c, seen, clock = make([http(429), http(503), b'{"a": 1}'])
    assert c.json("https://x/u") == {"a": 1}
    assert len(seen) == 3 and all(ua == "Test tester@example.com" for _, ua in seen)
    assert 2 in clock.sleeps and 4 in clock.sleeps


def test_404_is_not_retried():
    c, seen, _ = make([http(404)])
    with pytest.raises(urllib.error.HTTPError):
        c.json("https://x/u")
    assert len(seen) == 1


def test_rate_limit_five_per_second():
    clock = Clock()
    c, _, _ = make([b"{}"] * 10, clock)
    for _ in range(10):
        c.json("https://x/u")
    assert clock.t >= 9 / fetch.MAX_PER_SECOND - 1e-9


def test_download_restarts_short_file(tmp_path):
    c, seen, _ = make([b"abc", b"abcdef"])
    sha = c.download("https://x/u", tmp_path / "x.xml", size=6)
    assert (tmp_path / "x.xml").read_bytes() == b"abcdef" and len(seen) == 2
    assert sha == __import__("hashlib").sha256(b"abcdef").hexdigest()
    assert not (tmp_path / "x.xml.part").exists()


def test_resume_skips_finished_files(tmp_path, monkeypatch):
    filings = tmp_path / "filings.csv"
    filings.write_text("report_date,filing_date,accession,ex102,ex102_bytes\n"
                       "2024-01-31,2024-02-15,0001-24-1,a.xml,3\n2024-02-29,2024-03-15,0001-24-2,b.xml,2\n")
    monkeypatch.setattr(fetch, "FILINGS", filings)
    monkeypatch.setattr(fetch, "MANIFEST", tmp_path / "manifest.csv")
    c, seen, _ = make([b"abc", b"de"])
    fetch.fetch_all(c, tmp_path / "raw")
    assert len(seen) == 2
    c2, seen2, _ = make([])
    fetch.fetch_all(c2, tmp_path / "raw")
    assert seen2 == []
    assert (tmp_path / "manifest.csv").read_text().count("\n") == 3


def test_month_checks():
    rows = [{"report_date": d} for d in ["2024-11-30", "2024-12-31", "2025-01-31"]]
    assert fetch.check_months(rows) == ["2024-11", "2024-12", "2025-01"]
    with pytest.raises(ValueError, match="gap"):
        fetch.check_months([rows[0], rows[2]])
    with pytest.raises(ValueError, match="duplicate"):
        fetch.check_months([rows[0], rows[0]])


def test_truncated_read_is_retried(tmp_path):
    import http.client

    class Broken(io.BytesIO):
        def read(self, n=-1):
            raise http.client.IncompleteRead(b"ab")

    c, seen, _ = make([Broken(b""), b"abcdef"])
    c.download("https://x/u", tmp_path / "x.xml", size=6)
    assert (tmp_path / "x.xml").read_bytes() == b"abcdef" and len(seen) == 2
