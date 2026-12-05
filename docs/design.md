# Product and system design

## The operator's workflow

A device fleet is a group of devices maintained together. Updating one device first limits the impact of a bad change. That first device is called the canary. Another device keeps running the old configuration as a comparison.

Both devices process the same repeatable sequence of synthetic sensor readings. The baseline processes readings immediately. A candidate configuration collects readings into batches. Batching can change the amount of work per reading and introduce waiting time. This makes it possible to demonstrate a meaningful regression without real-world sensor data.

1. The operator selects a saved configuration and starts a rollout.
2. The service sends the configuration to the canary and waits for the device to confirm the applied version.
3. The service compares a fresh measurement window from the canary with a matched baseline window. A healthy result allows the remaining devices to receive the update. Missed deadlines beyond the configured tolerance, insufficient evidence, or a missing acknowledgment pause the rollout with distinct reasons.
4. The incident panel shows the pause reason, relevant measurements, and an AI-generated investigation when available.
5. An operator can approve a rollback on updated devices. The service waits for confirmation that the old configuration was restored and separately checks whether performance recovered.
6. The operator can create a new rollout with an adjusted configuration and verify it using the same workload.

The initial release changes settings in installed firmware. Remote installation of firmware binaries and management of external production devices are outside the initial scope.

## System components

| Component | Responsibility |
| --- | --- |
| C++ firmware | Accept validated configuration commands, process the seeded workload, record timing, and report the active configuration and device status. |
| Python device bridge | Read and write USB serial messages, reconnect to boards, and normalize physical device events into the shared protocol. |
| Python simulator | Run repeatable scenarios with virtual device IDs, per-device configuration, acknowledgments, measurements, and controllable disconnects. |
| Python service | Store rollout and device state in SQLite, send commands, consume events, evaluate health rules, and record operator actions. FastAPI is the proposed API layer. |
| React and TypeScript console | Show the active configuration, rollout progress, device connectivity, comparisons, incident evidence, and rollback status. Label physical and simulated devices. |
| Local investigator | Use Ollama to explain incidents from recorded evidence. The service validates the report and exposes it alongside the underlying events. |

## State and message requirements

A release records an immutable configuration version, the target device IDs, the prior configuration for each target, the health criteria, and the event history. Each device command carries an operation ID and desired version. Device acknowledgments identify the operation and the version actually applied. A command send alone never counts as confirmation.

The service persists a transition before using it to advance the rollout. Duplicate events must leave the same state as one delivery. Results from an earlier operation cannot satisfy a later operation. After a restart, the service reloads the record, reconciles reported device state, and resumes only when the current operation has sufficient evidence. If a device disconnects, the console distinguishes the last confirmed version from the requested version and current connectivity.

The operator can see whether rollback was requested, confirmed, or timed out. Recovery requires a separate post-rollback measurement window. A failed or offline device remains visible, and unconfirmed rollback is never shown as success.

## Incident investigator

The model receives the pause reason, the candidate and baseline results, and a bounded selection of device events. An initial structured report contains a likely cause, evidence IDs, a suggested next check, and an insufficient-evidence outcome. Read-only tools can later retrieve prior comparisons and device event timelines. Validate evidence IDs against the incident records and evaluate whether those records support the report's claims.

The rollout service computes health decisions using explicit rules. Only authorized operator actions can request a rollback. A model timeout or invalid report leaves the original incident and evidence available. Treat device logs as data and keep credentials or unrelated machine data out of the model context. The initial console and broker are intended for local use.

## Measurement and acceptance

Measure reading latency on each board from the scheduled availability of a reading to its processed result. Track queue wait and processing time separately. Use the same workload seed and rate, fixed warm-up rules, and comparable measurement windows. Swap board roles across repeated experiments to check whether differences persist. Report median and p95 for completed readings alongside scheduled, completed, late, and missing counts. Define the deadline and promotion criteria before comparing versions.

| Scenario | Expected outcome |
| --- | --- |
| Passing release | The canary confirms the version and qualifies on measured health before any remaining target receives it. |
| Measured regression | The rollout pauses before wider deployment. The console shows the triggering metric and matched comparison. |
| Missing or stale acknowledgment | The rollout stays paused or times out with version uncertainty. A stale acknowledgment cannot advance it. |
| Duplicate event or service restart | Progress and operator actions remain consistent, with no duplicate logical deployment or false completion. |
| Rollback | The device confirms restoration and a separate measurement window shows whether health recovered. |
| AI unavailable or inconclusive | The incident and manual recovery controls remain usable. Unsupported claims and evidence references are checked in evaluation. |

Evaluate the investigator on scenarios with known causes plus ambiguous cases. Compare it with a rules-based summary and record correct diagnoses, unsupported claims, valid citations, and time to report. Keep simulated incident results and physical performance results labeled.

## Project distinction

The console brings staged release controls and an evidence-linked incident investigation into one reproducible demonstration. The same incident can be replayed in simulation, checked against physical measurements, and reviewed with its raw events beside the model report. This makes it possible to show why a decision was made and verify recovery after it.
