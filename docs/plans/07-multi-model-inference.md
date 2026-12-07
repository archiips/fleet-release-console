# Phase 7 — Multi-model inference release validation

[Implementation plan](README.md) · [Phase 6 benchmark](06-gpu-inference-validation.md) · [Next phase](08-faster-inference-and-incident-diagnosis.md)

## What it does

Two AI models share one GPU. One answers short questions about a system report.
The other summarizes long incident logs. When several long jobs start together,
the short replies can take longer to appear or pause while streaming. Fleet
replays the same traffic twice and checks whether limiting the number of long
jobs running at once helps short replies without making people wait too long
for log summaries.

This is an experiment for an engineer reviewing a release. Fleet's Python
policy makes the release decision from timing evidence. The local Ollama
investigator can explain that evidence and suggest a follow-up.

## Starting point and scope

The Phase 6 Colab T4 run reproduced an illegal CUDA memory access with stock
vLLM under FlexAttention. With vLLM 0.10.2, Transformers 4.57.3 and Triton
attention, a stock probe completed all 55 requests across six concurrency
levels. The subsequent scheduler and RMSNorm comparisons each completed 72
requests. Both decisions were inconclusive because the existing latency
targets were missed. These are single trials. Save and verify the original
artifacts before using them as reference measurements.

- Run two loopback vLLM processes on the same GPU, one per model. Start the
  qualification with Qwen2.5-0.5B-Instruct for questions and
  Qwen2.5-1.5B-Instruct for logs, both in FP16 with pinned revisions.
- Use the existing short and long synthetic prompt fixtures as a starting
  point. The workload manifest explicitly assigns the model. The two models'
  answer quality is outside the performance claim.
- Compare two admission policies with both models resident. Baseline admits
  work immediately within the fixed manifest. Candidate admits at most two
  long requests at once and holds the rest in FIFO order. Short requests have
  their own path. Recovery restores baseline admission in a separate replay.
- Keep stock RMSNorm for all Phase 7 runs. GPU operator performance remains
  a separate Phase 6 experiment. Use identical server settings and cache
  preparation across phases of a matched trial.
- Use fixture mode for software development and Colab or a borrowed GPU for
  measured evidence. Pico boards are unnecessary. No paid GPU is required
  to start. Public serving, model training and LLM-based routing are out of scope.

