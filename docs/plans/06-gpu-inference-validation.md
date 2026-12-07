# Phase 6 — GPU inference release validation

[Implementation plan](README.md) · [Verification and release](05-verification-and-release.md) · [Next phase](07-multi-model-inference.md)

**Goal**

Use Fleet to decide whether a change to an inference server can ship without
making streaming replies less responsive. Validate one application-level
change and one CUDA C++ change on a real NVIDIA GPU.

## The experiment in plain language

One GPU handles short questions and long log-analysis requests. A setting may
help the server generate more text overall, while a long prompt makes a short
reply slow to start or pause midway through streaming. A benchmark script
plays both kinds of requests. Fleet compares two configurations on the same
GPU and shows which requests or reply gaps violated the release limits.

The GPU model is the workload. The existing local Ollama investigator consumes
the measurements and can suggest an operator-approved follow-up. The benchmark
needs no chat UI, live users, Pico boards, or production traffic.

## Design decisions

| Choice | Reason |
| --- | --- |
| One GPU, one pinned small model, and one vLLM setting at first | An engineer can attribute a difference to the setting and reproduce it on the same GPU. Model and runtime versions depend on the available GPU and memory. |
| Python trace runner with NVIDIA AIPerf as a cross-check | Fleet needs per-request and per-chunk timestamps to replay individual stalls. Use AIPerf to reconcile overlapping aggregate metrics when supported. |
| Import completed run artifacts first | A benchmark can run on a borrowed machine and be reviewed on the laptop. Live orchestration, accounts, remote deployment, and a multi-GPU fleet are outside this phase. |
| Pick one CUDA operation after profiling | An RMSNorm kernel is a candidate if the profile supports it and the chosen runtime exposes a clean integration path. A kernel-only benchmark provides useful evidence on its own. The end-to-end CUDA milestone requires that the serving path actually call the new kernel. |
| Keep benchmarking and decisions available without Ollama | Python validates runs and decides pass, pause, or inconclusive. The model can suggest an experiment from a fixed menu. The operator approves any follow-up. |

