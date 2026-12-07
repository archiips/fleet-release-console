# Fleet Release Console Implementation Plan

**Goal**

Ship a local console that applies a versioned configuration to one device, compares it with a baseline, pauses on regression or uncertainty, and lets an operator investigate and verify a rollback.

**Design references**

[Product and system design](../design.md) and [Simulation, integrations, and hardware](../simulation-and-integrations.md).

**Scope**

Use three virtual devices first, then two USB-connected Pico 2 boards and a mixed fleet. A release changes settings in existing firmware. The system runs on one laptop with one active rollout at a time. Remote firmware installation, public hosting, and cloud fleet management are outside this implementation.

## Sequence and exit gates

| Phase | Working outcome | Exit gate |
| --- | --- | --- |
| [1. Simulator and rollout](01-simulator-and-rollout.md) | React console, Python service, SQLite state, three virtual devices | A healthy canary promotes and a missing acknowledgment pauses. The UI shows the difference. |
| [2. Physical devices and measurement](02-devices-and-measurement.md) | Two Pico 2 boards running the same seeded C++ workload | A real candidate regression pauses the rollout. Restoring the old configuration is confirmed, then recovery is measured separately. |
| [3. Local AI investigator](03-local-investigator.md) | Ollama reports tied to persisted incident evidence | Known causes and ambiguous cases have a scored evaluation. Rollback still works when the model is offline. |
| [4. Fleet messaging and scenarios](04-fleet-messaging.md) | Mosquitto transport, Node-RED simulation controls, mixed fleet | A restarted service and duplicate or late messages leave one consistent rollout history. |
| [5. Verification and release](05-verification-and-release.md) | Reproducible simulator setup, CI, hardware evidence, and demo | A clean checkout follows the documented workflow and independently reproduces the simulator checks. |
| [6. GPU inference release validation](06-gpu-inference-validation.md) | Single-GPU inference comparison, evidence replay, and a CUDA C++ operator experiment | Reproduce a measured release decision and report separate operator and application results. |
| [7. Multi-model inference release validation](07-multi-model-inference.md) | Two models share one GPU with matched admission-policy replays | Capture reproducible evidence for interactive latency and long-job wait, then replay the decision. |
| [8. Faster inference and parallel incident diagnosis](08-faster-inference-and-incident-diagnosis.md) | Draft-assisted generation and evidence specialists | Measure generation speed across traffic levels and score incident diagnoses against known cases. |

Advance after the current phase gate passes. The Phase 1 flow is the first usable milestone. Later phases preserve that simulator path. Phase 6 can begin with CPU-only fixtures while the Phase 2 Pico hardware gate is open.

## Architecture and planned locations

| Area | Planned location | Primary contract |
| --- | --- | --- |
| API and rollout service | `backend/fleet_release/api.py`, `rollouts.py`, `storage.py` | FastAPI routes, rollout state transitions, and SQLite transactions |
| Device protocol | `backend/fleet_release/protocol.py` and `tests/fixtures/protocol/` | Shared envelopes and test cases for simulated and physical devices |
| Device adapters | `backend/fleet_release/devices/` | Send a command and deliver normalized device events |
| Benchmarks | `backend/fleet_release/measurements.py`, `firmware/` | Matched run selection, sample accounting, C++ workload and instrumentation |
| User interface | `web/` | Device list, rollout detail, incident evidence, and rollback confirmation |
| AI investigator | `backend/fleet_release/investigator/` | Incident snapshot in, validated report out |
| Integration and verification | `infra/`, `tests/e2e/`, `.github/workflows/` | Broker configuration, Node-RED flow, end-to-end tests, and CI |

Use pytest for Python tests, CMake/CTest for portable C++ tests, and Playwright for browser journeys. Pin dependencies and record reproducible setup in the phase that introduces them. Keep the initial interface small. The frontend can poll persisted rollout state. MQTT arrives after both device adapters work.

## Contracts shared across phases

- Store an immutable configuration version, target device IDs, each target's prior confirmed version, and the release policy. The baseline device stays outside the target set. The canary is in the target set.
- A command includes schema version, rollout ID, operation ID, target device ID, and desired configuration version. A device event has an event ID, device ID, event type, and operation ID when applicable. Measurement events also carry a run ID and configuration version.
- Keep requested state, last confirmed state, and current connectivity distinct. A matching acknowledgment can confirm only the operation that created it. Exact duplicate delivery has no additional effect. Persist intent and resulting transitions. Retry with the same operation ID, and reconcile pending operations after restart.
- Record separate outcomes for measured regression, insufficient evidence, and missing confirmation. Pause before wider deployment for any of these. Rollback is a new operation tied to a saved prior version. Include devices with uncertain application state in reconciliation before declaring rollback complete.
- Store raw evidence alongside summaries and label physical, simulated, and emulated runs. An incident report cannot change rollout or device state. Keep service, broker, simulator controls, and model endpoints local by default.
- The initial physical budget is capped at $50. Simulation should remain usable without purchases, a cloud account, or an LLM.

## Verification and evidence

Write a failing check for each specified new behavior, implement it, then run the focused check and the relevant gate. Add a durable evidence entry to the current phase document with date, revision, exact commands, results, environment, and any unexercised checks. Keep benchmark datasets and demo evidence in the repo only when safe for public use. Check the staged file list and ignore rules before a commit.

For measurements, compare fixed workload seeds, rates, warm-up rules, sample counts, and explicit deadlines. Measure scheduled availability to completed result with the same board clock. Record queue time and processing time separately. Report scheduled, completed, late, and missing totals beside percentiles for completed samples. Label interrupted runs and track rollback confirmation separately from post-rollback health. Record cold and warm model timing separately when comparing latency.

## Design review decisions

- **Correctness:** A device sending stale telemetry after reconnect could otherwise unblock a rollout. Bind promotion to matching operation, run, configuration, and eligible sample window.
- **Simplicity:** A broker and model service would delay the first useful demo. Begin with an in-process simulator and add both dependencies behind existing contracts.
- **Security and privacy:** Device logs are untrusted input. The investigator receives bounded evidence and read-only data access. Node-RED may drive simulator scenarios only.
- **Maintainability:** Exercise the same event fixtures against both device adapters. Keep integration-specific routing outside rollout rules.
- **Testing and UX:** Test the rendered operator journey as well as backend transitions. Show why a rollout is paused, which device acknowledged, and whether rollback and recovery have each been confirmed. Verify that primary controls are reachable at the documented demo viewport.

A simulator run can prove release logic and error handling. Report firmware timing only from physical boards. Keep AWS IoT Jobs as a reference or optional comparison. [AWS rollout controls](https://docs.aws.amazon.com/iot/latest/developerguide/jobs-configurations-details.html)
