# payment-service — agentic delivery reference (retail-banking slice)

A **runnable reference build** behind the Agent is AI "From PRD to Production" workflow.
It proves the core slice — **ticket → code → tests → PR → CI security gates** — in a
simulated retail-banking environment. Real GitHub, real GitHub Actions, real tests.
The bank systems are mocked to reproduce the *constraints* (not real bank tech).

## The worked ticket
**PAY-4821 — Add retry logic to failed outbound payment instructions**
(see `docs/PAY-4821.md`). Retry with idempotency, no double payment, no retry on
permanent failures, PCI-safe logs.

## What's real vs mocked
| Real | Mocked (constraints only) |
|------|---------------------------|
| GitHub repo + pull requests | Core ledger (DB2 mainframe, brokered access) |
| GitHub Actions CI/CD | Fraud API (OAuth-gated) |
| pytest acceptance tests | Clearing gateway (injects transient failures) |
| bandit SAST, secret & PAN scans | Secrets vault (no hard-coded creds) |
| CODEOWNERS review gate | PCI boundary (guard blocks PAN in logs) |

## The point it proves
The agent's code is the easy part. What makes it *safe to merge* is the layer around it:
idempotency so a payment never fires twice, secrets from a vault, a PCI guard, and CI
gates that fail the build on a hard-coded secret, a card number, or a broken test —
**before a human ever reviews it. No self-merge; a domain owner must approve.**

## Run it
```bash
python -m pytest tests/ -v      # all acceptance criteria
bandit -r src/ -ll              # SAST
```

## How to demo the full slice
1. Push to GitHub. 2. Open a PR — CI runs the gates automatically.
3. Show a "bad" change (hard-code a secret / add a PAN / break idempotency) →
   watch the gate fail the PR. 4. Fix → green → CODEOWNERS approve → merge.

That is the controlled handoff from the infographic, running for real.

