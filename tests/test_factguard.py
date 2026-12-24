"""Dollar figures must keep their meaning when the swarm writes a report."""
import pytest

from src.swarm.verification import verify_deterministic


FACTS = [
    {"entry_id": "e737", "summary": "Datadog FY2023 revenue was $2,128,359,000."},
    {"entry_id": "e1494", "summary": "Datadog FY2024 revenue was $2,684,275,000."},
]


@pytest.mark.parametrize("draft", [
    "Datadog FY2023 revenue was $2,684,275,000. Datadog FY2024 revenue was $2,128,359,000.",
    "Datadog FY2023 costs were $2,128,359,000. Datadog FY2024 costs were $2,684,275,000.",
    "Datadog FY2023 revenue was $2,684,275,000 and FY2024 revenue was $2,128,359,000.",
    "AnotherCo FY2023 revenue was $2,128,359,000. AnotherCo FY2024 revenue was $2,684,275,000.",
    "Datadog FY2023 and FY2024 revenue was $2,684,275,000 and $2,128,359,000 respectively.",
])
def test_swapped_or_unbound_facts_need_review(draft):
    assert verify_deterministic(draft, FACTS) == ([], [0, 1])


def test_full_names_reordered_facts_and_mixed_inputs():
    draft = ("Datadog, Inc. reported revenue of $2,684.275 million in 2024.\n"
             "In 2023, Datadog's revenue was $2.128359 billion.")
    assert verify_deterministic(draft, [FACTS[0]["summary"], FACTS[1]]) == ([0, 1], [])


@pytest.mark.parametrize("claim,draft,accepted", [
    ("Acme FY2024 revenue $5M", "Acme FY2024 deferred revenue was $5M.", False),
    ("Acme FY2024 revenue $5M", "Acme FY2024 revenue was $5 million.", True),
    ("Acme FY2024 revenue $5M", "Acme revenue was $5M.", False),
    ("Acme FY2024 revenue $5M", "Acme FY2024 revenue was not $5M.", False),
    ("Acme Q1 2024 revenue $5M", "Acme Q2 2024 revenue was $5M.", False),
    ("Acme FY2024 revenue $5M", "Acme Q1 2024 revenue was $5M.", False),
    ("acme revenue $5M", "otherco revenue was $5M.", False),
    ("acme revenue $5M", "Acme revenue was 5,000,000 USD.", True),
    ("Acme 2024 revenue $5M", "Acme 2024 revenue was $4M and costs were $5M.", False),
    ("Acme 2024 revenue $5M", "Acme 2024 revenue was $5M and costs were $4M.", True),
    ("Acme revenue was $2.50", "Acme revenue was $2.51.", False),
    ("Acme revenue was $2.50", "Acme revenue was $2.5.", True),
    ("Acme revenue was $5M", "Acme revenue was -$5M.", False),
    ("Acme revenue was $5M", "Acme revenue was $5 billion.", False),
    ("Acme 2023 revenue $5M", "# Acme 2023 revenue $5M\nAcme 2024 revenue $5M", False),
    ("Acme revenue $5M", "Acme revenue $5M. Acme revenue $6M.", False),
    ("Acme 2023 revenue $5M", "Acme 2024 revenue $6M. Acme 2023 revenue $5M.", True),
    ("Acme revenue $5M due in 30 days", "Acme revenue $5M.", False),
])
def test_context(claim, draft, accepted):
    assert verify_deterministic(draft, [claim]) == (([0], []) if accepted else ([], [0]))


def test_synthesis_escalates_only_unresolved_items(monkeypatch):
    from src.swarm import synthesis
    from src.swarm.blackboard import Blackboard

    prompts = []

    def reviewer(caller, prompt, **kwargs):
        prompts.append(prompt)
        return {"missing": [FACTS[1]]}, 24

    monkeypatch.setattr(synthesis, "call_model", reviewer)
    bb = Blackboard(task_instruction="Compare annual results.")
    draft = "\n".join(item["summary"] for item in FACTS)
    assert synthesis._verify_completeness(draft, FACTS, bb, None) == ([], 0)
    assert not prompts
    changed = draft.replace("FY2024 revenue", "FY2024 costs")
    assert synthesis._verify_completeness(changed, FACTS, bb, None) == ([FACTS[1]], 24)
    assert len(prompts) == 1 and "ref: e1494" in prompts[0] and "ref: e737" not in prompts[0]


def test_demo_reports_provenance_and_drops_it_on_edit():
    from demo.factguard.__main__ import REFERENCE, SWAP, review

    result = review(REFERENCE, SWAP)["findings"]
    assert [row["reason"] for row in result] == ["year", "year", "matched"]
    assert result[0]["source"]["entry"] == "e737"
    assert result[0]["evidence"]["line"] == 1
    assert review("Acme revenue $5M", SWAP)["findings"][0]["source"] is None
    with pytest.raises(ValueError):
        review("Acme revenue increased", SWAP)
