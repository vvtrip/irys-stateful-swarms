"""Conservative, clause-local checks for dollar claims in synthesis drafts.

A match is evidence of coverage only. Ambiguity goes to the normal reviewer.
"""
from __future__ import annotations

from collections import defaultdict
from dataclasses import dataclass
from decimal import Decimal
import re


_NUMBER = r"(?:\d{1,3}(?:,\d{3})+|\d+)(?:\.\d+)?"
_SCALE = r"(?:[ \t]*(?:thousand|million|billion|bn|[kmb])\b)?"
MONEY = re.compile(
    rf"(?P<sign>(?:[-−][ \t]*)?)(?:(?:\$|USD\b)[ \t]*(?P<num>{_NUMBER})"
    rf"(?P<scale>{_SCALE})(?!\w|[.,]\d)|"
    rf"\b(?P<post>{_NUMBER})(?P<unit>{_SCALE})[ \t]*(?:dollars|USD)\b)",
    re.I,
)
_POWER = {"k": 3, "thousand": 3, "m": 6, "million": 6, "b": 9, "bn": 9, "billion": 9}
_PERIOD = re.compile(r"\b(?:fy[ \t-]*)?((?:19|20)\d{2})\b", re.I)
_QUARTER = re.compile(r"\bQ[1-4]\b", re.I)
_METRIC = re.compile(
    r"\b(?:enterprise value|purchase price|termination fee|net income|net loss|"
    r"(?:non[-\s]?gaap|gaap)\s+operating income|operating income|operating profit|"
    r"gross profit|operating cash flow|net cash from operations|free cash flow|"
    r"cost of revenues?|deferred revenues?|operating expenses?|"
    r"revenues?|sales|costs?|expenses?|profit|income|debt|assets|liabilities|"
    r"cash|earnings|fees?|payments?|rent|ebitda)\b", re.I,
)
# Split only at prose boundaries. Keep decimals, grouped digits and Inc. intact.
_BOUNDARY = re.compile(
    r"(?<!\bInc)(?<!\bLtd)(?<!\bCorp)(?<!\bCo)[.!?](?=\s|$)|;"
    r"|,\s+(?=(?:representing|compared|while|versus|but|and)\b)"
    r"|\b(?:represents|based on)\b", re.I,
)
_JOIN = re.compile(r"\s+(?:and|but|versus|vs\.?|while|compared (?:to|with))\s+", re.I)
_UNCERTAIN = re.compile(r"\b(?:not|never|neither|instead|respectively|excluding)\b", re.I)
# The comparison unit is total USD. Do not silently strip a currency, a
# per-share denominator or an unsupported accounting qualification.
_UNSUPPORTED = re.compile(
    r"\b(?:CAD|AUD|NZD|SGD|HKD|EUR|GBP|INR|JPY|CNY|adjusted|unadjusted)\b"
    r"|\b(?:CA?|AU?|NZ|SG|HK|S)\s*\$|\bper[-\s]+(?:diluted\s+)?share\b"
    r"|/\s*share\b|[£€₹¥]", re.I,
)
_REGION = re.compile(r"\b(?:US|UK|USA|EMEA|APAC|EU|Canada|India|Australia)\b")
_DECLARATION = re.compile(r"^\s*all amounts below are\b", re.I)
_UNIT = re.compile(r"^\s*all amounts below are in (thousands|millions|billions|dollars)\b", re.I)
_IGNORE = set("""
    in for on as at during by the a an this that total reported annual year ended
    fiscal company transaction acquisition merger agreement proposed ttm trailing
    twelve month million billion thousand usd dollars inc corporation corp ltd llc
    of to from is was were are with and or its has had have under value amount
    earned totaled totalled generated reached recorded results approximately about
    january february march april may june july august september october november december
""".split())


def _amount(match: re.Match, default_scale: int = 0) -> Decimal:
    number = (match["num"] or match["post"]).replace(",", "")
    unit = (match["scale"] or match["unit"] or "").strip().lower()
    sign = "-" if match["sign"].strip() else ""
    # Construct directly from digits, avoiding float conversion and cent truncation.
    return Decimal(f"{sign}{number}e{_POWER.get(unit, default_scale)}")


def _metric(text: str) -> str:
    name = re.sub(r"^non[\s-]?gaap", "non-gaap", text.lower())
    return {"revenues": "revenue", "costs": "cost", "expenses": "expense",
            "fees": "fee", "payments": "payment",
            "net cash from operations": "operating cash flow"}.get(name, name)


@dataclass(frozen=True)
class Claim:
    amount: Decimal
    text: str
    line: int
    year: str
    quarter: str
    metric: str
    subject: str
    ambiguous: bool