The vLLM documentation describes trade-offs between prompt processing and
ongoing generation when changing the scheduler token budget. Use
`max_num_batched_tokens` as the first variable if the pinned release and
hardware support the selected values. Higher throughput and worse responsiveness
are a hypothesis to test. A neutral result is worth reporting.
[vLLM optimization guide](https://docs.vllm.ai/en/stable/configuration/optimization/) ·
[NVIDIA AIPerf benchmarking guide](https://docs.nvidia.com/dynamo/latest/digest/aiperf-benchmarking)

## 6A. Build and validate the benchmark format without a GPU

- [ ] **Generate a fixed request manifest.** Plan `benchmarks/inference/` for the runner
  and example manifests. Each request has an ID, workload class, scheduled
  arrival offset, prompt fixture ID, and output cap. Use synthetic short
  questions and generated long logs. Use the same manifest for both configs.
- [ ] **Capture streamed responses.** Record scheduled arrival, actual send,
  first non-empty content, every subsequent content chunk, completion or
  terminal failure, and server-reported token counts when available. Use a
  monotonic clock on the load generator. Send on the declared schedule
  independently of response time. Track client send slip and outstanding
  requests. Test with a local fake streaming endpoint that stalls, errors,
  terminates early, and returns several tokens in a chunk.
- [ ] **Validate matched evidence.** Plan `backend/fleet_release/inference_benchmark.py`
  for the versioned parser, metrics and policy. Import only bounded JSON
  artifacts with unique request IDs and valid timestamps. Match inputs and
  environment fingerprint across runs. Record configuration fingerprints
  separately and require the intended setting to be the only experimental
  change. Reject duplicate, partial, mismatched and reordered evidence that
  cannot be interpreted safely.
- [ ] **Test the gate on fixtures.** Cover a healthy change, a latency regression
  hidden by aggregate throughput, an already unhealthy baseline, and missing
  or invalid evidence. Label these artifacts synthetic.

## 6B. Run and profile the experiment on one borrowed GPU

- [ ] **Qualify the machine.** Record GPU model, VRAM, OS, driver, runtime and
  model revisions. Confirm one small model loads and streams a response. Use a
  loopback endpoint on the borrowed machine. Record the exact command, model
  settings, and any memory constraints.
- [ ] **Calibrate and freeze the policy.** Use a short warm-up and a baseline
  pilot to choose input lengths, load, timeouts, minimum samples, and latency
  limits. Freeze these before running the candidate. Record them in the
  manifest. Hold model weights, precision, sampling, cache policy and output
  caps fixed. Record actual output counts and investigate large workload
  differences before attributing performance changes.
- [ ] **Collect paired comparisons.** Run short requests alone as a control, then
  short requests mixed with long prompts. Start with five matched repetitions
  of each comparison, alternating baseline-first and candidate-first. Use
  equivalent warm-up and cache conditions. Report per-run outcomes and
  variation. If baseline noise makes the result ambiguous, record it as
  inconclusive and repeat after isolating the noise.
- [ ] **Profile one representative comparison.** Capture a separate Nsight
  Systems run with the same workload. Relate the request time window to GPU
  activity using explicit markers or recorded clock alignment. Compare queue
  and kernel activity during slow stretches. Use unprofiled runs for the
  headline metrics and note any profiler overhead.
  [Nsight Systems guide](https://docs.nvidia.com/nsight-systems/UserGuide/)

### Measurement and decision rules

| Metric | Boundary and population |
| --- | --- |
| Time to first content | Client send to first non-empty streamed content, reported separately for short and long requests. Also report scheduled arrival to first content and client send slip. |
| Streaming pause | Gap between successive non-empty content chunks for the same request. Report p95 of each short request’s largest gap. Record the eligible count. Call these chunk gaps unless one-token-per-chunk delivery is verified. |
| Deadline misses | Count short requests that break either agreed latency limit, time out, or fail. Denominator is all scheduled short requests. Track requests without enough chunks for a gap separately. |
| Throughput | Server-reported output tokens divided by the elapsed replay and drain window, with the window and completed request counts retained. If token counts are unavailable, report request throughput. |
| Correctness | Record failures and output lengths for all requests. For a custom operator, compare tensors against a reference with a tolerance specified before testing. |
| Gate | Pause when a valid candidate violates the fixed latency policy against a healthy baseline. Return inconclusive for insufficient samples, invalid comparisons, or an unhealthy baseline. Report throughput changes alongside the decision. |

## 6C. Connect real GPU evidence to Fleet

- [ ] Add a dedicated inference evidence import path using the existing API,
  SQLite persistence, and report-download patterns. Store both raw request
  traces and computed metrics. Associate evidence with the configuration,
  manifest hash, and baseline or candidate run ID. Keep inference timestamps
  and thresholds distinct from the sensor workload’s 84-reading contract.
- [ ] In the React console, show the two configurations, decision, and per-class
  metrics. Replay one representative request with its first content and
  longest streaming pause. Link the raw report and profiler evidence, and
  label captured GPU measurements, fixture data, and profiler timing.
- [ ] Add an Ollama follow-up option for a bounded experiment such as replaying
  the same trace with a smaller prompt budget. Store the approved experiment
  as a new run with its own evidence. An unavailable or invalid model response
  leaves the measured decision visible.
- [ ] Rehearse recovery by restoring the previous server configuration on the
  same GPU and running the same manifest again. Retain separate original and
  recovery traces. The first version records an operator-run configuration
  change and verified measurements.

## 6D. Write and evaluate one CUDA C++ change

- [ ] Use the profile to choose an operation justified by measured cost. For
  RMSNorm, plan a CUDA extension under `benchmarks/inference/cuda/` and a
  PyTorch reference test. Validate each supported dtype and representative
  tensor shapes, including widths that require a partial thread block. Test
  shape validation and numerical tolerance before performance claims.
- [ ] Benchmark the stock operation and the custom operation on the same GPU,
  using warm-up and CUDA events for device time. Profile kernel launches and
  memory behavior. Keep identical input shapes, layouts, dtype, and outputs.
- [ ] Integrate the replacement through a supported operator hook or a small,
  reviewable serving-path change. Confirm the custom kernel appears in a real
  inference capture. Repeat the matched service benchmark and report
  operator timing and application timing separately. Keep the stock operator
  selectable for a fresh recovery run. If integration proves impractical,
  publish the standalone comparison with that scope.
  [PyTorch custom C++ and CUDA operators](https://docs.pytorch.org/tutorials/advanced/cpp_custom_ops.html) ·
  [NVIDIA CUDA Best Practices Guide](https://docs.nvidia.com/cuda/cuda-c-best-practices-guide/)

## Exit checks and deliverables

- [ ] **CPU-only checks:** The focused pytest suite verifies trace validation,
  timing, and decisions. The existing backend tests and `npm --prefix web run build`
  pass. Existing Playwright journeys still cover simulator, laptop benchmark,
  report export and rollback. Add a fixture-driven inference replay test.
- [ ] **GPU evidence:** Publish the exact setup and run commands, manifest,
  redacted request-level traces, summary, and one representative profile.
  Confirm every measured claim can be traced to a run, config and GPU.
- [ ] **CUDA evidence:** Publish reference tests, measured operator comparison,
  and the serving trace if integrated. Report negative and neutral results
  alongside gains. A standalone kernel result closes the operator experiment
  while leaving the end-to-end CUDA check open.
- [ ] **Public walkthrough:** Add the replay after a real capture is available.
  Show a short request beside a long one and explain the release decision
  with recorded timings. Use synthetic inputs and strip machine names,
  private paths, and credentials from artifacts selected for publication.

**First implementation checkpoint:** A deterministic fake server, a request
manifest, and a report that explains a short reply’s stall with raw timestamps.
GPU access is required for the later measurement and profiling gates.

## Evidence

The [GPU inference guide](../gpu-inference.md) documents the local preview,
JSON import, pinned GPU launcher, CUDA reference checks, and Lambda workflow.
Python coverage exercises the simulated decision, report persistence, proposal
approval, and stream completion and truncation. The browser suite exercises the
simulated comparison and existing Fleet workflows. A Chrome check also
imported a CLI-generated fixture and verified the decision and recovery.

The CUDA kernel and its vLLM serving hook are implemented. Compiling and
executing the operator, confirming the kernel appears in a serving profile,
collecting real GPU comparisons, and publishing a hardware-backed replay are
open. No GPU or CUDA timing results have been collected.
