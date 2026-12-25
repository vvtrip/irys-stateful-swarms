"""Find primary financial statement evidence for draft USD amounts, offline."""
from collections import defaultdict
from dataclasses import asdict, replace
from decimal import Decimal, ROUND_HALF_UP
from functools import lru_cache
import gzip
import json
from pathlib import Path
import re
from time import perf_counter

from src.swarm.factguard import MONEY, claims

SNAPSHOT_RANGE = "2023 Q1 – 2026 Q3"

# Explicit shortcuts only. Name lookup covers the rest of the issuer index.
TICKERS = dict(zip(
    "AAPL MSFT AMZN DDOG NVDA TSLA GOOGL GOOG META NFLX ADBE ORCL WMT AMD INTC CRM COST".split(),
    "320193 789019 1018724 1561550 1045810 1318605 1652044 1652044 1326801 "
    "1065280 796343 1341439 104169 2488 50863 1108524 909832".split(), strict=True))
QUALIFIERS = re.compile(
    r"\b(?:segment|segmental|international|domestic|regional|recurring|subscription|product|"
    r"service[s]?|cloud|digital|organic|deferred|quarterly|quarter|half|months?|projected|"
    r"forecast|guidance|growth|expected|estimate[d]?|target|increase[d]?|decrease[d]?|"
    r"non[- ]?gaap|adjusted|ttm|ytd|per[- ]share|diluted|attributable|continuing|"
    r"prior|next|last|calendar|pro forma|would|could|may|exceed(?:ed)?|below|above|over|under|"
    r"crore[s]?|lakh[s]?|trillion[s]?|current|long[- ]term|foreign|"
    r"margin|remaining|backlog|per|each|nearly|minimum|maximum)\b|%", re.I)
METRICS = {"revenues": "revenue", "sales": "revenue", "operating profit": "operating income",
           "gaap operating income": "operating income", "operating expenses": "operating expenses",
           "net loss": "net income"}
PERIOD = re.compile(r"((?:19|20)\d\d)(FY|Q[1-4])")
SKIP = {"the", "in", "for", "a", "as", "an", "was", "it", "its", "at", "from", "by",
        "one", "new", "all", "total", "net", "operating", "cash", "gross", "on", "year",
        "income", "revenue", "reported", "sales", "company", "with", "and", "us", "of"}
# A consolidated result should never substantiate a geographic or product
# breakdown just because the number happens to agree. Defer unfamiliar wording.
PROSE = SKIP | set("""
    s to were is are our we this that during ended ending fiscal fy annual
    consolidated worldwide global gaap amount amounts value dollars usd
    billion million thousand about around approximately roughly
    stood came reached amounted generated posted recorded delivered had has
    earned reports recognized achieved totaled totalled
    revenues profit loss flow flows operations provided used activities
    assets liabilities equivalents expenses expense research development
    inc incorporated corp corporation ltd limited plc co llc
""".split())


def unknown_scope(text, cik, name):
    words = set(norm(MONEY.sub(" ", text)).split())
    known = PROSE | set(norm(name).split())
    known.update(t.lower() for t, issuer in TICKERS.items() if issuer == cik)
    return any(not re.fullmatch(r"(?:fy)?(?:19|20)\d{2}|q[1-4]", w) for w in words - known)


def norm(text):
    return " ".join(re.findall("[a-z0-9]+", text.lower()))


@lru_cache(maxsize=1)
def index():
    with gzip.open(Path(__file__).with_name("filings.json.gz"), "rt", encoding="utf-8") as f:
        records = json.load(f)
    names = defaultdict(set)
    for cik, (name, _) in records.items():
        key = norm(re.sub(r"\s*/[A-Z ]{2,4}/?$", "", name))
        short = re.sub(r"(?: (?:inc|corp|co|corporation|ltd|plc|llc|incorporated|limited))+$", "", key)
        for alias in (key, short):
            if len(alias) >= 3 and alias not in SKIP:
                names[alias].add(cik)
    for alias, cik in {"amazon": "1018724", "meta": "1326801", "costco": "909832",
                       "uber": "1543151"}.items():
        if cik in records:
            names[alias].add(cik)
    return records, names


