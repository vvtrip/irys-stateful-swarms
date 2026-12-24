from decimal import Decimal

from src.swarm.factguard import FactGuard, claims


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
