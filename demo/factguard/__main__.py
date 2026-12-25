"""Run locally with python -m demo.factguard [--evaluate]."""
import argparse
from dataclasses import asdict
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
import json
from pathlib import Path
from time import perf_counter

from src.swarm.factguard import FactGuard
from src.swarm.verification import _dollar_present_in_text
from .filings import check_filing, search_issuers
from .research import research, configured_writer

HERE = Path(__file__).resolve().parent
SNAPSHOT = (HERE.parents[1] / "examples/datadog-strategic-analysis/swarm"
            / "blackboard_iter_12_supervisor_approved_0.json")


def load_sources():
    entries = json.loads(SNAPSHOT.read_text(encoding="utf-8"))["entries"]
    selected = {e["id"]: e for e in entries if e["id"] in {"e737", "e1494", "e1493"}}
    return [{"entry": key, "document": selected[key]["source"]["document"],
             "text": selected[key]["content"]} for key in ("e737", "e1494", "e1493")]


SOURCES = load_sources()
REFERENCE = "\n".join(s["text"] for s in SOURCES)
CLEAN = ("Datadog FY2023 revenue was $2,128,359,000.\n"
         "Datadog FY2024 revenue was $2,684,275,000.\n"
         "Datadog FY2025 revenue was $3,427,158,000.")
SWAP = CLEAN.replace("2023", "TEMP").replace("2024", "2023").replace("TEMP", "2024")
SCENARIOS = {
    "Swapped years": SWAP,
    "Wrong metric": CLEAN.replace("revenue", "costs", 1),
    "Wrong company": CLEAN.replace("Datadog", "Acme", 1),
    "Missing figure": CLEAN.rsplit("\n", 1)[0],
    "Correct draft": CLEAN,
}


def report_sample(name, inputs, historical, url, pages):
    """The original exports remain immutable. Recompute current verdicts on demand."""
    data = json.loads((HERE / inputs).read_text(encoding="utf-8"))
    previous = json.loads((HERE / historical).read_text(encoding="utf-8"))["findings"]
    sources = [
        {"entry": name, "document": f"p. {page}", "url": url, "text": text}
        for page, text in zip(pages, data["reference"].splitlines(), strict=True)
    ]
    return {
        "reference": data["reference"], "draft": data["draft"],
        "previous": [row["reason"] for row in previous], "sources": sources,
    }


REPORTS = {
    "Datadog · IRYS Quick": report_sample(
        "Datadog FY2024", "irys-datadog-exact-baseline.json", "irys-datadog-exact-after.json",
        "https://investors.datadoghq.com/node/14431/pdf", [4, 4, 4, 4, 7, 7, 6, 6, 8, 8],
    ),
    "Microsoft · IRYS Quick": report_sample(
        "Microsoft FY2024", "irys-microsoft-fy2024-pre-alias.json", "irys-microsoft-fy2024-after.json",
        "https://www.microsoft.com/investor/reports/ar24/index.html", [43] * 6 + [46] * 2,
    ),
}


def review(reference, draft):
    lines = [line for line in reference.splitlines() if line.strip()]
    if not 1 <= len(lines) <= 50:
        raise ValueError("Supply between 1 and 50 reference lines.")
    if len(reference) > 16000 or len(draft) > 32000:
        raise ValueError("Shorten the draft or reference.")
    start = perf_counter()
    guard = FactGuard(draft)
    findings = []
    lookup = {s["text"]: s for s in SOURCES}
    previous = None
    for report in REPORTS.values():
        lookup.update({s["text"]: s for s in report["sources"]})
        if (reference, draft) == (report["reference"], report["draft"]):
            previous = report["previous"]
    lower = draft.lower()
    for line in lines:
        checks = guard.check(line)
        if len(checks) != 1:
            raise ValueError("Use one dollar claim per reference line.")
        finding = checks[0]
        row = asdict(finding)
        if finding.evidence:
            row["evidence"]["display_amount"] = f"{finding.evidence.amount:,f}"
        row["source"] = lookup.get(line.strip())
        # Illustrate the earlier whole-dollar presence test on this same draft.
        row["present"] = _dollar_present_in_text(int(finding.expected.amount), lower)
        findings.append(row)
    return {"findings": findings, "ms": round((perf_counter() - start) * 1000, 2),
            "previous": previous}


def replay():
    passed = True
    for name, data in REPORTS.items():
        report = review(data["reference"], data["draft"])
        total = len(report["findings"])
        before = report["previous"].count("matched")
        now = sum(row["reason"] == "matched" for row in report["findings"])
        print(f"{name}: {before}/{total} matched previously, {now}/{total} matched now")
        passed &= now == total
    return passed


