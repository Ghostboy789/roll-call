"""Polite EDGAR client: filing list, folder listings and Exhibit 102 downloads.

The User-Agent (with a contact address, as the SEC asks) comes from the SEC_USER_AGENT
environment variable and is never written to the repo.
"""
import csv
import hashlib
import http.client
import itertools
import json
import os
import sys
import threading
import time
import urllib.error
import urllib.request
from concurrent.futures import ThreadPoolExecutor
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
FILINGS = ROOT / "config/filings.csv"
MANIFEST = ROOT / "config/manifest.csv"
CIK = "0002009921"
SUBMISSIONS = f"https://data.sec.gov/submissions/CIK{CIK}.json"
ARCHIVE = f"https://www.sec.gov/Archives/edgar/data/{int(CIK)}"
MAX_PER_SECOND = 5
RETRIES = 8
STREAMS = 3  # parallel file downloads; the request rate above is shared


class Client:
    def __init__(self, user_agent=None, opener=urllib.request.urlopen, sleep=time.sleep, clock=time.monotonic):
        self.ua = user_agent or os.environ.get("SEC_USER_AGENT")
        if not self.ua or "@" not in self.ua:
            raise SystemExit("Set SEC_USER_AGENT to 'name contact@address' (the SEC requires a contact).")
        self.opener, self.sleep, self.clock = opener, sleep, clock
        self.last = None
        self.lock = threading.Lock()

    def _wait(self):
        with self.lock:  # one shared request rate across download threads
            if self.last is not None:
                gap = 1 / MAX_PER_SECOND - (self.clock() - self.last)
                if gap > 0:
                    self.sleep(gap)
            self.last = self.clock()

    def open(self, url):
        """Response for url, retrying 429, 5xx and network errors with backoff."""
        for attempt in range(RETRIES):
            self._wait()
            try:
                return self.opener(urllib.request.Request(url, headers={"User-Agent": self.ua}), timeout=45)
            except urllib.error.HTTPError as e:
                if e.code != 429 and e.code < 500:
                    raise
                err = e
            except (urllib.error.URLError, TimeoutError, ConnectionError) as e:
                err = e
            self.sleep(min(60, 2 ** (attempt + 1)))
        raise RuntimeError(f"gave up on {url}: {err}")

    def json(self, url):
        with self.open(url) as r:
            return json.load(r)

    def download(self, url, dest, size=None):
        """Download to dest via a .part file; returns the SHA-256. EDGAR ignores Range, so a
        partial file is fetched again in full."""
        part = dest.with_name(dest.name + ".part")
        h = hashlib.sha256()
        for attempt in range(RETRIES):
            try:
                with self.open(url) as r, open(part, "wb") as f:
                    h = hashlib.sha256()
                    while chunk := r.read(1 << 20):
                        f.write(chunk)
                        h.update(chunk)
                if size is not None and part.stat().st_size != size:
                    raise OSError(f"size {part.stat().st_size} != listed {size}")
                part.replace(dest)
                return h.hexdigest()
            except (OSError, urllib.error.URLError, http.client.HTTPException, ValueError) as e:
                err = e
                self.sleep(min(60, 2 ** (attempt + 1)))
        raise RuntimeError(f"gave up on {url}: {err}")


def filing_rows(sub):
    """ABS-EE filings from a submissions JSON, oldest report first."""
    blocks = [sub["filings"]["recent"]]
    if sub["filings"].get("files"):
        raise NotImplementedError("submissions split into extra files; not expected for one trust")
    rows = []
    for b in blocks:
        for i, form in enumerate(b["form"]):
            if form == "ABS-EE/A":
                print(f"note: amendment {b['accessionNumber'][i]} for {b['reportDate'][i]} not used")
            if form == "ABS-EE":
                rows.append({"report_date": b["reportDate"][i], "filing_date": b["filingDate"][i],
                             "accession": b["accessionNumber"][i]})
    return sorted(rows, key=lambda r: (r["report_date"], r["filing_date"]))


def month_index(ym):
    y, m = map(int, ym[:7].split("-"))
    return y * 12 + m


def check_months(rows):
    """Raise unless there is exactly one filing per month, with no gaps."""
    months = [r["report_date"][:7] for r in rows]
    if len(set(months)) != len(months):
        raise ValueError(f"duplicate report months: {sorted({m for m in months if months.count(m) > 1})}")
    for a, b in itertools.pairwise(months):
        if month_index(b) != month_index(a) + 1:
            raise ValueError(f"gap between {a} and {b}")
    return months


def folder(accession):
    return f"{ARCHIVE}/{accession.replace('-', '')}"


def build_filings(client):
    rows = filing_rows(client.json(SUBMISSIONS))
    check_months(rows)
    for r in rows:
        items = client.json(folder(r["accession"]) + "/index.json")["directory"]["item"]
        ex102 = [i for i in items if "ex102" in i["name"].lower() and i["name"].lower().endswith(".xml")]
        if len(ex102) != 1:
            raise ValueError(f"{r['accession']}: expected one ex102 file, got {[i['name'] for i in items]}")
        r["ex102"], r["ex102_bytes"] = ex102[0]["name"], int(ex102[0]["size"])
    with open(FILINGS, "w", newline="") as f:
        w = csv.DictWriter(f, fieldnames=list(rows[0]))
        w.writeheader()
        w.writerows(rows)
    return rows


def read_csv(path):
    with open(path, newline="") as f:
        return list(csv.DictReader(f))


def fetch_all(client, raw_dir, streams=STREAMS):
    """Download every Exhibit 102 file not already present with the listed size and manifest hash."""
    raw_dir = Path(raw_dir)
    raw_dir.mkdir(parents=True, exist_ok=True)
    done = {r["accession"]: r for r in read_csv(MANIFEST)} if MANIFEST.exists() else {}
    lock = threading.Lock()

    def one(r):
        dest = raw_dir / f"{r['report_date'][:7]}.xml"
        size = int(r["ex102_bytes"])
        if r["accession"] in done and dest.exists() and dest.stat().st_size == size:
            return
        sha = client.download(f"{folder(r['accession'])}/{r['ex102']}", dest, size)
        with lock:
            done[r["accession"]] = {"accession": r["accession"], "report_month": r["report_date"][:7],
                                    "bytes": size, "sha256": sha}
            with open(MANIFEST, "w", newline="") as f:
                w = csv.DictWriter(f, fieldnames=["accession", "report_month", "bytes", "sha256"])
                w.writeheader()
                w.writerows(sorted(done.values(), key=lambda x: x["report_month"]))
            print(f"{dest.name} {size:,} bytes {sha[:12]}", flush=True)

    with ThreadPoolExecutor(streams) as pool:
        list(pool.map(one, read_csv(FILINGS)))  # list() re-raises the first error


if __name__ == "__main__":
    c = Client()
    if sys.argv[1] == "filings":
        print(f"{len(build_filings(c))} filings written to {FILINGS}")
    elif sys.argv[1] == "download":
        fetch_all(c, sys.argv[2])
