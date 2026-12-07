# Phase 8 — Faster inference and parallel incident diagnosis

[Implementation plan](README.md) · [Phase 7 benchmark](07-multi-model-inference.md)

## What it does

Fleet tests two ways AI models can work together. First, a small model
guesses the next few pieces of a reply and the main model checks the batch.
Fleet measures where this makes streaming faster and where the extra work
slows it down. Second, one model examines request timings while another
examines server logs. Fleet matches their findings so an engineer can see
whether a stalled reply lines up with an actual server failure.

Phase 7 provides the reusable traffic replay and reference measurements.
The speed experiment comes first. Incident case authoring and simulator
tests can start alongside it. Pico boards are unnecessary. Begin with the
T4 or a borrowed GPU. A supported draft-model pairing on the T4 is a
qualification target. Any paid compute requires separate authorization.

## 8A. Qualify and benchmark speculative decoding

The target model verifies proposals from a smaller draft model. Use the
serving engine's supported exact speculative decoding path and compare it
with ordinary decoding on the same target. Publish only target-verified
text. The research establishes the algorithm's output distribution under
its assumptions. Fleet measures this deployment's performance.
[Speculative decoding paper](https://proceedings.mlr.press/v202/leviathan23a.html) ·
[vLLM documentation](https://docs.vllm.ai/en/latest/features/speculative_decoding/)

- [ ] Extend `benchmarks/inference/` with a comparison entry point for
  draft disabled and enabled. Reuse the inference runner and preserve
  existing Phase 6 and 7 imports. Begin with a supported pair from the same
  model family. Pin model and tokenizer revisions, engine version, attention
  backend and draft width. Verify the pair's startup, streaming, active draft
  counters and GPU fit. If a new runtime is required, qualify both arms
  on that runtime. Record unsupported configurations as blocked.
- [ ] Add a versioned evidence variant with a per-run draft configuration
  and optional proposal, acceptance and verification counters. Reject paired
  comparisons with a changed target, hardware, runtime, policy or manifest.
  Persist request IDs, scheduled and actual send times, content timestamps,
  completion, token counts and errors. Capture wall power or utilization
  only when directly measured. Missing counters stay unavailable.
- [ ] Run deterministic output checks on fixed prompts with greedy sampling,
  including early stops and output caps. Record and investigate mismatches
  before drawing a performance conclusion. These checks cover the selected
  configuration and fixtures.
- [ ] Freeze light, busy and mixed-traffic manifests and latency targets
  before comparing arms. Hold target precision, sampling, arrival schedule,
  output caps and cache preparation fixed. Run at least five matched pairs
  per workload with alternating arm order and equivalent warm-up.
- [ ] Report p95 time from scheduled arrival to first content, p95 of each
  eligible request's largest stream chunk gap, completion latency, throughput
  over replay plus drain, peak VRAM, completion counts and miss counts over
  all scheduled requests. Label chunk gaps as such unless token timestamps
  are available. Report draft acceptance as accepted over proposed draft
  tokens. Show failed trials and sample counts next to timing summaries.
- [ ] Use the existing policy semantics. Require healthy, comparable
  baselines and candidate latency within frozen limits. Call a speedup only
  when it exceeds a practical threshold set during pilot and holds across
  repetitions. Report conditions where drafting helps, hurts or remains
  inconclusive. Restore the stock setting in a separate replay if making
  a recovery claim. Automated runtime switching is a later feature.

## 8B. Evaluate parallel incident diagnosis

The timing specialist sees request traces and identifies affected requests
and the failure window. The log specialist sees sanitized diagnostics and
identifies relevant events. Both return structured observations with
evidence IDs. Python checks those IDs and joins compatible findings by run
and aligned timestamp. An unaligned clock, absent evidence or unresolved
conflict yields an explicit unknown or qualified result. A shared time window
supports correlation. A causal claim needs a confirmed fault or controlled
reproduction. Use RCAEval as a reference for evidence and fault labels.
[RCAEval](https://github.com/phamquiluan/RCAEval)

- [ ] Add a versioned case set under `benchmarks/inference/` containing
  request traces, log records, clock alignment and provenance. Include the
  recorded T4 engine crash after sanitization and seeded cases for queue
  delay, unrelated warnings, missing logs, healthy traffic and timing
  drift. Split development and holdout cases by incident or trace family.
  Keep answer keys out of model inputs.
- [ ] Reuse Fleet's local model client and schema validation for read-only
  specialist outputs. Each finding returns a fault category or unknown,
  affected request IDs where applicable, and evidence IDs. Use concurrent
  calls with a bounded deadline, and validate that each returned record
  belongs to the current incident. Treat logs as untrusted data. A timed-out
  specialist can yield a partial observation with explicit uncertainty.
- [ ] Compare one model with both sources, the same two specialist calls
  run serially, and the two run concurrently. The single-model control sees
  the same underlying facts within a declared input budget. The serial and
  concurrent arms use identical models, prompts, evidence and output caps.
  Record token usage and deployment placement so model choice and hardware
  resources remain visible. Time from case submission through validated
  report, including queues, model calls and merge.
- [ ] Score the holdout set by fault category accuracy, evidence citation
  precision and recall, false accusations in healthy cases, appropriate
  abstention on insufficient evidence, and total report latency. Report
  results by fault type and retain per-case outcomes. Set any adoption
  thresholds on development cases before running the holdout.
- [x] Verify join behavior with tests for wrong run IDs, invalid citations,
  timestamp skew, contradictory findings and specialist timeouts. Use fake
  model replies in CI. A real-model evaluation runs separately and the release
  decision remains tied to measured policy evidence.

## 8C. Replay both experiments in Fleet

- [ ] Use the existing inference view with distinct experiment labels and
  artifact-backed summaries. Storyboard two scenes before rendering.
  For speed, show proposal, verification and delivered text alongside the
  baseline stream. For diagnosis, show trace and log findings arriving on
  parallel lanes and joining at the matching event.
- [ ] Animate actual timestamped events when available. If the engine only
  exports aggregate draft counters, use labeled illustrative drafting and
  a measured stream replay. Keep the GPU scene steady, make playback
  user-controlled, and support reduced motion and a text fallback.
- [ ] Test desktop and mobile playback, evidence links, incomplete evidence
  and older device and inference reports. Keep simulated fixtures visibly
  labeled on the public demo. Use sanitized artifacts for sharing.

## Exit criteria

- [ ] Both experiment paths run with CPU fixtures, validate their evidence
  and preserve existing import and replay behavior.
- [x] A supported GPU configuration produces repeatable draft-on and
  draft-off evidence, or a documented compatibility investigation records
  the blocker and limits the results to simulation.
- [ ] The diagnosis evaluation compares both specialists with the
  single-model and serial controls and publishes the held-out scores,
  including failures and abstentions. A neutral result completes the
  experiment.
- [ ] The demo explains both experiments and its values agree with the
  underlying artifact.

Verify the implementation from the repository root:

```sh
uv run --project backend --locked python -m pytest backend/tests -q
npm --prefix web run build
npm --prefix web run test -- inference.spec.ts
```


## Implementation status

Version 3 comparison import, the greedy check and repetition tools, the
diagnosis join and controls, and both illustrative replay scenes are available
locally. The [Phase 8 workflow](../../benchmarks/inference/phase8/README.md)
records the initial local Ollama holdout and its limitations. The stock T4 probe completed, and the pinned vLLM runtime rejected the external
draft model at startup. No comparative GPU performance claim was made.