def search_issuers(query):
    records, names = index()
    term = norm(query)
    if len(term) < 2:
        return []
    direct = names.get(term, set()) | {TICKERS.get(term.upper()), term.lstrip("0")}
    choices = [(cik not in direct, name, cik) for cik, (name, _) in records.items()
               if cik in direct or term in norm(name)]
    return [{"cik": cik, "name": name, "periods": sorted(records[cik][1], reverse=True)}
            for _, name, cik in sorted(choices)[:12]]


def resolve(text):
    """Prefer the longest exact corporate name. Never pick between two issuers."""
    records, aliases = index()
    clean = MONEY.sub(" ", text)
    tokens = norm(clean).split()
    found = set()
    i = 0
    while i < len(tokens):
        for n in range(min(12, len(tokens)-i), 0, -1):
            key = " ".join(tokens[i:i+n])
            if key in aliases:
                found.update(aliases[key])
                i += n
                break
        else:
            i += 1
    for ticker in re.findall(r"\b[A-Z]{2,5}\b", clean):
        if ticker in TICKERS and TICKERS[ticker] in records:
            found.add(TICKERS[ticker])
    return found


def display(value):
    digits = format(abs(value), ",f")
    if "." in digits:
        digits = digits.rstrip("0").rstrip(".")
    return ("−" if value < 0 else "") + "$" + digits


def filing_source(cik, key, metric):
    """Resolve an issuer, period and metric before inspecting the draft amount."""
    name, filings = index()[0][cik]
    if key not in filings:
        return None
    year, quarter = key[:4], key[4:]
    accession, filed, period, facts = filings[key]
    form = "10-K" if quarter == "FY" else "10-Q"
    url = f"https://www.sec.gov/Archives/edgar/data/{cik}/{accession.replace('-', '')}/{accession}-index.html"
    source = {"entry": name, "document": f"{form} · {filed[:4]}-{filed[4:6]}-{filed[6:]}",
              "url": url, "accession": accession, "period_end": period,
              "text": f"{name} · {quarter} {year}"}
    if facts.get(metric):
        amount, tag = facts[metric]
        source.update(tag=tag, amount=str(amount), text=f"{quarter} {year} · {metric.capitalize()} · {display(amount)}")
    return source


def check_claim(claim, mention, preferred, default_period):
    records, _ = index()
    text = claim.text
    evidence = asdict(claim)
    evidence["display_amount"] = format(claim.amount, ",f")
    item = {"evidence": evidence, "mention": mention, "reason": "unresolved", "source": None}

    def defer(message):
        return dict(item, message=message)

    if claim.ambiguous or QUALIFIERS.search(text) or re.search(r"\b(?:US|UK|EMEA|APAC|EU|Canada|India|Australia)\b", text):
        return defer("Ambiguous scope. Use a single consolidated US dollar figure with its fiscal period.")
    candidates = resolve(text)
    if not candidates and claim.context_lines:
        candidates = resolve(claim.subject)
    if len(candidates) > 1:
        return defer("Multiple companies match this statement. Separate the companies or use a full legal name.")
    if preferred and candidates and preferred not in candidates:
        return defer("The named company differs from the selected issuer. Check the company.")
    if not candidates and preferred and claim.subject and claim.subject not in {"it", "its", "our", "we"}:
        return defer("Unrecognized subject. Check the company name against the selected issuer.")
    cik = next(iter(candidates), preferred)
    if not cik:
        return defer("Choose the company in the reference settings or name it in this claim.")
    name, filings = records[cik]
    item["issuer"] = {"name": name, "cik": cik}
    metric = METRICS.get(claim.metric, claim.metric)
    if metric.startswith("research and development"):
        metric = "research and development"
    if not metric:
        return defer("Could not identify a supported financial metric. Check the original statement.")
    year = claim.year or default_period[:4]
    if not year:
        return defer("Choose a fiscal year in the reference settings or add a year to this claim.")
    quarter = claim.quarter or (default_period[4:] if not claim.year else "") or "FY"
    key = year + quarter
    item["period"] = key
    source = filing_source(cik, key, metric)
    if source is None:
        return defer(f"No {quarter} {year} statement for {name} in this snapshot. Check the original filing.")
    item["source"] = source
    if "amount" not in source:
        return defer("No unambiguous consolidated value for this metric in the indexed filing.")
    if unknown_scope(text, cik, name):
        return defer("Unclear scope. Check whether this is a consolidated figure in the linked filing.")
    amount = int(source["amount"])
    value = -abs(claim.amount) if claim.metric == "net loss" else claim.amount
    if value == amount:
        return dict(item, reason="matched", message="Exact match to the filed amount.")
    unit = re.search(r"([\d,]+)(?:\.(\d+))?\s*(thousand|million|billion|bn|k|m|b)\b", mention, re.I)
    if unit and value:
        power = {"k": 3, "m": 6, "b": 9, "t": 3}[unit[3][0].lower()]
        step = power - len(unit[2] or "")
        if step > 0 and Decimal(amount).quantize(Decimal(f"1e{step}"), rounding=ROUND_HALF_UP) == value:
            return dict(item, reason="rounded", message="Consistent at the stated precision. See the exact amount.")
    return dict(item, reason="amount", message=f"Difference of {display(abs(value - amount))}. Check the cited filing.")


