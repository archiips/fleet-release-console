# Phase 5 — Verification and release

[Implementation plan](README.md) · [Phase 4](04-fleet-messaging.md)

**Goal**

Make the release reproducible from a clean checkout and publish evidence for the complete workflow.

## To do

- [ ] **Add CI lanes.** Use GitHub Actions for Python contract and scenario checks, portable C++ tests, frontend build, and browser journeys. Use a local or fake model adapter in always-on CI. Add Wokwi CI as a separate bounded firmware smoke lane when the quota and environment allow it. Keep physical and live-model evidence tracked separately. [Playwright in CI](https://playwright.dev/docs/ci)
- [ ] **Rehearse a clean checkout.** Follow the README from a fresh directory with a new database. Verify startup, a full simulator rollout, and shutdown. Include a simple reset procedure and links to hardware setup and the optional integration paths.
- [ ] **Run the final operator journeys.** Rehearse healthy promotion, measured regression, unavailable AI, approved rollback, measured recovery, and successful corrected release. Verify the visible timeline and underlying events for each. Check keyboard navigation and reachability of primary controls at the documented demo viewport.
- [ ] **Write the benchmark and model evaluation report.** Include hardware, workload, policy parameters, raw count summaries, run provenance, model settings, and reproducible commands. Distinguish physical measurements from simulation. Record incomplete runs, limitations, and ambiguous causes.
- [ ] **Capture the demo.** Record real operator actions and their outcomes. Show which devices are physical, open an evidence link, and demonstrate acknowledgment plus recovery. Verify the recording against actual behavior and review tracked content before publication.
- [ ] **Close verification.** Run final checks from the exact candidate revision. Record results and remaining limitations. Confirm setup links and screenshots are current and sample logs contain synthetic or public data only.

## Gate

- [ ] Required CI lanes are green on the candidate revision.
- [ ] A second clean-checkout run reproduces the documented simulator journey without boards, Wokwi, or Ollama.
- [ ] Physical-board, local-model and mixed-fleet evidence are recorded with their environments and exact revision.
- [ ] The README points to runnable instructions, benchmark results, model evaluation, and the demo.

**Evidence**

Pending implementation.
