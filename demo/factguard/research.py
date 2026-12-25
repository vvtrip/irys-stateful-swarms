"""Bounded annual filing research using Irys entries, signals and verification."""
from concurrent.futures import ThreadPoolExecutor
from decimal import Decimal
import json
import os
from urllib.request import HTTPRedirectHandler, ProxyHandler, Request, build_opener
import re
from time import perf_counter

from src.swarm.blackboard import Blackboard
from src.swarm.models import Entry, EntrySource, Signal, WorkerRecord, ModelResult
from src.swarm.verification import verify_deterministic
from src.swarm.worker_dispatch import call_model

from .filings import SNAPSHOT_RANGE, TICKERS, check_filing, display, filing_source, index, resolve


class NoRedirect(HTTPRedirectHandler):
    def redirect_request(self, req, fp, code, msg, headers, newurl):
        return None


class LocalWriter:
    """Use an explicitly configured Ollama model on loopback only."""

    def __init__(self, model):
        self.model = model
        self.client = build_opener(ProxyHandler({}), NoRedirect())

    def complete(self, prompt, *, max_tokens, json_mode):
        start = perf_counter()
        if self.model == "llama.cpp":
            count = len(json.loads(prompt.splitlines()[-1]))
            schema = {"type": "object", "properties": {"lines": {"type": "array",
                      "items": {"type": "string"}, "minItems": count, "maxItems": count}},
                      "required": ["lines"], "additionalProperties": False}
            body = json.dumps(dict(messages=[{"role": "user", "content": prompt}],
                                   max_tokens=max_tokens, temperature=0,
                                   response_format={"type": "json_object", "schema": schema})).encode()
            req = Request("http://127.0.0.1:18082/v1/chat/completions", body,
                          {"Content-Type": "application/json"})
            with self.client.open(req, timeout=45) as response:
                data = json.loads(response.read(64000))
            usage = data["usage"]
            return ModelResult(data["choices"][0]["message"]["content"], usage["prompt_tokens"],
                               usage["completion_tokens"], usage["total_tokens"], data["model"],
                               round((perf_counter()-start)*1000))
        body = json.dumps(dict(model=self.model, prompt=prompt, stream=False, format="json",
                               options={"temperature": 0, "num_predict": max_tokens})).encode()
        req = Request("http://127.0.0.1:11434/api/generate", body, {"Content-Type": "application/json"})
        with self.client.open(req, timeout=45) as response:
            data = json.loads(response.read(64000))
        tin, tout = int(data["prompt_eval_count"]), int(data["eval_count"])
        return ModelResult(str(data["response"]), tin, tout, tin+tout, self.model,
                           round((perf_counter()-start)*1000))


def configured_writer():
    model = os.getenv("FACTGUARD_WRITER")
    return LocalWriter(model) if model and not os.getenv("VERCEL") else None

DEFAULT = ("revenue", "operating income", "net income")
METRICS = {
    "revenue": r"revenues?|sales",
    "operating income": r"operating (?:income|profit|loss)",
    "net income": r"net (?:income|profit|loss)|earnings",
    "gross profit": r"gross profit",
    "operating cash flow": r"operating cash flow|cash from operations",
    "assets": r"assets",
    "liabilities": r"liabilities",
    "operating expenses": r"operating expenses",
    "research and development": r"research and development|r&d",
    "cash and cash equivalents": r"cash and cash equivalents",
}
UNSUPPORTED = re.compile(
    r"\b(?:q[1-4]|quarters?|quarterly|segments?|margins?|ytd|ttm|adjusted|non.gaap|"
    r"dividends?|eps|per share|prices?|stocks?|valuation|forecasts?|predict\w*|ebitda|"
    r"free cash flow|debt|guidance|calendar|subscription|regional|international|"
    r"cloud|services|products?|current assets|current liabilities|market cap)\b", re.I)


