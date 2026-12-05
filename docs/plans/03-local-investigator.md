# Phase 3 — Local AI investigator

[Implementation plan](README.md) · [Phase 2](02-devices-and-measurement.md)

**Goal**

Give the operator a short incident explanation whose claims can be checked against persisted evidence.

## To do

- [ ] **Define an incident snapshot.** Include matched measurements, relevant events, the policy decision and its known limitations. Exclude unrelated logs and credentials. Create a deterministic rules-based summary as an evaluation baseline.
- [ ] **Add the local model adapter.** In `backend/fleet_release/investigator/`, call Ollama with a bounded input and deadline. Require a structured result with cause category, explanation, cited evidence IDs and suggested check. Validate schema and incident membership. Test invalid, invented and cross-incident IDs. [Ollama structured outputs](https://docs.ollama.com/capabilities/structured-outputs)
- [ ] **Expose results without coupling operations to inference.** Persist report status and render pending, unavailable, validated and insufficient-evidence states. Clicking an evidence reference opens the corresponding record. Simulate model timeout and verify approval and rollback remain available.
- [ ] **Score held-out incidents.** Include batching regression, device disconnect, incomplete measurements, conflicting clues, and log text that attempts to instruct the model. Freeze the cases before comparing. Report correct diagnoses and abstentions, unsupported claims, valid references, and cold/warm response times. Keep model settings and raw evaluation results reproducible.
- [ ] **Add read-only lookup if justified.** Compare the summary-only model with a bounded lookup of earlier runs or incident events. Keep the extra calls when they materially improve evidence quality or diagnosis. Ensure the model path has no device command or rollback capability.

## Gate

- [ ] `python -m pytest backend/tests -q` passes with a fake model adapter. Browser tests verify the timeout and evidence views.
- [ ] Run the documented live evaluation with Ollama. Record model tag, settings, run count and scenario outcomes. The demo cases cite valid records, and the ambiguous demo case reports insufficient evidence.
- [ ] Repeat the rollback demo with Ollama stopped and confirm the operational result matches the model-enabled run.

**Evidence**

Pending implementation.

### Hardware-free checkpoint

The API supplies bounded synthetic incident evidence to local Ollama, validates
the report and its evidence IDs, and persists the outcome against the matching
rollout. The dashboard keeps a rules-based explanation available on invalid
output or model failure.

Run the smoke cases from `backend/` with
`FLEET_OLLAMA_MODEL=phi4-mini:latest uv run --locked python -m fleet_release.investigator.evaluate`.
On the local machine, all three cases returned valid evidence IDs and the
expected cause categories in 15.67, 5.37, and 9.92 seconds respectively. These
were single observations, with no controlled warm-up or held-out dataset. The
regression explanation used “40% increase” for a change of 40 percentage points.
Schema and citation validation establish record membership. Free-text accuracy
still needs evaluation. Live read-only tool calls and the full evaluation gate
remain pending.

### Extended synthetic comparison

The [evaluation report](../investigator-evaluation.md) documents six cases,
including a short window, mismatched windows, and a stale acknowledgment. It
separates validated cause categories from manual review of explanation claims.
The broader held-out evaluation, including live physical incidents, remains open.
