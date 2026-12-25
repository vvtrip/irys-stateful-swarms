"""End-to-end financial research, including untrusted worker output."""
from concurrent.futures import ThreadPoolExecutor
import json
import threading

import pytest

from demo.factguard.research import research
from src.swarm.models import ModelResult
from src.swarm.verification import verify_deterministic


def test_three_metrics_with_date_range():
    report = research("Compare Tesla revenue, operating income and net income from FY2023 to FY2025.")
    assert report["metrics"] == ["revenue", "operating income", "net income"]
    assert len(report["rows"]) == 9


def test_research_evidence_and_gaps():
    report = research("Analyse Tesla’s financial performance over the last three years.")
    assert report["years"] == [2023, 2024, 2025]
    assert len(report["rows"]) == 9
    assert report["trends"][0] == "Revenue fell by $1,946,000,000 (2.0%) from FY2023 to FY2025."
    assert verify_deterministic(report["draft"], report["draft"].splitlines()) == (list(range(9)), [])
    assert {row["source"]["accession"] for row in report["rows"] if row["year"] == 2024} == {
        "0001628280-25-003063"}
    assert report["state"]["entries"][-1]["id"] == "report"
    assert len(report["state"]["entries"][-1]["supports"]) == 9
    partial = research("Datadog revenue FY2022 to FY2024")
    assert len(partial["gaps"]) == 1 and not partial["trends"]
    assert partial["state"]["signals"][0]["status"] == "open"
    assert len(partial["rows"]) == 2


@pytest.mark.parametrize("q", [None, [], "", "a"*241, "Tesla 2001 revenue", "Compare Tesla and Apple",
                                "Tesla and Acme revenue", "Tesla current assets", "Tesla 2024-25 revenue",
                                "Tesla Q1 2024 revenue", "Tesla last ten years", "Tesla FY2020 to FY2025 revenue",
                                "Tesla revenue forecast", "Tesla stock price", "Tesla EPS"])
def test_refuse_unsupported_questions(q):
    with pytest.raises(ValueError):
        research(q)


def test_real_dispatch_contract_and_correction():
    barrier = threading.Barrier(2, timeout=4)

    class Writer:
        def complete(self, prompt, **kwargs):
            barrier.wait()
            original = json.loads(prompt.splitlines()[-1])[0]
            if "revenue" in original:
                generated = original.replace("97,690,000,000", "9,000,000,000")
            else:
                generated = original + " Buy now."
            return ModelResult(json.dumps({"lines": [generated]}), 10, 20, 30, "fixture", 1)

    report = research("Tesla FY2024 revenue and net income", Writer())
    assert report["state"]["tokens"] == 60
    assert all(r["corrected"] for r in report["rows"])
    assert "Buy now" not in report["draft"] and "$97,690,000,000" in report["draft"]
    assert all(s["status"] == "addressed" for s in report["state"]["signals"])


def test_failed_writer_and_concurrent_isolation():
    class Broken:
        def complete(self, *args, **kwargs):
            raise TimeoutError

    with ThreadPoolExecutor(2) as pool:
        reports = list(pool.map(lambda q: research(q, Broken()), ["MSFT FY2024 revenue", "TSLA FY2024 revenue"]))
    for ticker, data in zip(["MSFT", "TSLA"], reports):
        assert data["draft"].startswith(ticker)
        assert data["workers"][0]["mode"] == "unavailable"
        assert len(data["state"]["entries"]) == 4
