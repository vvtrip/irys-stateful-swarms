import json
from decimal import Decimal
from pathlib import Path

import pytest

from src.swarm.factguard import FactGuard, claims
from src.swarm.verification import verify_deterministic

FIXTURES = Path(__file__).resolve().parents[1] / "demo" / "factguard"


def load_report(name):
    return json.loads((FIXTURES / name).read_text(encoding="utf-8"))


def test_report_rows_use_local_heading_and_scale():
    data = load_report("irys-datadog-exact-baseline.json")
    findings = FactGuard(data["draft"]).check(data["reference"])
    assert len(findings) == 10
    assert all(f.evidence and f.evidence.amount == f.expected.amount for f in findings)
    assert all(f.matched and f.evidence.context_lines == (1, 3) for f in findings)
    assert verify_deterministic(data["draft"], data["reference"].splitlines()) == (list(range(10)), [])


def test_microsoft_comparison():
    data = load_report("irys-microsoft-fy2024-pre-alias.json")
    findings = FactGuard(data["draft"]).check(data["reference"])
    assert len(findings) == 8 and all(f.matched for f in findings)
    assert verify_deterministic(data["draft"], data["reference"].splitlines()) == (list(range(8)), [])


@pytest.mark.parametrize("file,old,new,index", [
    ("datadog", "Datadog:", "OtherCo:", 0),
    ("datadog", "Q4 2024 revenue", "Q3 2024 revenue", 0),
    ("datadog", "FY2024 revenue", "FY2023 revenue", 1),
    ("datadog", "in thousands", "in millions", 1),
    ("datadog", "in thousands", "in thousands except cash flow", 2),
    ("datadog", "GAAP operating income:", "Non-GAAP operating income:", 2),
    ("datadog", "$9,392", "$9,393", 2),
    ("datadog", "$870,603", "CAD $870,603", 7),
    ("datadog", "$775,103", "$775,103 per share", 9),
    ("microsoft", "$211,915 million in FY2023", "$211,915 million in FY2022", 1),
    ("microsoft", "and **$211,915", "and OtherCo **$211,915", 1),
    ("microsoft", "and **$211,915", "and expenses of **$211,915", 1),
    ("microsoft", "and **$211,915", "and not **$211,915", 1),
    ("microsoft", "$87,582", "$87,581", 7),
])
def test_altered_report_claim_is_never_silently_accepted(file, old, new, index):
    name = "datadog-exact-baseline" if file == "datadog" else "microsoft-fy2024-pre-alias"
    data = load_report(f"irys-{name}.json")
    assert old in data["draft"]
    changed = data["draft"].replace(old, new, 1)
    _, unresolved = verify_deterministic(changed, data["reference"].splitlines())
    assert index in unresolved


def test_section_and_unit_scope():
    heading = "## Nova: Second Quarter and FY2022\nAll amounts below are in millions.\n"
    row = "- Sales: Q2 was $17; FY2022 was $28."
    fact = "Nova Q2 2022 sales $17M"
    assert FactGuard(heading + row).check(fact)[0].matched
    for boundary in ("## OtherCo", "Results for OtherCo", "All amounts below are in euros."):
        assert not FactGuard(heading + boundary + "\n" + row).check(fact)[0].matched


def test_shared_subject_is_limited_to_one_comparison():
    fact = "Nova FY2021 profit $12M"
    draft = "Nova reported profit of $17M in FY2022 and $12M in FY2021."
    assert FactGuard(draft).check(fact)[0].matched
    assert not FactGuard(draft.replace(" and ", ". ")).check(fact)[0].matched


def test_recorded_reviews_match_their_input_claims():
    for source, output in [
        ("irys-datadog-exact-baseline.json", "irys-datadog-exact-after.json"),
        ("irys-microsoft-fy2024-pre-alias.json", "irys-microsoft-fy2024-after.json"),
    ]:
        data = load_report(source)
        rows = load_report(output)["findings"]
        assert [r["expected"]["text"] for r in rows] == [
            line.rstrip(".") for line in data["reference"].splitlines()
        ]
        assert all(r["evidence"]["text"] in data["draft"] for r in rows)