def check_filing(draft, issuer="", period=""):
    start = perf_counter()
    if not isinstance(draft, str) or not draft.strip() or len(draft) > 32000:
        raise ValueError("Enter a draft of up to 32,000 characters.")
    if not isinstance(issuer, str) or (issuer and issuer not in index()[0]):
        raise ValueError("Choose a company from the issuer list.")
    if not isinstance(period, str) or (period and not PERIOD.fullmatch(period)):
        raise ValueError("Choose a valid fiscal period.")
    if any(len(s) > 1600 for s in draft.splitlines()) or re.search(r"\d{30}", draft):
        raise ValueError("Split long paragraphs into lines and check unusually long numbers.")
    clean = draft.replace("**", "")
    if len(list(MONEY.finditer(clean))) > 50:
        raise ValueError("Check up to 50 dollar figures at a time.")
    by_line = defaultdict(list)
    for claim in claims(clean, draft=True):
        by_line[claim.line].append(claim)
    results = []
    for line, text in enumerate(clean.splitlines(), 1):
        mentions = [m.group() for m in MONEY.finditer(text)]
        extracted = by_line[line]
        if len(extracted) != len(mentions) or re.search(r"[$€£₹¥]|\bUSD\b", MONEY.sub("", text), re.I):
            results.append({"evidence": {"text": text, "line": line}, "reason": "unresolved",
                            "source": None, "message": "Unparsed amount or currency. Review the full line."})
            continue
        # Share context only for a bare second metric joined by "and".
        # A new sentence, a new subject or contradictory periods require review.
        for i, (a, b) in enumerate(zip(extracted, extracted[1:]), 1):
            pair = re.search(r"(?:^|[.!?;])\s*(" + re.escape(a.text) + r",?\s+and\s+"
                             + re.escape(b.text) + r")(?=[.!?;]|$)", text, re.I)
            if (a.year and a.subject and not a.ambiguous and not b.subject and b.metric
                    and not b.year and not b.quarter and not b.context_lines and pair):
                named = resolve(a.text)
                if len(named) == 1 and not QUALIFIERS.search(a.text):
                    extracted[i] = replace(b, year=a.year, quarter=a.quarter, subject=a.subject,
                                           text=pair[1], context_lines=(line,))
        for claim, mention in zip(extracted, mentions, strict=True):
            results.append(check_claim(claim, mention, issuer, period))
    if not 1 <= len(results) <= 50:
        raise ValueError("Include 1–50 USD amounts, for example Microsoft FY2024 revenue was $245.122 billion.")
    return {"mode": "filings", "findings": results, "snapshot": SNAPSHOT_RANGE,
            "ms": round((perf_counter() - start) * 1000, 2)}
