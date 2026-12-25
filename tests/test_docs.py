"""Every number in the written findings must trace to an artefact or to a constant fixed in the plan."""
import json
import re
from pathlib import Path

import pytest
import yaml

ROOT = Path(__file__).resolve().parents[1]
DOCS = ["docs/FINDINGS.md", "docs/MEMO.md", "docs/DATA_CARD.md"]
# Numbers fixed in the plan or the calendar, not results.
PLAN_NUMBERS = {"1", "2", "3", "4", "5", "6", "9", "11", "12", "15", "21", "29", "30", "35", "59", "60", "89", "90",
                "95", "100", "102", "103", "2024", "2025", "2026", "2,000", "5.0", "2.0", "+5.0", "+2.0", "25", "0.10",
                "0.25", "0.85", "1.15", "3.0", "0002009921", "1125", "2024-1"}


# Dense series that would let almost any small number match by chance.
SKIP = {"curves", "by_quintile", "roll_rates", "validation_capture_grid", "untuned_model_capture_minus_best_rule"}


def artefact_values():
    vals = set()

    def walk(x):
        if isinstance(x, dict):
            for k, v in x.items():
                if k in SKIP:
                    continue
                walk(k)
                walk(v)
        elif isinstance(x, list):
            for v in x:
                walk(v)
        elif isinstance(x, bool):
            return
        elif isinstance(x, (int, float)):
            for scale in (1, 100):
                v = x * scale
                for d in range(4):
                    vals.add(f"{abs(v):,.{d}f}")
                    vals.add(f"{abs(v):.{d}f}")
        elif isinstance(x, str):
            vals.update(re.findall(r"\d[\d,]*\.?\d*", x))

    for p in sorted((ROOT / "artefacts").glob("*.json")):
        walk(json.loads(p.read_text()))
    cfg = yaml.safe_load((ROOT / "config/frozen.yaml").read_text())
    walk(cfg)
    for line in (ROOT / "config/filings.csv").read_text().splitlines()[1:]:
        walk(line.split(",")[-1])
        vals.add(f"{int(line.split(',')[-1]):,}")
    return vals


def numbers(text):
    text = re.sub(r"`[^`]*`", "", text)          # code spans: file names, commands
    text = re.sub(r"\]\([^)]*\)", "]", text)      # link targets
    text = re.sub(r"\b(19|20)\d\d-\d\d(-\d\d)?\b", "", text)
    text = re.sub(r"\b\d{1,2} (Jan|Feb|Mar|Apr|May|Jun|Jul|Aug|Sep|Oct|Nov|Dec)\w* \d{4}\b", "", text)
    text = re.sub(r"\b(Jan|Feb|Mar|Apr|May|Jun|Jul|Aug|Sep|Oct|Nov|Dec)\w* \d{4}\b", "", text)
    return re.findall(r"[−+-]?\d[\d,]*(?:\.\d+)?", text)


@pytest.mark.parametrize("doc", DOCS)
def test_doc_numbers_trace_to_artefacts(doc):
    path = ROOT / doc
    if not path.exists():
        pytest.skip(f"{doc} not written yet")
    known = artefact_values()
    bad = []
    for n in numbers(path.read_text()):
        bare = n.lstrip("+−-").rstrip(",")
        if n.rstrip(",") in PLAN_NUMBERS or bare in PLAN_NUMBERS or bare in known:
            continue
        bad.append(n)
    assert bad == [], f"{doc}: numbers not found in artefacts: {sorted(set(bad))}"