def test_demo_compares_only_unchanged_reports():
    from demo.factguard.__main__ import REPORTS, review

    assert len(REPORTS) == 2
    for sample in REPORTS.values():
        reference, draft = sample["reference"], sample["draft"]
        result = review(reference, draft)
        assert result["previous"].count("matched") == {10: 0, 8: 4}[len(result["findings"])]
        assert all(row["reason"] == "matched" and row["source"]["url"].startswith("https://")
                   for row in result["findings"])
        assert review(reference, draft + " changed")["previous"] is None
        edited = review(reference.replace("revenue", "profit", 1), draft)
        assert edited["previous"] is None and edited["findings"][0]["source"] is None


def test_global_scale_is_forward_only_and_explicit_units_override():
    text = ("Acme revenue $3.\nAll amounts below are **in thousands**.\n"
            "Acme revenue $4.\nAcme revenue $5 million.")
    amounts = [c.amount for c in claims(text, draft=True)]
    assert amounts == [Decimal("3"), Decimal("4000"), Decimal("5000000")]


def test_basis_and_cash_flow_are_distinct_metrics():
    gaap = claims("Acme FY2024 GAAP operating income was $54 million.")[0]
    adjusted = claims("Acme FY2024 non-GAAP operating income was $54 million.")[0]
    assert gaap.metric != adjusted.metric
    cash = claims("Acme FY2024 cash was $54 million.")[0]
    flow = claims("Acme FY2024 operating cash flow was $54 million.")[0]
    assert cash.metric != flow.metric


def test_scope_exceptions_and_reset():
    text = "All amounts below are in thousands, except per share.\nAcme revenue $4."
    assert claims(text, draft=True)[0].amount == Decimal("4")
    text = "All amounts below are in thousands.\nAcme revenue $4.\nAll amounts below are in dollars.\nAcme revenue $5."
    values = claims(text, draft=True)
    assert [c.amount for c in values] == [Decimal("4000"), Decimal("5")]
    assert values[0].ambiguous


def test_basis_swap_is_not_matched():
    ref = "Acme FY2024 GAAP operating income was $54 million."
    draft = "Acme FY2024 non-GAAP operating income was $54 million."
    assert FactGuard(draft).check(ref)[0].reason == "metric"
    assert FactGuard(ref).check(ref)[0].reason == "matched"


def test_net_cash_from_operations_alias():
    ref = "Microsoft FY2024 net cash from operations was $118,548 million."
    same = "Microsoft FY2024 operating cash flow was $118,548 million."
    balance = "Microsoft FY2024 cash was $118,548 million."
    free = "Microsoft FY2024 free cash flow was $118,548 million."
    assert FactGuard(same).check(ref)[0].reason == "matched"
    assert FactGuard(ref).check(same)[0].reason == "matched"
    assert FactGuard(balance).check(ref)[0].reason == "metric"
    assert FactGuard(free).check(ref)[0].reason == "metric"


@pytest.mark.parametrize("reference,draft", [
    ("Acme US FY2024 revenue $4M", "Acme UK FY2024 revenue $4M"),
    ("Acme FY2024 revenue $4M", "Acme FY2024 revenue CAD $4M"),
    ("Acme FY2024 revenue $4M", "Acme FY2024 revenue C$4M"),
    ("Acme FY2024 revenue $4M", "Acme FY2024 revenue $4M AUD"),
    ("Acme FY2024 revenue $4M", "Acme FY2024 revenue $4M per share"),
    ("Acme FY2024 revenue $4M", "Acme FY2024 revenue $4M/share"),
    ("Acme operating income $4M", "Acme adjusted operating income $4M"),
    ("Acme FY2024 revenue $4", "All amounts below are in thousands, except per share.\n"
                              "Acme FY2024 revenue $4."),
    ("Acme FY2024 revenue $4", "All amounts below are in unspecified units.\n"
                              "Acme FY2024 revenue $4."),
])
def test_unsafe_equivalences_require_review(reference, draft):
    assert verify_deterministic(draft, [reference]) == ([], [0])
    assert verify_deterministic(reference, [draft]) == ([], [0])


def test_unit_exception_ends_at_unqualified_dollar_declaration():
    draft = ("All amounts below are in millions, except per share.\nAcme revenue $4.\n"
             "All amounts below are in dollars.\nAcme revenue $5.")
    assert verify_deterministic(draft, ["Acme revenue $4", "Acme revenue $5"]) == ([1], [0])
