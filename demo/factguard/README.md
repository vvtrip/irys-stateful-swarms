# FactGuard demo

Use this local tool to compare a financial draft with the facts it should preserve. The demo reads entries **e737**, **e1494** and **e1493** from the [Datadog blackboard snapshot](../../examples/datadog-strategic-analysis/swarm/blackboard_iter_12_supervisor_approved_0.json). Each entry includes a source filename. The drafts are synthetic.

## Run

From the repository root, use Python 3.12 or 3.13. The demo needs no provider credentials, browser extensions or model calls.

```sh
python -m demo.factguard
```

Open [127.0.0.1:8765](http://127.0.0.1:8765/). To change ports, add `--port 8766`. Stop the server with Ctrl+C. The server listens only on loopback and processes drafts in memory. Exported JSON contains the text of both inputs.

## Walkthrough

1. Open **Swapped years**. Both early revenue figures appear in the report, but the report implies a decline between FY2023 and FY2024. Compare the **3/3** amount matches with the **1/3** context matches.
2. Follow the highlighted years to the original source entries and the line numbers in the draft. Change FY2024 on line one to FY2023 and FY2023 on line two to FY2024. Select **Check draft**. All three should match.
3. Replace one instance of “revenue” with “costs” and rerun the check. The amount remains unchanged. The verdict identifies the metric mismatch.
4. Select **Export JSON** to save the evidence and verdicts. Editing either input invalidates the previous results. New source claims receive no snapshot attribution unless they exactly reproduce an embedded source line.

For your own example, enter one explicit dollar claim per reference line, up to 50 lines. Use short sentences with a company, year, metric and amount. The draft can contain additional text. The request size limit is 64,000 bytes.

## How the check works

[FactGuard](../../src/swarm/factguard.py) parses draft clauses once, indexes exact decimal amounts and checks company hints, recognized metrics, years and quarters. It accepts equivalent units such as $5M and $5,000,000. When two different amounts share the same recognized context it flags a conflict. It skips Markdown headings and short numbered outline entries.

[Swarm verification](../../src/swarm/verification.py) uses this check for required dollar figures and retains its other checks for exact dates, percentages, section references and durations. A mismatch or an ambiguous clause goes to the existing [model review step](../../src/swarm/synthesis.py). That step can use tokens, and its decision can differ from the local check. The demo isolates the dollar check. For example, the full pipeline may separately require the exact date December 31, 2023 even when FY2023 matches.

## Reproduce the comparison

```sh
python -m demo.factguard --evaluate
python -m pytest tests/test_factguard.py tests/test_verifier_fixtures.py -q
```

The [evaluation](./__main__.py) runs 12 draft variants against the same three real entries. Cases include reordered sentences, equivalent units, wrong years, metric substitutions, a different company, negation, a missing value and conflicting evidence. The baseline runs the upstream whole-dollar presence check in isolation. The command exits unsuccessfully if a FactGuard verdict differs from its label.

| Check | Discrepancies flagged | Valid claims flagged |
| --- | ---: | ---: |
| Amount only | 2 / 10 | 0 / 26 |
| FactGuard | 10 / 10 | 0 / 26 |

These are development fixtures with repeated references. They measure a narrow regression, with no held-out accuracy or end-to-end model performance claim. To run the broader suite, install the dependencies in [pyproject.toml](../../pyproject.toml) in a virtual environment and run `python -m pytest tests`.

## Limits

The source facts must be trustworthy. Matching them does not validate a PDF or prove that a statement is true. The checker uses English patterns, a short financial vocabulary and a single-word subject hint. Similar company names, currency codes other than USD, rounded amounts, tables, multi-clause comparisons, aliases and implicit subjects can cause missed discrepancies or unnecessary review. It checks supplied claims only. A new claim outside that list can escape review.