Two processes give Fleet an explicit endpoint and fixed resource allocation
for each model. One model with two queues is a useful control but cannot
measure two models sharing one GPU. A learned router adds routing latency and
classification errors, which would obscure the admission comparison. vLLM's
memory limit applies per instance, so verify actual combined VRAM and startup
behavior before treating a configuration as qualified.
[vLLM engine arguments](https://docs.vllm.ai/en/v0.10.0/configuration/engine_args.html) ·
[vLLM 0.10.2 attention backend selection](https://github.com/vllm-project/vllm/blob/v0.10.2/vllm/platforms/cuda.py)

The [GPU guide](../gpu-inference.md#five-pair-colab-result) records the
measured result and frozen thresholds.

## 7A. Preserve and qualify the GPU setup

- [x] Record the pinned serving environment and the Phase 6 stock versus
  Triton probe evidence in [the GPU guide](../gpu-inference.md). Keep artifacts
  with synthetic input provenance, exact commit, model revision, GPU, driver,
  runtime, attention backend and all launch flags.
- [x] Extend the scripts in `benchmarks/inference/` with a dual-server entry
  point. Use distinct ports and shut down both owned processes on failure or
  interrupt. Start with a 4096-token context cap and tentative per-process
  memory fractions of 0.30 and 0.45, then confirm both models load and serve
  simultaneously with headroom. Treat those numbers as starting settings.
  If the pair cannot fit, try a smaller second model before freezing the
  workload, record its revision, and begin a fresh experiment.
- [x] Run each model alone and then both together. Save request completions,
  peak VRAM and server logs. Stop before collecting comparison data if either
  server crashes or has an unhealthy stock smoke run. CPU work can proceed
  while this qualification is pending.

## 7B. Implement the controlled replay

- [x] Extend `backend/fleet_release/inference_runner.py` with explicit short
  and long model destinations. Use bounded synthetic input. Start with a
  24-request pilot containing 18 short and six long requests. Both policies
  must see the same IDs, prompts, output caps, routes and arrival schedule.
- [x] Implement FIFO admission for long requests with a limit of two that
  holds from send through stream termination. Release a slot on success,
  timeout, error or cancellation. Keep short requests independent and record
  expired queued requests without sending them. Use the same whole-request
  deadline in both arms, starting at scheduled arrival.
- [x] Extend the evidence contract in
  `backend/fleet_release/inference_benchmark.py`. Use a versioned artifact
  variant with explicit routed model IDs and scheduled, admitted, sent,
  streamed and terminal timestamps on the same monotonic clock. Preserve
  Phase 6 artifact imports. Validate paired identities, hardware and model
  fingerprints, equal environment and the single intended policy change.
  Reject partial, mismatched or malformed comparisons.
- [x] Through the fake streaming endpoint, verify routing, overlapping short
  work, FIFO order, the two-job limit, queue expiry, disconnects and permit
  cleanup. Add tests in `backend/tests/test_inference_benchmark.py` for an
  invalid pair, an unhealthy baseline and a policy that helps short replies
  while starving long jobs.

## 7C. Measure and decide

- [x] Use an isolated-model control, a two-model admission baseline pilot
  and a separate measured comparison. Use pilots to select an arrival rate
  and set explicit short and long latency and miss-rate targets before
  seeing candidate results. Start each measured run with equivalent warm-up.
  Record the pilot and freeze the manifest and policy. If the baseline
  remains unhealthy, report the result and qualify a new workload under a
  new manifest instead of adjusting thresholds on an existing run.
- [x] Run at least five paired repetitions, alternating which policy goes
  first. Record recovery separately. Report each repetition, spread, errors
  and sample counts. Claim a change only if the direction survives baseline
  variation and the candidate satisfies the fixed policy for both classes.
- [x] Use the same measurements for both models. Short and long deadlines
  use scheduled arrival so queued jobs count. Keep send-to-first-content
  visible as a separate server-facing metric. Each run reports:
  - **Short responsiveness** — scheduled arrival to first content and p95
    of each eligible request's largest gap between non-empty chunks.
  - **Long-job cost** — scheduled arrival to actual send, scheduled arrival
    to completion, and long deadline misses.
  - **Completion and throughput** — completed and failed counts by class,
    total scheduled denominators, and completed requests per replay-and-drain
    second. Report server-reported output tokens per second by model when
    available, with observed output lengths.
  - **Evidence quality** — eligible counts for each percentile, GPU memory,
    server failures and host dispatch slip. Timeouts and errors remain in miss
    denominators even when they have no usable timing percentile.
- [x] Fleet passes a candidate only with valid evidence, a healthy baseline
  and both classes within policy. It pauses a candidate that violates the
  policy against a healthy baseline. An unhealthy baseline or insufficient
  evidence yields inconclusive. Recovery requires its own successful replay.

## 7D. Put the experiment in the existing demo

- [x] Extend the inference import and replay paths in
  `backend/fleet_release/inference_api.py` and `web/src/`. Display the two
  models and shared GPU. Animate request movement from scheduled arrival to
  queue, execution and streaming, driven by trace timestamps.
- [x] Storyboard three states first: long jobs arrive, a short response has
  to wait, and admission control changes the outcome. Show the corresponding
  request ID, queue time, first content and result as text. Keep the scene
  stable, make playback user-controlled, support reduced motion and provide
  useful text when 3D is unavailable. Label simulated and measured evidence.
- [x] Test a complete desktop and mobile walkthrough in
  `web/tests/inference.spec.ts`. Verify the animation and displayed timings
  agree with the artifact, both older inference and device demos remain
  usable, and the Ollama explanation is optional and read-only.

## Exit gate

- [x] Simulated tests cover queue behavior, artifact compatibility and policy
  outcomes without a GPU or Ollama.
- [x] A repeatable two-model run completes on a single GPU and exports the
  raw evidence, paired summaries and recovery. The phase can finish with
  a measured pass, pause or defensible inconclusive result.
- [x] The existing demo replays the exported comparison. A viewer can tell
  which model handled each request, where it waited and why Fleet reached
  its decision.

Verification commands from the repository root:

```sh
uv run --project backend --locked python -m pytest backend/tests -q
npm --prefix web run build
npm --prefix web run test -- inference.spec.ts
```