def plan(question):
    if not isinstance(question, str) or not 2 <= len(question.strip()) <= 240:
        raise ValueError("Enter a question of 2–240 characters.")
    question = question.strip()
    if UNSUPPORTED.search(question) or "$" in question or re.search(r"[\x00-\x1f\ud800-\udfff]", question):
        raise ValueError("Ask about annual consolidated results. For quarterly amounts use Search SEC filings.")
    if re.search(r"\d{4}[-–/]\d{2}\b|\b(?:19|20)\d{2}\d|\b(?:first|second|third|fourth) quarter", question, re.I):
        raise ValueError("Use four-digit fiscal years, for example FY2023 to FY2025.")
    candidates = resolve(question)
    if len(candidates) != 1:
        raise ValueError("Name one indexed issuer, such as Tesla or MSFT. Use the legal name if ambiguous.")
    cik = next(iter(candidates))
    name, filings = index()[0][cik]
    # Avoid turning a comparison against an unknown second company into a
    # single-company result. Strip known year and metric pairs first.
    rest = re.sub(r"\b(?:fy\s*)?\d{4}\b", " ", question, flags=re.I)
    # Consume a conjunction only when it joins recognized metrics. Removing
    # both metrics first leaves "and from FY..." looking like a second issuer.
    metric_pattern = "|".join(METRICS.values())
    rest = re.sub(rf"\b(?:{metric_pattern})\b", "#", rest, flags=re.I)
    rest = re.sub(r"#\s*,?\s*(?:and|with|vs\.?|versus|against)\s*#", " ", rest, flags=re.I)
    if re.search(r"\b(?:versus|vs\.?|against|and|with)\s+[A-Za-z]", rest, re.I):
        raise ValueError("Use one issuer per report. Enter a second company in its own question.")
    available = sorted(int(k[:4]) for k in filings if k.endswith("FY"))
    if not available:
        raise ValueError(f"No annual figures for {name} in this snapshot.")
    raw = re.findall(r"\b(?:fy\s*)?((?:19|20)\d\d)\b", question, re.I)
    years = sorted({int(y) for y in raw})
    span = re.search(r"\b(?:last|past|latest|previous)\s+(\w+)\s+(?:fiscal\s+)?years?\b", question, re.I)
    if span:
        count = {"one": 1, "two": 2, "three": 3, "four": 4}.get(span[1].lower())
        if not count and span[1] in ("1", "2", "3", "4"):
            count = int(span[1])
        if not count or years:
            raise ValueError("Choose one to four recent fiscal years or give an explicit range.")
    elif not years:
        count = 1 if re.search(r"\b(?:latest|last|recent)\b", question, re.I) else 3
    if not years:
        if not span and re.search(r"\b(?:fy\s*\d+|\d+\s+years?|20\d\d)\b", question, re.I):
            raise ValueError("Use four-digit fiscal years or ask for the last three years.")
        years = list(range(available[-1] - count + 1, available[-1] + 1))
    elif len(years) == 1 and re.search(r"\bsince\b", question, re.I):
        years = list(range(years[0], available[-1]+1))
    elif len(years) == 2 and re.search(r"\d{4}\s*(?:[-–—]|to|through|until)\s*(?:fy\s*)?\d{4}", question, re.I):
        years = list(range(years[0], years[-1]+1))
    if not 1 <= len(years) <= 4 or not set(years).intersection(available):
        raise ValueError(f"Choose up to four years. Annual filings indexed for {name}: {', '.join(map(str, available))}.")
    metrics = [m for m, pattern in METRICS.items() if re.search(rf"\b(?:{pattern})\b", question, re.I)]
    if len(metrics) > 4:
        raise ValueError("Select at most four metrics.")
    if not metrics and not re.search(r"\b(?:performance|results?|financ\w*|analyse|analyze|analysis|report|overview|summary|compare|summari[sz]e|trend[s]?)\b", question, re.I):
        raise ValueError("Ask about revenue, operating income or net income, or request a financial overview.")
    return cik, years, metrics or list(DEFAULT)


