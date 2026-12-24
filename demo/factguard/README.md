# FactGuard demo

Use this local tool to compare a financial draft with the facts it should preserve. The demo reads entries **e737**, **e1494** and **e1493** from the [Datadog blackboard snapshot](../../examples/datadog-strategic-analysis/swarm/blackboard_iter_12_supervisor_approved_0.json). Each entry includes a source filename. The five controlled examples use synthetic drafts. The two saved examples contain IRYS Quick responses to requests about public financial documents.

## Run

From the repository root, use Python 3.12 or 3.13. The demo needs no provider credentials, browser extensions or model calls.

```sh
python -m demo.factguard
```

Open [127.0.0.1:8765](http://127.0.0.1:8765/). To change ports, add `--port 8766`. Stop the server with Ctrl+C. The server listens only on loopback and processes drafts in memory. Exported JSON contains the text of both inputs.

## Deploy the demo to Vercel

Build a new directory from the repository root with Python 3.12 or 3.13. The packager copies only the demo, the two verifier modules, the MIT licence and the public sample data needed for the seven examples. It refuses to reuse a directory so local files cannot enter a fresh upload.

```sh
python -m demo.factguard.package_vercel results/deploy/irys-factguard-vvtrip
cd results/deploy/irys-factguard-vvtrip
npx vercel deploy --prod
```

Sign in to the intended Vercel account and select a new project on the first deployment. Use the generated directory as the project root. For an update, build into a fresh directory and select the existing project. The static page and examples live under `public/`. The Python function serves `POST /api/review` without any provider credentials. **Use only public data on the hosted demo.** Both text fields travel to Vercel when you check a draft. For private drafts, run the local demo above.

Before sharing the production link, open it signed out. Check that **Swapped years** yields one context match out of three and **Microsoft · IRYS Quick** yields eight out of eight. Change `211,915` to `211,916` in the Microsoft draft and check for one amount mismatch.

## Walkthrough

1. Open **Swapped years**. Both early revenue figures appear in the report, but the report implies a decline between FY2023 and FY2024. Compare the **3/3** amount matches with the **1/3** context matches.
2. Follow the highlighted years to the original source entries and the line numbers in the draft. Change FY2024 on line one to FY2023 and FY2023 on line two to FY2024. Select **Check draft**. All three should match.
3. Replace one instance of “revenue” with “costs” and rerun the check. The amount remains unchanged. The verdict identifies the metric mismatch.
4. Select **Datadog · IRYS Quick** to see how the company name in the heading and the unit declaration give meaning to the two amounts in each row. Check the linked source and the displayed line numbers.
5. Select **Microsoft · IRYS Quick**. Change `211,915` in the draft to `211,916` and rerun. Seven of eight amounts should still match their context. The historical comparison disappears when you edit the inputs.
6. Select **Export JSON** to save the evidence and verdicts. Editing either input invalidates the previous results. New source claims receive no snapshot attribution unless they exactly reproduce an embedded source line.

For your own example, enter one explicit dollar claim per reference line, up to 50 lines. Use short sentences with a company, year, metric and amount. The draft can contain additional text. The request size limit is 64,000 bytes.

## How the check works

[FactGuard](../../src/swarm/factguard.py) parses draft clauses once, indexes exact decimal amounts and checks company hints, recognized metrics, years and quarters. It accepts equivalent units such as $5M and $5,000,000. When two different amounts share the same recognized context it flags a conflict. It excludes headings and short numbered outline entries as direct evidence. A recognized heading can supply context for the rows below it.

[Swarm verification](../../src/swarm/verification.py) uses this check for required dollar figures and retains its other checks for exact dates, percentages, section references and durations. A mismatch or an ambiguous clause goes to the existing [model review step](../../src/swarm/synthesis.py). That step can use tokens, and its decision can differ from the local check. The demo isolates the dollar check. For example, the full pipeline may separately require the exact date December 31, 2023 even when FY2023 matches.

## Reproduce the comparison

```sh
python -m demo.factguard --evaluate
python -m demo.factguard.microsoft_contrast
python -m demo.factguard --replay
python -m pytest tests/test_factguard.py tests/test_factguard_realworld.py tests/test_verifier_fixtures.py -q
```

The [evaluation](./__main__.py) runs 12 draft variants against the same three real entries. Cases include reordered sentences, equivalent units, wrong years, metric substitutions, a different company, negation, a missing value and conflicting evidence. The baseline runs the upstream whole-dollar presence check in isolation. The command exits unsuccessfully if a FactGuard verdict differs from its label.

| Check | Discrepancies flagged | Valid claims flagged |
| --- | ---: | ---: |
| Amount only | 2 / 10 | 0 / 26 |
| FactGuard | 10 / 10 | 0 / 26 |

These are development fixtures with repeated references. They measure a narrow regression, with no held-out accuracy or end-to-end model performance claim. To run the broader suite, install the dependencies in [pyproject.toml](../../pyproject.toml) in a virtual environment and run `python -m pytest tests`.

The [Microsoft contrast benchmark](microsoft_contrast.py) derives seven variants from each of eight statement cells. The whole-dollar baseline accepts 8 of 16 valid variants and flags 8 of 40 altered variants. FactGuard accepts all 16 valid variants and sends all 40 alterations for review, including eight ambiguous negations. The comparison counts any unresolved claim as flagged. The baseline also has trouble with comma-grouped million amounts, so its score reflects formatting as well as context.

## Saved IRYS reports

IRYS Quick summarized the attached public documents with instructions to separate reporting periods, preserve the figures and cite the tables. The replay runs entirely offline against those saved answers. The checks use manually prepared references. No live IRYS account, documents or external model are required for replay.

| Source | Earlier matches | Current matches | Main issue resolved |
| --- | ---: | ---: | --- |
| [Datadog Q4 and FY2024](https://investors.datadoghq.com/node/14431/pdf), pages 4, 6, 7 and 8 | 0/10 | 10/10 | The report states its units once and shares a metric across a quarter and a year. |
| [Microsoft FY2024 annual report](https://www.microsoft.com/investor/reports/ar24/index.html), income and cash flow statements | 4/8 | 8/8 | In a paired comparison, the second fiscal year shares a company and metric with the first. |

The Datadog [input](irys-datadog-exact-baseline.json) contains the unrounded reference values and original draft. The [earlier review](irys-datadog-exact-after.json) retrieved all ten amounts but marked each ambiguous. The [rounded run](irys-datadog-rounded-baseline.json) uses different references and is excluded. For Microsoft, the [input](irys-microsoft-fy2024-pre-alias.json) and [earlier review](irys-microsoft-fy2024-after.json) capture the original draft and the result after adding the cash flow alias. The historical reviews are the sources for the previous verdicts in the demo. The current verdicts are computed on demand.

The review count fell from 14 to zero across these two examples. All 18 selected figures agreed with the source cells. This measures coverage on two known formats. To check error detection separately, [regression tests](../../tests/test_factguard_realworld.py) change one detail in each of 14 copies and require the affected claim to be withheld. These examples informed the implementation. Independent reports, model costs and end-to-end swarm accuracy remain unevaluated.

### When context carries over

- A qualifying Markdown heading names a company, quarter and fiscal year. A separate unit declaration and consistent two-period bullet rows can share those labels. A new heading, intervening prose or inconsistent row breaks that inference. Unsupported declarations trigger review of bare amounts.
- A sentence may pair two explicit, different fiscal years. Only a second amount with no new subject or metric can inherit the first clause's labels. The JSON field `evidence.context_lines` identifies where those labels came from.
- The checker defers recognized non-USD currencies, per-share amounts, adjusted figures and ambiguous qualifiers. It distinguishes GAAP and non-GAAP operating income and recognizes “net cash from operations” as operating cash flow.

## Limits

The source facts must be trustworthy. Matching them does not validate a PDF or prove that a statement is true. The checker uses English patterns, a short financial vocabulary and a single-word subject hint. Similar company names, currency codes other than USD, rounded amounts, tables, multi-clause comparisons, aliases and implicit subjects can cause missed discrepancies or unnecessary review. It checks supplied claims only. A new claim outside that list can escape review.
