# FactGuard for Irys Stateful Swarms

## Challenge 02 · Build & Contribute

**Built on Stateful Swarms**

[Interactive demo](https://irys-factguard-vvtrip.vercel.app/) · [Public repository](https://github.com/vvtrip/irys-stateful-swarms)

### What I built and who it helps

FactGuard helps analysts check financial drafts before they share them. It compares each required dollar figure with the company, metric and reporting period attached to it, so a revenue figure copied into the wrong year gets a second look.

### What makes it useful

A report can include every correct number and still reverse a company's growth. In the demo, a simple amount search finds all three revenue figures, while FactGuard points to two swapped years. Reviewers can inspect the draft lines, follow the evidence and export their findings.

### Elevator pitch

Financial analysts need to know whether an AI report preserved the meaning of each figure. FactGuard adds a local check to the Stateful Swarms writing process and sends uncertain claims to its existing reviewer. The same check runs interactively in a browser without a model key.

### Evidence for the walkthrough

- Two saved IRYS Quick reports contained 18 correct reference figures from Datadog and Microsoft. Earlier checks matched four. With support for shared units and comparative sentences, the current version matches all 18 on these development examples.
- In 14 deliberately edited copies of those reports, each changed claim triggered review. The errors were introduced for testing.
- The separate Microsoft contrast test accepted 16 valid variants and sent 40 altered variants for review. A review flag signals uncertainty or a discrepancy. It does not establish that a report is false.

The [evaluation guide](README.md) links the original statements, input drafts, previous results and reproduction commands. The full Swarms pipeline can call a model for unresolved items. The demo checks supplied claims and does not extract source facts or validate citations automatically.

## Walkthrough plan · approximately two minutes

1. **0–25 seconds** — Open **Swapped years**. Point out that the numbers are present but the apparent revenue trend is reversed.
2. **25–50 seconds** — Correct the two years and run the check again. Show the change from one match to three.
3. **50–85 seconds** — Load **Datadog · IRYS Quick**. Trace the heading, units and quarter to the linked earnings release.
4. **85–110 seconds** — Load **Microsoft · IRYS Quick**. Change 211,915 to 211,916 in the draft. Rerun and show the flagged line.
5. **110–120 seconds** — Export the JSON, show the test commands and invite reviewers to try their own claims.

## Publication checklist

- Publish the reviewed code with README and licence, then verify the public GitHub repository or PR link while signed out.
- Provide a public YouTube or LinkedIn walkthrough of at most three minutes. Show only public examples and keep account details out of the recording.
- Enter the repository and video links in the Challenge 02 form. Add a hosted demo URL only if publicly accessible. The local loopback URL works on the developer's computer only.