def _collect(cik, year, metrics):
    """One worker per fiscal year. The coordinator alone mutates shared state."""
    return [(year, m, filing_source(cik, f"{year}FY", m)) for m in metrics]


def _trend(metric, series, years):
    if len(years) < 2 or any(y not in series for y in years):
        return None
    a, b = (int(series[y]["amount"]) for y in (years[0], years[-1]))
    difference = b - a
    change = "was unchanged"
    if difference:
        change = ("rose by " if difference > 0 else "fell by ") + display(abs(difference))
        if a > 0 and b >= 0:
            change += f" ({abs(Decimal(difference)*100/a):.1f}%)"
    return f"{metric.capitalize()} {change} from FY{years[0]} to FY{years[-1]}."


def _write(entries, caller):
    """A model may rephrase observations. An exact evidence gate controls release."""
    original = [e.content for e in entries]
    if caller is None:
        return original, "template", 0
    prompt = (
        'You are a financial statement writer. Return only JSON {"lines":["..."]}. '
        'Write one factual sentence per input in the original order. Preserve the exact '
        'company, FY year, metric and USD amount. You may use equivalent units such as '
        'million or billion. Use the form "Company FY2024 revenue was $1 billion." '
        'No commentary or extra claims. Source records follow as JSON.\n' + json.dumps(original)
    )
    try:
        result, tokens = call_model(caller, prompt, max_tokens=500)
    except (OSError, ValueError, KeyError, IndexError, TypeError, RuntimeError, AttributeError):
        return original, "unavailable", 0
    lines = result.get("lines")
    if (not isinstance(lines, list) or len(lines) != len(original)
            or any(not isinstance(s, str) or not s.strip() or len(s) > 240 or len(s.splitlines()) != 1
                   for s in lines)):
        return original, "invalid response", tokens
    return lines, "model", tokens


def _passes(line, entry, cik):
    """Check both directions. A correct required figure cannot hide an extra claim."""
    try:
        if line != entry.content:
            # Accept only a restatement of the amount in the original sentence.
            prefix = entry.content.rsplit(" was ", 1)[0]
            if not re.fullmatch(re.escape(prefix) + r" was -?\$[0-9,.]+(?: (?:million|billion|thousand))?\.", line):
                return False
        if verify_deterministic(line, [entry.content]) != ([0], []):
            return False
        findings = check_filing(line, issuer=cik)["findings"]
        return (len(findings) == 1 and findings[0]["reason"] == "matched"
                and findings[0]["source"]["url"] == entry.source.document
                and findings[0]["source"]["tag"] == entry.source.section)
    except (ValueError, ArithmeticError):
        return False


def _issuer_label(cik):
    name = index()[0][cik][0]
    for ticker, issuer in TICKERS.items():
        if issuer == cik:
            return ticker
    return name


