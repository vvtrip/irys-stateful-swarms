"""Rebuild the offline SEC index. Only this maintenance command needs DuckDB."""
import argparse
from collections import defaultdict
import gzip
import json
from pathlib import Path
from urllib.request import urlopen
import shutil

import duckdb

REVISION = "10990903244941e14a354db9882057f32968a2a7"
BASE = f"https://huggingface.co/datasets/syncster-data/economic-data/resolve/{REVISION}/sec/financial_statements"
QUARTERS = [f"{y}q{q}" for y in (2023, 2024, 2025, 2026) for q in range(1, 4 if y == 2026 else 5)]
TAGS = {
    "RevenueFromContractWithCustomerExcludingAssessedTax": "revenue",
    "Revenues": "revenue", "SalesRevenueNet": "revenue",
    "OperatingIncomeLoss": "operating income",
    "NetIncomeLoss": "net income",
    "GrossProfit": "gross profit",
    "NetCashProvidedByUsedInOperatingActivities": "operating cash flow",
    "Assets": "assets", "Liabilities": "liabilities",
    "CashAndCashEquivalentsAtCarryingValue": "cash and cash equivalents",
    "ResearchAndDevelopmentExpense": "research and development",
    "OperatingExpenses": "operating expenses",
}


def table(folder, kind, quarter):
    path = folder / f"{kind}{quarter}.parquet"
    if not path.exists():
        tmp = path.with_suffix(".part")
        with urlopen(f"{BASE}/{kind}/{quarter}.parquet", timeout=120) as src, tmp.open("wb") as out:
            shutil.copyfileobj(src, out)
        tmp.replace(path)
    return str(path)


def build(folder, output):
    folder.mkdir(parents=True, exist_ok=True)
    db = duckdb.connect(config={"threads": 3})
    # Use as-filed consolidated values. Exclude comparatives, segments, YTD
    # interim figures, amended filings and non-standard extension tags.
    filings = defaultdict(dict)
    names = {}
    skipped = set()
    for quarter in QUARTERS:
        sub, num = [table(folder, k, quarter) for k in ("sub", "num")]
        rows = db.execute("""
            SELECT cik, name, fy, fp, filed, period, adsh, tag, value::DECIMAL(32,4)
            FROM read_parquet(?) s JOIN read_parquet(?) n USING (adsh)
            WHERE ((form='10-K' AND fp='FY') OR (form='10-Q' AND fp IN ('Q1','Q2','Q3')))
              AND fy BETWEEN '2023' AND '2026' AND ddate=period
              AND version LIKE 'us-gaap/%' AND uom='USD' AND tag IN (SELECT unnest(?))
              AND coalesce(coreg,'')='' AND coalesce(segments,'')=''
              AND qtrs=CASE WHEN tag IN ('Assets','Liabilities','CashAndCashEquivalentsAtCarryingValue')
                            THEN '0' WHEN fp='FY' THEN '4' ELSE '1' END
              AND try_cast(value AS DECIMAL(32,4)) IS NOT NULL
            ORDER BY cik, filed, adsh, tag
        """, [sub, num, list(TAGS)]).fetchall()
        for cik, name, year, fp, filed, period, acc, tag, value in rows:
            if value != int(value):
                continue
            names[cik] = name
            key = year + fp
            row = filings[cik].setdefault(key, [acc, filed, period, {}])
            facts = row[3]
            metric = TAGS[tag]
            if row[0] != acc:
                skipped.add((cik, key))
            elif metric not in facts:
                facts[metric] = [int(value), tag]
            elif facts[metric] and facts[metric][0] != int(value):
                facts[metric] = None
        print(quarter, len(rows), flush=True)
    for cik, key in skipped:
        filings[cik].pop(key)
    data = {cik: [names[cik], rows] for cik, rows in filings.items() if rows}
    print(len(data), "issuers,", sum(len(v[1]) for v in data.values()), "filings")
    encoded = json.dumps(data, sort_keys=True, separators=(",", ":")).encode()
    output.write_bytes(gzip.compress(encoded, compresslevel=7, mtime=0))


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("folder", type=Path)
    args = parser.parse_args()
    build(args.folder, Path(__file__).with_name("filings.json.gz"))
