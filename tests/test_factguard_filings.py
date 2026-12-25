"""Offline evidence retrieval, including figures absent from any reference list."""
import pytest

from demo.factguard.__main__ import REPORTS
from demo.factguard.filings import check_filing, search_issuers


def review(draft, **settings):
    return check_filing(draft, **settings)["findings"]


def test_new_claims_get_evidence_and_rounding_is_explicit():
    items = review("**Microsoft** FY2024 revenue was $245.122 billion.\n"
                   "Apple FY2024 revenue was $391.04 billion.\n"
                   "Microsoft FY2024 net income was $99 million.\nExtra $42.")
    assert [f["reason"] for f in items] == ["matched", "rounded", "amount", "unresolved"]
    assert items[1]["source"]["amount"] == "391035000000"
    assert items[2]["source"]["amount"] == "88136000000"
    assert items[2]["source"]["tag"] == "NetIncomeLoss"
    assert items[2]["source"]["url"] == (
        "https://www.sec.gov/Archives/edgar/data/789019/000095017024087843/"
        "0000950170-24-087843-index.html")
    assert items[2]["evidence"]["line"] == 3
    assert items[3]["source"] is None


def test_only_share_context_for_connected_metrics():
    items = review("MSFT FY2024 revenue was $245.122B and net income was $99 million. "
                   "Revenue was $245.122B.")
    assert [f["reason"] for f in items] == ["matched", "amount", "unresolved"]


def test_missing_context_and_explicit_company_conflict():
    issuer = search_issuers("MSFT")[0]
    assert issuer["cik"] == search_issuers("0000789019")[0]["cik"] == "789019"
    assert "2024FY" in issuer["periods"]
    draft = "Revenue was $245.122 billion."
    assert "company" in review(draft)[0]["message"]
    assert "year" in review(draft, issuer="789019")[0]["message"]
    assert review(draft, issuer="789019", period="2024FY")[0]["reason"] == "matched"
    assert review("Apple FY2024 revenue $245.122B", issuer="789019")[0]["reason"] == "unresolved"
    assert review("Microsoft FY2023 revenue $245.122B", period="2024FY")[0]["reason"] == "amount"


@pytest.mark.parametrize("draft", [
    "Acme FY2024 revenue $245.122 billion",
    "Microsoft and Apple FY2024 revenue $245.122 billion",
    "Apple FY2024 revenue in China was $391.035 billion",
    "Apple FY2024 iPhone revenue was $391.035 billion",
    "Microsoft FY2024 non-GAAP operating income $109.433 billion",
    "Microsoft FY2024 current assets $1 billion",
    "Microsoft FY2024 revenue was not $245.122 billion",
    "Microsoft FY2024 revenue CAD $245.122 billion",
    "Microsoft FY2024 revenue $245,12",
    "Microsoft FY2024 revenue €245.122 billion",
    "Microsoft FY2024 Q4 revenue $245.122 billion",
    "Microsoft FY2022 revenue $245.122 billion",
    "Microsoft FY2024 YTD Q2 revenue $62.02 billion",
    "Microsoft FY2024 revenue was $245.122 crore",
    "Microsoft FY2024 recurring revenue was $245.122 billion",
    "Microsoft FY2024 revenue grew by $245.122 billion",
])
def test_unsupported_or_ambiguous(draft):
    assert review(draft)[0]["reason"] == "unresolved"


@pytest.mark.parametrize("draft", [
    "MSFT Q2 FY2024 revenue $62.02 billion",
    "Tesla FY2024 revenue $97,690 million",
    "Microsoft FY2024 research and development was $29.510 billion",
    "Microsoft FY2024 cash and cash equivalents were $18.315 billion",
    "Snap Inc FY2024 net loss was $697.856 million",
    "Snap Inc FY2024 net income was -$697.856 million",
])
def test_distinct_metrics_and_durations(draft):
    assert review(draft)[0]["reason"] == "matched"


def test_saved_microsoft_report_without_references():
    draft = REPORTS["Microsoft · IRYS Quick"]["draft"]
    assert [i["reason"] for i in review(draft)] == ["matched"] * 8


@pytest.mark.parametrize("draft", [None, "", "Revenue grew by 3%", "$1 " * 51, "7" * 30,
                                   "a" * 1601, "x\n" * 16001])
def test_input_limits(draft):
    with pytest.raises(ValueError):
        check_filing(draft)


def test_invalid_overrides():
    for kwargs in [{"issuer": "99999999999"}, {"period": "FY24"}, {"issuer": []}, {"period": []}]:
        with pytest.raises(ValueError):
            check_filing("Revenue was $1.", **kwargs)
