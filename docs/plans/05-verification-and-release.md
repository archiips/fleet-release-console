# Phase 5 — Verification and release

[Implementation plan](README.md) · [Phase 4](04-fleet-messaging.md)

**Goal**

Make the release reproducible from a clean checkout and publish evidence for the complete workflow.

## To do

- [ ] **Add CI lanes.** Use GitHub Actions for Python contract and scenario checks, portable C++ tests, frontend build, and browser journeys. Use a local or fake model adapter in always-on CI. Add Wokwi CI as a separate bounded firmware smoke lane when the quota and environment allow it. Keep physical and live-model evidence tracked separately. [Playwright in CI](https://playwright.dev/docs/ci)
- [x] **Rehearse a clean checkout.** Follow the README from a fresh directory with a new database. Verify startup, a full simulator rollout, and shutdown. Include a simple reset procedure and links to hardware setup and the optional integration paths.
- [ ] **Run the final operator journeys.** Rehearse healthy promotion, measured regression, unavailable AI, approved rollback, measured recovery, and successful corrected release. Verify the visible timeline and underlying events for each. Check keyboard navigation and reachability of primary controls at the documented demo viewport.
- [ ] **Write the benchmark and model evaluation report.** Include hardware, workload, policy parameters, raw count summaries, run provenance, model settings, and reproducible commands. Distinguish physical measurements from simulation. Record incomplete runs, limitations, and ambiguous causes.
- [ ] **Capture the demo.** Record real operator actions and their outcomes. Show which devices are physical, open an evidence link, and demonstrate acknowledgment plus recovery. Verify the recording against actual behavior and review tracked content before publication.
- [ ] **Close verification.** Run final checks from the exact candidate revision. Record results and remaining limitations. Confirm setup links and screenshots are current and sample logs contain synthetic or public data only.

## Gate

- [ ] Required CI lanes are green on the candidate revision.
- [x] A clean-checkout run reproduces the documented simulator journey without boards, Wokwi, or Ollama.
- [ ] Physical-board, local-model and mixed-fleet evidence are recorded with their environments and exact revision.
- [ ] The README points to runnable instructions, benchmark results, model evaluation, and the demo.

**Evidence**

### Board-free pull request checkpoint

The [benchmark guide](../host-benchmark.md#pull-request-verification) documents
the GitHub Actions job, local reproduction, and downloadable evidence. The
scripted C++ run checks healthy promotion, a burst regression, an inconclusive
shared stall, and recovery. Separate wall-clock runs retain diagnostic timing.
The same workflow runs the backend, MQTT, and browser suites.

A local negative control forced the candidate to use the old batch behavior.
The decision check exited with an error for the missing pause and kept the
report and traces. The hosted job and physical Phase 2 gate are tracked
separately. The Wokwi lane remains open.

### Clean-checkout rehearsal

December 6, 2026. Fresh clone of `5c49351`, macOS, Python 3.13.13,
Node.js 22.20.0, WebKit. Installed dependencies with
`cd backend && uv sync --locked` and `npm --prefix web ci` from the root.
Started the documented Uvicorn and Vite processes. The browser confirmed the
regression pause, incident timeline, new recovery measurement after approval,
and healthy promotion to the remaining target. Restarting with
`FLEET_DB=fresh-demo.sqlite3` started with no active rollout and preserved
the prior database byte for byte. Both servers shut down. No board, emulator,
broker, or model was needed for the rehearsal.
