# FactGuard for Irys Stateful Swarms

## Challenge 02 · Build & Contribute

Use the [Challenge 02 participant form](https://hack2skill.com/event/irys_hackathon/dashboard/submissions/6b17c4edf754aeba18a74bf1). The signed-in form lists a closing time of **1 January 2027, 11:59 PM IST**. Check the portal again before submitting. The [event page](https://hack2skill.com/event/irys_hackathon) describes the judging criteria and initiative terms.

## Form copy

### Application name

FactGuard for Irys Stateful Swarms

### Product sense · what I built and for whom

FactGuard helps financial analysts catch wrong figures and swapped reporting years in AI-generated drafts. An analyst can ask about a company or open a draft, then inspect each supported dollar figure alongside the filing and financial statement tag it came from.

### What did you build on?

Built on Stateful Swarms

### Public GitHub repository

https://github.com/vvtrip/irys-stateful-swarms

### Public social video URL

Pending. Paste the signed-out YouTube or LinkedIn post URL once the walkthrough is published.

### Live deployment

https://irys-factguard-vvtrip.vercel.app/#research

### Go-to-market · what I want people to know

Try changing Tesla’s FY2024 net income to $9 billion. FactGuard shows the $1.909 billion difference, links to the filing and lets you export the evidence. My first users are analysts and finance students who want to challenge an AI draft before sharing it. I’ll invite them to try the public examples and share reproducible failures through GitHub issues using public figures.

### Elevator pitch

An AI report can quote every number correctly and still reverse a growth trend by swapping two years. FactGuard connects each dollar claim to a company, metric, fiscal period and filing, so reviewers can go straight to the discrepancy. Teams can run it locally with AI writers and inspect the evidence behind every released figure.

## Evidence for judges

- The [research coordinator](research.py) uses Irys blackboard entries, signals, model dispatch and verification. The [synthesis check](../../src/swarm/verification.py) also protects required financial claims in the upstream pipeline. The hosted app uses templates. The optional local AI path dispatches one model call per available metric.
- The [evaluation guide](README.md) covers the snapshot, original sources, evaluation commands and limitations. The supplied-reference check matched 18 of 18 known figures across two saved IRYS reports. Direct filing retrieval matched eight of eight Microsoft figures and three of ten Datadog figures. The remaining seven require review. These are development examples.
- The hosted app is a constrained US reporting prototype. It uses a fixed snapshot, can miss unfamiliar wording and cannot explain the causes of a trend. Check original filings and amendments.

## Submission checklist

- Register individually. Select Challenge 02 and **Built on Stateful Swarms**. The participant instructions make Irys Web and the long-context API optional. Check your account eligibility, marketing consent and rights to all contributed materials before submitting. Preserve the [MIT notice](../../LICENSE) and upstream attribution. The initiative terms include a six-month right of first refusal for exclusive licensing. Confirm any questions about third-party rights with the organiser.
- Open the repository, README, licence, demo and eventual video in a browser signed out of all accounts. Use the public branch containing the tested build. Keep public examples free of secrets and personal records.
- Record a working walkthrough of **at most three minutes**. Use YouTube or LinkedIn. The recording should show the version judges can access and identify any local AI run. The earlier draft video predates question-driven research.
- Confirm the final post plays publicly and paste the post link. The hosted link goes in its own field. Review all answers and keep a submission receipt. Product sense, engineering quality and go-to-market carry equal weight. Record actual engagement only.

## Proposed walkthrough after release checks

1. **0–35 s** — Ask the Tesla question. Show the issuer, fiscal years and filing links. Explain the snapshot and the mode displayed on screen.
2. **35–70 s** — Open the blackboard. Trace a worker observation to its verified entry. Show model usage on a locally configured run.
3. **70–105 s** — Send the report to the editor. Change FY2024 net income to $9 billion and follow the discrepancy to the original filing.
4. **105–130 s** — Correct the amount. Show the missing-filing case and export JSON.
5. **130–150 s** — Show the public demo, open-source code and licence. Invite viewers to reproduce one check with their own public example.