def research(question, caller=None):
    start = perf_counter()
    cik, years, metrics = plan(question)
    name = index()[0][cik][0]
    label = _issuer_label(cik)
    board = Blackboard(task_instruction=question.strip(), iteration=1)
    board.add_entry(Entry(id="plan", type="strategy", created_by=WorkerRecord("planner", "Scope", 1),
                          content=f"{name} · {years} · {', '.join(metrics)}"))
    gaps, evidence = [], {}
    with ThreadPoolExecutor(max_workers=len(years)) as pool:
        jobs = [pool.submit(_collect, cik, year, metrics) for year in years]
        for job in jobs:
            for year, metric, source in job.result():
                key = f"fy{year}-{metrics.index(metric)+1}"
                if not source or "amount" not in source:
                    msg = f"FY{year} · {metric} · " + ("No annual filing" if not source else "No unique value")
                    board.add_signal(Signal(id=key, content=msg, origin_entry="plan", iteration_created=1))
                    gaps.append(msg)
                    continue
                evidence[key] = source
                amount = display(int(source["amount"])).replace("−", "-")
                content = f"{label} FY{year} {metric} was {amount}."
                board.add_entry(Entry(id=key, content=content, tags=[metric, str(year)],
                                      source=EntrySource(source["url"], source["tag"], source["amount"]),
                                      created_by=WorkerRecord(f"filing-{year}", "10-K retrieval", 1)))
    if not evidence:
        raise ValueError(f"No unambiguous values for {name} in the selected filings. Try another metric.")
    board.iteration = 2
    observations = [e for e in board.entries if e.type == "observation"]
    groups = [[e for e in observations if e.tags[0] == metric] for metric in metrics]
    # Independent analytical workers read the same frozen set of observations.
    active = [g for g in groups if g]
    with ThreadPoolExecutor(max_workers=len(active)) as pool:
        jobs = [pool.submit(_write, group, caller) for group in active]
        drafts = [job.result() for job in jobs]
    board.iteration = 3
    workers, rows, report = [], [], []
    for group, (lines, mode, tokens) in zip(active, drafts, strict=True):
        metric = group[0].tags[0]
        board.total_tokens_used += tokens
        workers.append({"metric": metric, "mode": mode})
        series = {}
        for entry, candidate in zip(group, lines, strict=True):
            year = int(entry.tags[1])
            source = evidence[entry.id]
            good = _passes(candidate, entry, cik)
            repair = []
            if not good:
                signal = Signal(id=f"review-{entry.id}", content=f"Recheck {entry.id}",
                                origin_entry=entry.id, iteration_created=3)
                board.add_signal(signal)
                candidate = entry.content
                good = _passes(candidate, entry, cik)
                if good:
                    repair.append(signal.id)
            if not good:
                gaps.append(f"FY{year} · {metric} · Could not verify the wording. Check the filing.")
                continue
            entry.verified = True
            board.add_entry(Entry(id="checked-"+entry.id, type="analysis", content=candidate,
                                  created_by=WorkerRecord("FactGuard", "Filing and context check", 3),
                                  supports_entries=[entry.id], addresses_signals=repair, verified=True))
            report.append(candidate)
            series[year] = source
            rows.append({"year": year, "metric": metric, "source": source, "text": candidate,
                         "id": entry.id, "corrected": bool(repair)})
        trend = _trend(metric, series, years)
        if trend:
            board.add_entry(Entry(id=f"change-{group[0].id}", type="calculation", content=trend,
                                  supports_entries=[e.id for e in group],
                                  created_by=WorkerRecord("calculator", "Endpoint change", 3)))
    board.iteration = 4
    draft = "\n".join(report)
    if not rows:
        raise ValueError("No lines passed both checks. Try the filing search with an explicit company name.")
    _, unresolved = verify_deterministic(draft, [board.find_entry(r["id"]).content for r in rows])
    if unresolved:
        raise ValueError("Combined report failed the final context check. Review the source filings.")
    board.add_entry(Entry(id="report", type="analysis", content=draft,
                          created_by=WorkerRecord("synthesis", "Verified report", 4),
                          supports_entries=["checked-"+r["id"] for r in rows]))
    return dict(mode="research", issuer={"cik": cik, "name": name}, years=years, metrics=metrics,
                workers=workers, rows=rows, draft=draft, gaps=gaps, snapshot=SNAPSHOT_RANGE,
                trends=[e.content for e in board.entries if e.type == "calculation"],
                state={"task_instruction": board.task_instruction, "iteration": board.iteration,
                       "writer": getattr(caller, "model", "template" if caller is None else "custom"),
                       "entries": [e.to_dict() for e in board.entries],
                       "signals": [s.to_dict() for s in board.signals], "tokens": board.total_tokens_used},
                ms=round((perf_counter()-start)*1000))
