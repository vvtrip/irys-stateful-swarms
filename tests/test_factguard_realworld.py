import json
from decimal import Decimal
from pathlib import Path

import pytest

from src.swarm.factguard import FactGuard, claims
from src.swarm.verification import verify_deterministic

FIXTURES = Path(__file__).resolve().parents[1] / "demo" / "factguard"


def load_report(name):
    return json.loads((FIXTURES / name).read_text(encoding="utf-8"))


def test_real_report_amounts_are_candidates():
    data = load_report("irys-datadog-exact-baseline.json")
    findings = FactGuard(data["draft"]).check(data["reference"])
    assert len(findings) == 10
    assert all(f.evidence and f.evidence.amount == f.expected.amount for f in findings)
    assert all(f.reason == "ambiguous" for f in findings)


def test_microsoft_comparison():
    data = load_report("irys-microsoft-fy2024-pre-alias.json")
    findings = FactGuard(data["draft"]).check(data["reference"])
    assert [f.reason for f in findings] == ["matched", "metric"] * 4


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
