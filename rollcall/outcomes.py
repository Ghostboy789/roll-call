"""Eligibility and roll labels. The only module that reads next-month outcome fields."""
import json
import sys
from collections import defaultdict

from rollcall import panel, split

CFG = split.CFG
LABELLED = ("charged off", "repossessed", "30+ next month", "paid off", "under 30 next month")


def build(con, unsealed=None):
    unsealed = split.opened() if unsealed is None else unsealed
    last = con.execute("SELECT max(month) FROM panel").fetchone()[0]
    for k, v in {"dpd_min": CFG["dpd_min"], "dpd_max": CFG["dpd_max"], "roll_dpd": CFG["roll_dpd"],
                 "last_month": last, "unsealed": unsealed,
                 "test_first": CFG["months"]["test"][0], "test_last": CFG["months"]["test"][1]}.items():
        con.execute(f"SET VARIABLE {k} = ?", [v])
    con.execute((panel.SQL / "outcomes.sql").read_text())


def counts(con):
    """Per-month counts: drop reasons for every row, outcome paths for eligible rows. Roll-dependent
    counts for sealed test months are not reported."""
    out = defaultdict(lambda: {"rows": 0, "dropped": {}, "eligible": 0, "outcomes": {}})
    for month, reason, outcome, n, sealed in con.execute("""
            SELECT month, drop_reason, outcome, count(*), bool_or(rolled IS NULL) FROM labels
            GROUP BY ALL ORDER BY ALL""").fetchall():
        o = out[month]
        o["rows"] += n
        if reason:
            o["dropped"][reason] = n
            continue
        o["eligible"] += n
        if outcome in LABELLED and sealed:
            o["outcomes"]["labelled (sealed)"] = o["outcomes"].get("labelled (sealed)", 0) + n
        else:
            o["outcomes"][outcome] = n
    for o in out.values():
        dq = o["outcomes"].get("missing next month", 0)
        o["missing_share"] = round(dq / o["eligible"], 4) if o["eligible"] else None
        o["missing_flag"] = bool(o["missing_share"] and o["missing_share"] > CFG["missing_flag_share"])
    return dict(out)


if __name__ == "__main__":
    con = panel.build(sys.argv[1], sys.argv[2])
    build(con)
    c = counts(con)
    (split.ROOT / "artefacts/eligibility.json").write_text(json.dumps(c, indent=1) + "\n")
    for m, o in c.items():
        print(m, o["eligible"], o["outcomes"], o["missing_flag"])
