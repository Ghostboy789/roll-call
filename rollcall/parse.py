"""Stream one Exhibit 102 XML file into a typed Parquet file, one row per loan."""
import json
import resource
import sys
from pathlib import Path

import pyarrow as pa
import pyarrow.parquet as pq
from lxml import etree

STR = ["assetNumber", "obligorGeographicLocation", "zeroBalanceCode", "modificationTypeCode", "vehicleNewUsedCode"]
FLOAT = ["originalLoanAmount", "originalInterestRatePercentage", "vehicleValueAmount", "paymentToIncomePercentage",
         "reportingPeriodBeginningLoanBalanceAmount", "reportingPeriodScheduledPaymentAmount",
         "totalActualAmountPaid", "actualPrincipalCollectedAmount", "otherPrincipalAdjustmentAmount",
         "reportingPeriodActualEndBalanceAmount", "chargedoffPrincipalAmount", "recoveredAmount"]
INT = ["currentDelinquencyStatus", "remainingTermToMaturityNumber", "obligorCreditScore", "originalLoanTerm",
       "paymentExtendedNumber"]
BOOL = ["repossessedIndicator", "reportingPeriodModificationIndicator"]
MONTHS = ["reportingPeriodEndingDate", "originationDate"]  # stored as 'YYYY-MM'
# The five fields the first plan could not confirm; the amended plan asserts them.
REQUIRED = ["originationDate", "originalLoanAmount", "vehicleValueAmount", "vehicleNewUsedCode",
            "reportingPeriodActualEndBalanceAmount"]
SCHEMA = pa.schema([(c, pa.string()) for c in STR + MONTHS] + [(c, pa.float64()) for c in FLOAT]
                   + [(c, pa.int32()) for c in INT] + [(c, pa.bool_()) for c in BOOL])


def to_month(s):
    """'01-31-2024' or '08/2017' -> '2024-01' / '2017-08'."""
    parts = s.replace("/", "-").split("-")
    return f"{parts[-1]}-{parts[0]}"


def convert(col, s):
    if s is None or s.strip() == "":
        return None
    s = s.strip()
    if col in FLOAT:
        return float(s)
    if col in INT:
        return int(float(s))
    if col in BOOL:
        return {"true": True, "false": False}[s.lower()]
    if col in MONTHS:
        return to_month(s)
    return s


def parse(xml_path, out_path):
    cols = {c: [] for c in SCHEMA.names}
    seen = set()
    for _, el in etree.iterparse(str(xml_path), events=("end",), tag="{*}assets", huge_tree=True):
        rec = {child.tag.rpartition("}")[2]: child.text for child in el if isinstance(child.tag, str)}
        seen.update(rec)
        for c in SCHEMA.names:
            cols[c].append(convert(c, rec.get(c)))
        el.clear()
        while el.getprevious() is not None:
            del el.getparent()[0]
    missing = [c for c in REQUIRED if c not in seen]
    if missing:
        raise ValueError(f"{xml_path}: required fields absent: {missing}")
    table = pa.table(cols, schema=SCHEMA)
    ids = table["assetNumber"].to_pylist()
    if None in ids or len(set(ids)) != len(ids):
        raise ValueError(f"{xml_path}: loan ids missing or duplicated")
    pq.write_table(table, out_path)
    months = set(table["reportingPeriodEndingDate"].to_pylist())
    return {"rows": table.num_rows, "report_months": sorted(m for m in months if m),
            "fields_seen": len(seen),
            "required_present": {c: sum(v is not None for v in cols[c]) for c in REQUIRED}}


def peak_rss_mb():
    return resource.getrusage(resource.RUSAGE_SELF).ru_maxrss / 2**20  # bytes on macOS


if __name__ == "__main__":
    raw, out, log = Path(sys.argv[1]), Path(sys.argv[2]), Path(sys.argv[3])
    out.mkdir(parents=True, exist_ok=True)
    result = json.loads(log.read_text()) if log.exists() else {}
    for xml in sorted(raw.glob("*.xml")):
        if xml.stem in result and (out / f"{xml.stem}.parquet").exists():
            continue
        result[xml.stem] = parse(xml, out / f"{xml.stem}.parquet")
        result[xml.stem]["peak_rss_mb"] = round(peak_rss_mb())
        log.write_text(json.dumps(dict(sorted(result.items())), indent=1) + "\n")
        print(xml.stem, result[xml.stem]["rows"], f"{peak_rss_mb():.0f} MB", flush=True)
