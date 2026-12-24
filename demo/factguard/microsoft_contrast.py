"""Controlled source-derived contrast benchmark; not an IRYS report."""
from collections import Counter, defaultdict
from demo.factguard.__main__ import review

# Microsoft 2024 annual report income and cash flows statements, millions.
# https://www.microsoft.com/investor/reports/ar24/index.html
# Operating cash flow here is the table's "net cash from operations".
DATA = (
    ("revenue", 2024, 245122),
    ("revenue", 2023, 211915),
    ("operating income", 2024, 109433),
    ("operating income", 2023, 88523),
    ("net income", 2024, 88136),
    ("net income", 2023, 72361),
    ("operating cash flow", 2024, 118548),
    ("operating cash flow", 2023, 87582),
)


def cases():
    for metric, year, millions in DATA:
        amount = millions * 1_000_000
        ref = f"Microsoft FY{year} {metric} was ${amount:,}."
        other_year = 2023 if year == 2024 else 2024
        other_metric = "operating income" if metric == "revenue" else "revenue"
        scaled = f"Microsoft FY{year} {metric} was ${millions:,} million."
        variants = [("valid", ref, True), ("scaled", scaled, True)]
        variants += [("year", ref.replace(f"FY{year}", f"FY{other_year}"), False)]
        variants += [("metric", ref.replace(metric, other_metric), False)]
        variants += [("subject", ref.replace("Microsoft", "Acme"), False)]
        variants += [("negation", ref.replace(" was ", " was not "), False)]
        variants += [("value", ref.replace(f"{amount:,}", f"{amount+1:,}"), False)]
        for kind, draft, label in variants:
            yield kind, ref, draft, label


def evaluate():
    counts = defaultdict(Counter)
    passed = True
    for kind, ref, draft, valid in cases():
        row = review(ref, draft)["findings"][0]
        counts[kind]["amount-only matches"] += int(row["present"])
        counts[kind][row["reason"]] += 1
        if (row["reason"] == "matched") != valid:
            print(f"Unexpected {row['reason']} for {draft} against {ref}")
            passed = False
    for kind, count in counts.items():
        print(kind, dict(count))
    return passed


if __name__ == "__main__":
    raise SystemExit(0 if evaluate() else 1)