def evaluate():
    """Paired, labeled smoke cases. Each set contains three claims."""
    cases = [
        (SWAP, "001"), (SCENARIOS["Wrong metric"], "011"),
        (SCENARIOS["Wrong company"], "011"), (SCENARIOS["Missing figure"], "110"),
        (CLEAN, "111"), ("\n".join(reversed(CLEAN.splitlines())), "111"),
        (CLEAN.replace("FY2023", "FY2022"), "011"),
        (CLEAN.replace("was", "was not", 1), "011"),
        (CLEAN.replace("$2,128,359,000", "$2.128359B"), "111"),
        (CLEAN.replace("$2,128,359,000", "$2,128,359,001"), "011"),
        (CLEAN.replace("revenue", "deferred revenue", 1), "011"),
        (CLEAN + "\nDatadog FY2023 revenue was $9M.", "011"),
    ]
    rows = []
    for draft, expected in cases:
        report = review(REFERENCE, draft)
        for item, label in zip(report["findings"], expected, strict=True):
            rows.append((label == "1", item["present"], item["reason"] == "matched"))
    for i, name in enumerate(("Amount only", "FactGuard"), start=1):
        bad = [r for r in rows if not r[0]]
        good = [r for r in rows if r[0]]
        print(f"{name}: {sum(not r[i] for r in bad)}/{len(bad)} discrepancies flagged, "
              f"{sum(not r[i] for r in good)}/{len(good)} valid claims flagged")
    return all(label == result for label, _, result in rows)


class Handler(BaseHTTPRequestHandler):
    review_path = "/review"

    def reply(self, data, status=200, mime="application/json"):
        body = data if isinstance(data, bytes) else json.dumps(data, default=str).encode()
        self.send_response(status)
        self.send_header("Content-Type", mime + "; charset=utf-8")
        self.send_header("Content-Length", str(len(body)))
        self.send_header("Cache-Control", "no-store")
        self.send_header("X-Content-Type-Options", "nosniff")
        self.end_headers()
        self.wfile.write(body)

    def do_GET(self):
        if self.path == "/":
            self.reply((HERE / "index.html").read_bytes(), mime="text/html")
        elif self.path == "/samples":
            self.reply({"reference": REFERENCE, "scenarios": SCENARIOS, "reports": REPORTS})
        else:
            self.send_error(404)

    def do_POST(self):
        if self.path.partition("?")[0] != self.review_path:
            return self.send_error(404)
        if self.headers.get_content_type() != "application/json":
            return self.reply({"error": "Expected application/json."}, 415)
        try:
            size = int(self.headers.get("Content-Length", "0"))
            if not 0 < size <= 64_000:
                return self.reply({"error": "Supply between 1 and 64,000 bytes."}, 413)
            data = json.loads(self.rfile.read(size))
            if isinstance(data, dict) and data.get("mode") == "research":
                return self.reply(research(data.get("question"), configured_writer()))
            if isinstance(data, dict) and data.get("mode") == "filings":
                return self.reply(check_filing(data.get("draft"), data.get("issuer", ""),
                                                data.get("period", "")))
            if isinstance(data, dict) and data.get("mode") == "issuers":
                term = data.get("query")
                if not isinstance(term, str) or not 2 <= len(term.strip()) <= 80:
                    raise ValueError("Enter 2–80 characters to find an issuer.")
                return self.reply({"issuers": search_issuers(term)})
            if not isinstance(data, dict) or not all(
                isinstance(data.get(k), str) for k in ("reference", "draft")
            ):
                raise ValueError("Expected reference and draft text.")
            self.reply(review(data["reference"], data["draft"]))
        except (ValueError, RecursionError, ArithmeticError) as exc:
            self.reply({"error": str(exc)}, 400)


if __name__ == "__main__":
    parser = argparse.ArgumentParser()
    parser.add_argument("--port", type=int, default=8765)
    parser.add_argument("--evaluate", action="store_true")
    parser.add_argument("--replay", action="store_true", help="Recheck the two saved IRYS reports")
    args = parser.parse_args()
    if args.evaluate:
        raise SystemExit(0 if evaluate() else 1)
    if args.replay:
        raise SystemExit(0 if replay() else 1)
    if configured_writer():
        print("Local research writer enabled. Only use this server on a trusted device.", flush=True)
    with ThreadingHTTPServer(("127.0.0.1", args.port), Handler) as server:
        print(f"FactGuard: http://127.0.0.1:{server.server_port}", flush=True)
        try:
            server.serve_forever()
        except KeyboardInterrupt:
            pass
