"""Build a small, standalone deployment from the same code as the local demo."""
import json
from pathlib import Path
from shutil import copyfile

from .__main__ import HERE, REFERENCE, REPORTS, SCENARIOS, SNAPSHOT, SOURCES

ROOT = HERE.parents[1]


def package(output: Path):
    # Always start with an empty directory so stray local files cannot be uploaded.
    output.mkdir(parents=True, exist_ok=False)
    for folder in ("public", "api", "demo/factguard", "src/swarm"):
        (output / folder).mkdir(parents=True)
    for name in ("demo", "demo/factguard", "src", "src/swarm"):
        (output / name / "__init__.py").touch()
    for name in ("LICENSE", "src/swarm/factguard.py", "src/swarm/verification.py",
                 "src/swarm/blackboard.py", "src/swarm/worker_dispatch.py",
                 "src/swarm/models.py", "src/swarm/section_index.py", "demo/factguard/research.py",
                 "demo/factguard/filings.py", "demo/factguard/filings.json.gz",
                 "demo/factguard/__main__.py", "demo/factguard/irys-datadog-exact-baseline.json",
                 "demo/factguard/irys-datadog-exact-after.json",
                 "demo/factguard/irys-microsoft-fy2024-pre-alias.json",
                 "demo/factguard/irys-microsoft-fy2024-after.json"):
        copyfile(ROOT / name, output / name)
    snapshot = output / SNAPSHOT.relative_to(ROOT)
    snapshot.parent.mkdir(parents=True)
    entries = [{"id": s["entry"], "source": {"document": s["document"]}, "content": s["text"]}
               for s in SOURCES]
    snapshot.write_text(json.dumps({"entries": entries}), encoding="utf-8")
    samples = {"reference": REFERENCE, "scenarios": SCENARIOS, "reports": REPORTS}
    (output / "public/samples.json").write_text(json.dumps(samples), encoding="utf-8")

    html = (HERE / "index.html").read_text(encoding="utf-8")
    for original, replacement in (
        (".brand small,.head,.actions>.muted{display:none}", ".brand small,.head{display:none}"),
        ('fetch("/samples")', 'fetch("/samples.json")'),
        ('fetch("/review",', 'fetch("/api/review",'),
        ("Local comparison", "Server comparison"),
        ("Checks coverage of supplied claims. A match does not verify the underlying filing.",
         "Only listed source claims are checked. Extra statements in the draft can go unchecked."),
        ("Runs locally · No model calls",
         'Use public data only. The demo server processes your inputs. No model calls. '
         '<a class="scope" href="https://github.com/vvtrip/irys-stateful-swarms" '
         'target="_blank" rel="noopener noreferrer">GitHub ↗</a>'),
        ("Start the local demo with python -m demo.factguard and open its URL.",
         "Could not load examples. Refresh this page to try again."),
    ):
        if html.count(original) != 1:
            raise ValueError(f"Update the hosted template for {original}")
        html = html.replace(original, replacement)
    (output / "public/index.html").write_text(html, encoding="utf-8")
    copyfile(HERE / "vercel_handler.py", output / "api/review.py")
    (output / ".python-version").write_text("3.12\n", encoding="utf-8")
    config = {
        "framework": None,
        "outputDirectory": "public",
        "functions": {"api/review.py": {"includeFiles": "{src,demo,examples}/**/*",
                                          "maxDuration": 10}},
        "headers": [{"source": "/(.*)", "headers": [
            {"key": "X-Content-Type-Options", "value": "nosniff"},
            {"key": "Referrer-Policy", "value": "no-referrer"},
            {"key": "Content-Security-Policy", "value":
             "default-src 'self'; script-src 'self' 'unsafe-inline'; style-src 'self' 'unsafe-inline'; "
             "object-src 'none'; base-uri 'none'; frame-ancestors 'none'; form-action 'self'"},
        ]}],
    }
    (output / "vercel.json").write_text(json.dumps(config, indent=2), encoding="utf-8")


if __name__ == "__main__":
    import argparse
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("output", type=Path, help="New directory for the deployment")
    package(parser.parse_args().output)
