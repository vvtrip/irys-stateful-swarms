# FactGuard for Irys Stateful Swarms

## Challenge 02 · Build & Contribute

**Built on Stateful Swarms**

[Interactive demo](https://irys-factguard-vvtrip.vercel.app/) · [Public repository](https://github.com/vvtrip/irys-stateful-swarms)

### What I built and who it helps

FactGuard helps analysts check financial drafts before they share them. Open a text or Markdown draft and FactGuard looks up supported dollar claims in a snapshot of 79,327 SEC filings. Each finding shows the original draft line and, when available, the filed value, filing link and financial statement tag. The analyst can supply missing context or review unsupported claims.

### What makes it useful

An invented figure can slip past a checklist if nobody puts it on the list. In the opening example, FactGuard finds a deliberately wrong net income claim while accepting an exact revenue figure and identifying a rounded one. For a known list of required facts, the separate reference mode also catches swapped years and omissions.

### Elevator pitch

FactGuard adds a local dollar check to Stateful Swarms and sends uncertain required claims to the existing reviewer. The interactive demo reuses that parser to search public financial statements without a model key. Analysts can inspect discrepancies and export the evidence.

### Evidence for the walkthrough

- Filing search independently matched all eight Microsoft figures and three of ten Datadog figures in the two saved IRYS Quick reports. The other seven need review. The snapshot covers select consolidated USD measures, with no separate Q4, free cash flow or non-GAAP results.
- With supplied references, earlier checks matched four of the 18 correct figures. With support for shared units and comparative sentences, reference mode matches all 18 on these development examples.
- In 14 deliberately edited copies of those reports, each changed claim triggered review. The errors were introduced for testing.
- The separate Microsoft contrast test accepted 16 valid variants and sent 40 altered variants for review. A review flag signals uncertainty or a discrepancy. It does not establish that a report is false.

The [evaluation guide](README.md) links the original statements, input drafts, previous results and reproduction commands. The full Swarms pipeline can call a model for unresolved items. The demo searches a fixed filing snapshot through Q3 2026. Narrative accuracy and citation validity still require human review.

## Walkthrough plan · approximately two minutes

1. **0–25 seconds** — Open **Microsoft & Apple**. Show the draft, exact match, rounding and deliberately wrong net income.
2. **25–50 seconds** — Follow the SEC link and correct the invented $99 million to $88.136 billion. Check again.
3. **50–75 seconds** — Start a new draft with “Revenue was $97,690 million.” Show the missing context prompt, select Tesla and FY 2024, then check again.
4. **75–105 seconds** — Show **Swapped years** and explain the required-claim check in Swarms. Load **Microsoft · IRYS Quick** and switch to **Search SEC filings** to repeat the check independently.
5. **105–120 seconds** — Export JSON, point out coverage limits and show the test commands.

## Publication checklist

- Publish the reviewed code with README and licence, then verify the public GitHub repository or PR link while signed out.
- Provide a public YouTube or LinkedIn walkthrough of at most three minutes. Show only public examples and keep account details out of the recording.
- Enter the repository and video links in the Challenge 02 form. Add a hosted demo URL only if publicly accessible. The local loopback URL works on the developer's computer only.
