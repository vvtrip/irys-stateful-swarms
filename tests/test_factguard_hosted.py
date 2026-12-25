"""Exercise the exact Vercel bundle with no workspace imports or dependencies."""
import subprocess
import sys

from demo.factguard.package_vercel import package


def test_packaged_verifier(tmp_path):
    output = tmp_path / "app"
    package(output)
    page = (output / "public/index.html").read_text(encoding="utf-8")
    assert "Runs locally" not in page and "Use public data only" in page
    assert "Local comparison" not in page and "Server comparison" in page
    assert "Extra statements in the draft can go unchecked" in page
    assert "/api/review" in page and "/samples.json" in page
    assert {file.name for file in (output / "public").iterdir()} == {"index.html", "samples.json"}
    subprocess.run([sys.executable, "-I", "-S", "-B", "-c", """
import json, http.client, sys, threading
from pathlib import Path
from http.server import ThreadingHTTPServer
sys.path.insert(0, str(Path.cwd()))
from api.review import handler
data = json.loads(Path("public/samples.json").read_text())
with ThreadingHTTPServer(("127.0.0.1", 0), handler) as server:
    threading.Thread(target=server.serve_forever, daemon=True).start()
    def request(data, status=200):
        with_conn = http.client.HTTPConnection("127.0.0.1", server.server_port, timeout=5)
        body = json.dumps(data)
        with_conn.request("POST", "/api/review", body, {"Content-Type": "application/json"})
        response = with_conn.getresponse()
        assert response.status == status
        assert response.getheader("Cache-Control") == "no-store"
        payload = json.loads(response.read())
        with_conn.close()
        return payload
    def check(reference, draft, status=200):
        payload = request({"reference": reference, "draft": draft}, status)
        return [f["reason"] for f in payload.get("findings", [])]
    report = request({"mode":"research","question":"Analyse Tesla over the last three years"})
    assert len(report["rows"]) == 9 and report["state"]["iteration"] == 4
    request({"mode":"research","question":"Compare Tesla and Apple"},400)
    company = request({"mode":"issuers","query":"MSFT"})["issuers"][0]
    assert company["cik"] == "789019"
    result = request({"mode":"filings","issuer":company["cik"],"period":"2024FY",
                      "draft":"Revenue was $245.122 billion. Net income was $99 million."})
    assert [f["reason"] for f in result["findings"]] == ["matched","amount"]
    assert result["findings"][1]["source"]["amount"] == "88136000000"
    request({"mode":"issuers","query":[]},400)
    request({"mode":"filings","draft":[]},400)
    for name, draft in data["scenarios"].items():
        actual = check(data["reference"], draft)
        assert actual.count("matched") == {"Swapped years": 1, "Correct draft": 3}.get(name, 2)
    for name, report in data["reports"].items():
        n = 10 if name.startswith("Datadog") else 8
        assert check(report["reference"], report["draft"]) == ["matched"] * n
        if n == 8:
            altered = report["draft"].replace("211,915", "211,916", 1)
            assert check(report["reference"], altered) == ["matched", "amount"] + ["matched"] * 6
    check("no amount", "", 400)
    check(["bad type"], "", 400)
    check("Acme revenue $1M", "x" * 32001, 400)
    check("Acme revenue $1M", "x" * 64000, 413)
    server.shutdown()
"""], cwd=output, check=True, timeout=20)