def _parse(text: str, line: int, default_scale: int | None = 0) -> list[Claim]:
    amounts = list(MONEY.finditer(text))
    if not amounts:
        return []
    if len(amounts) > 1:
        parts = _JOIN.split(text)
        if len(parts) > 1:
            return [claim for part in parts for claim in _parse(part, line, default_scale)]

    context = MONEY.sub(" ", text)
    years = set(_PERIOD.findall(context))
    quarters = set(_QUARTER.findall(context.upper()))
    metrics = [_metric(m.group()) for m in _METRIC.finditer(context)]
    # A conservative subject hint, not named-entity recognition. Require a whole
    # word match so "Acme" cannot silently match "AcmeCorp".
    rest = _PERIOD.sub(" ", _QUARTER.sub(" ", _METRIC.sub(" ", context)))
    words = [w for w in re.findall(r"\b[A-Za-z][\w-]*\b", rest) if w.lower() not in _IGNORE]
    subject = next((w.lower() for w in words if w[0].isupper()), "")
    if not subject and words:
        subject = words[0].lower()
    regions = set(_REGION.findall(context))
    if regions:
        subject = " ".join([subject, *sorted(r.lower() for r in regions if r.lower() != subject)])
    ambiguous = (len(amounts) != 1 or len(years) > 1 or len(quarters) > 1
                 or len(metrics) > 1 or bool(_UNCERTAIN.search(text))
                 or len(regions) > 1 or bool(_UNSUPPORTED.search(text))
                 or bool(re.search(r"\(\s*\$|\$\s*[-−]", text)))
    return [Claim(_amount(m, default_scale or 0), text.strip(), line, min(years, default=""),
                  min(quarters, default=""), metrics[0] if metrics else "",
                  subject, ambiguous or (default_scale != 0 and not (m["scale"] or m["unit"])))
            for m in amounts]


def claims(text: str, *, draft: bool = False) -> list[Claim]:
    result = []
    default_scale = 0

    for line, body in enumerate(text.splitlines(), 1):
        clean = body.replace("*", "")
        if _DECLARATION.match(clean):
            # None means unknown. Zero is an explicit dollar scale and can match.
            decl = _UNIT.match(" ".join(clean.split()))
            default_scale = None
            if decl and not re.search(r"\b(?:except|excluding|per share|unless)\b", clean, re.I):
                default_scale = _POWER.get(decl[1].lower().rstrip("s"), 0)
            continue

        if "$" not in body and "usd" not in body.lower() and "dollars" not in body.lower():
            continue
        if draft and (body.lstrip().startswith("#") or
                      (len(body.strip()) <= 80 and re.match(r"^\s*\d+\.\s+", body))):
            continue
        for part in _BOUNDARY.split(body):
            result.extend(_parse(part, line, default_scale))
    return result


@dataclass(frozen=True)
class Finding:
    expected: Claim
    evidence: Claim | None
    reason: str

    @property
    def matched(self) -> bool:
        return self.reason == "matched"


def _difference(expected: Claim, actual: Claim) -> str:
    if expected.ambiguous or actual.ambiguous:
        return "ambiguous"
    for field in ("year", "quarter", "metric", "subject"):
        value = getattr(expected, field)
        if value and value != getattr(actual, field):
            return field
    if expected.year and actual.quarter and not expected.quarter:
        return "ambiguous"
    return "matched"


class FactGuard:
    """Index one draft once, then check each required summary independently."""

    def __init__(self, draft: str):
        self.by_amount = defaultdict(list)
        self.by_context = defaultdict(list)
        for claim in claims(draft, draft=True):
            self.by_amount[claim.amount].append(claim)
            if claim.metric and not claim.ambiguous:
                key = (claim.subject, claim.metric, claim.year, claim.quarter)
                self.by_context[key].append(claim)

    def check(self, summary: str) -> list[Finding]:
        return [self._check(c) for c in claims(summary)]

    def _check(self, expected: Claim) -> Finding:
        candidates = self.by_amount.get(expected.amount, [])
        key = (expected.subject, expected.metric, expected.year, expected.quarter)
        context = self.by_context.get(key, [])
        if not candidates:
            return Finding(expected, context[0] if context else None, "amount" if context else "missing")
        for actual in candidates:
            if _difference(expected, actual) == "matched":
                conflict = next((c for c in context if c.amount != expected.amount), None)
                if conflict:
                    return Finding(expected, conflict, "conflict")
                return Finding(expected, actual, "matched")
        return Finding(expected, candidates[0], _difference(expected, candidates[0]))
