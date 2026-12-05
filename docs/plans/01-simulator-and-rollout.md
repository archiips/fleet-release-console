# Phase 1 — Simulator and rollout

[Implementation plan](README.md)

**Goal**

Deliver the first usable version. An operator starts a rollout in the browser. A virtual canary confirms its update and passes health checks before a second target receives the update. A third virtual device remains on the baseline.

## To do

- [x] **Bootstrap the project.** Set up `backend/pyproject.toml`, a React/TypeScript app in `web/`, Python and npm dependency locks, and a documented local launch command. Run a clean startup and health endpoint check.
- [x] **Create protocol fixtures.** Define configuration command, acknowledgment, heartbeat, and measurement envelopes in `protocol.py`. Accept correct envelopes and reject invalid versions, missing correlation IDs, malformed measurements, and inconsistent sample counts.
- [x] **Persist release state.** In `storage.py` and `rollouts.py`, record devices, prior versions, rollout policy, commands, events, and incident reasons. Test that duplicate events are harmless, stale acknowledgments cannot advance the rollout, and dispatch intent survives a restart.
- [x] **Implement the simulator.** Create three virtual devices with scripted application acknowledgments and measurements. Provide healthy, regression, and missing-ack scenarios with an injectable clock for deterministic timeout tests. Persist outcomes through the normal API and event path.
- [x] **Implement the promotion gate.** Hold every other target until the canary acknowledges and has fresh, matched measurements. Verify the baseline never receives the candidate. Exercise a reported slowdown, missing data, and unconfirmed application separately.
- [x] **Build the operator screen.** Show device type, requested and confirmed versions, current rollout status, pause reason, and raw evidence. Add Playwright journeys for successful promotion and a paused rollout. Inspect the initial layout and open release action at the documented viewport.

## Gate

- [x] `python -m pytest backend/tests -q` passes.
- [x] `npm --prefix web run build` passes.
- [x] From `web/`, `npx playwright test` passes against a fresh simulated service.
- [x] Browser-driven healthy and missing-ack runs verify the resulting UI state and confirm that a refresh preserves the outcome.

**Evidence**

Verified locally on macOS ARM64 with Python 3.13, Node 22, and Playwright WebKit.

- `uv run --project backend --locked python -m pytest backend/tests -q` — 10 passed, with two upstream deprecation warnings.
- `npm --prefix web ci --no-audit --no-fund` and `npm --prefix web run build` — passed.
- `npm --prefix web test` — both browser journeys passed at 1080 × 760. The start action was in the initial viewport. The healthy run exposed its measurement evidence and both results survived a page reload.
- `git diff --check` — passed. No physical-board or model checks apply in this phase.

The phase uses one transactional SQLite state record for the local simulation. The state keeps both the requested configuration and the last confirmed configuration. The simulator assigns a new candidate revision on each run. Backend tests use an injected time value rather than waiting for real deadlines. Browser journeys exercised the visible controls and evidence; a separate manual visual review was not performed.
