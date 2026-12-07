# GPU inference validation

Fleet compares two sets of streaming replies and shows whether short requests
met their deadlines while long log requests used the same server. The existing
Ollama investigator can suggest a follow-up. The model server being measured
and the local investigator are separate services. The public showcase includes
the same animated replay with a labeled simulated example. Import and local
investigation are available in the live console.

## Try the simulated workflow locally

Start the API and web app using the [README](../README.md#quickstart). Open
`http://127.0.0.1:5173/#inference` and select **Load simulated comparison**.
The example holds the release when six of 18 short replies miss a limit.
The separately recorded fixture recovery passes. Select **Play reply
comparison** and watch the gap between the candidate’s streamed chunks. Open
or download the report and reload the page to check that it was saved locally.

To exercise JSON import with the same example, run from the repository root:

```sh
(cd backend && uv run --locked python -m fleet_release.inference_runner fixture /tmp/fleet-inference-example.json)
```

Use a new filename if it already exists. Choose the file with **Import
benchmark JSON**. Ollama is optional. **Ask local investigator** uses the existing
local model and returns a bounded follow-up proposal. Approval saves the suggestion and approval timestamp with the report. The saved rollout report remains authoritative and
the operator runs a new capture with the commands below.

## Measure a real NVIDIA GPU

A borrowed Linux NVIDIA machine or a Lambda on-demand instance works for this
experiment if it supports the chosen CUDA and PyTorch builds. Use one visible
GPU. Lambda lists single-GPU options including the A6000 at $1.09/hour and
the A100 40 GB at $1.99/hour before tax when reviewed on December 6, 2026.
Check the current single-GPU rate and availability before launching. Connect over
SSH and keep the model API bound to loopback. Copy your results off the instance
before terminating it through the Lambda console.
[Lambda pricing](https://lambda.com/pricing) ·
[SSH instructions](https://docs.lambda.com/public-cloud/on-demand/connecting-instance/) ·
[Instance termination](https://docs.lambda.com/public-cloud/on-demand/creating-managing-instances/)

On the GPU host, check `nvidia-smi`. For the custom operator, also check
`nvcc --version`, a compatible CUDA toolkit and C++ compiler, and Ninja.
Install uv if needed and use a dedicated environment:

```sh
uv venv --python 3.12 build/gpu-venv
uv pip install --python build/gpu-venv/bin/python 'vllm==0.10.2' ninja
uv pip install --python build/gpu-venv/bin/python -e benchmarks/inference/cuda
(cd backend && uv sync --locked)
```

Choose a model revision that fits the GPU and supports the vLLM release, such
as a supported Qwen2.5 Instruct checkpoint. Get its immutable commit hash from
the model repository. The serving hook targets the unfused RMSNorm path in
vLLM 0.10.2. Keep the same model and revision across the experiment.

```sh
export FLEET_MODEL=Qwen/Qwen2.5-0.5B-Instruct
export FLEET_MODEL_REVISION=MODEL_COMMIT_SHA
(cd backend && uv run --locked python -m fleet_release.inference_runner manifest ../build/inference-mixed.json)
benchmarks/inference/run_gpu.sh scheduler build/inference-mixed.json build/inference-pilot
```

The pilot uses starter thresholds. Inspect its baseline, then edit the manifest
policy for your response-time goal and freeze it before the recorded comparison.
Use a fresh output directory for every run. To compare short requests by
themselves, generate a separate manifest with `manifest --short-only` before
the output path. A single comparison runs old settings, candidate settings, and
a fresh restored run. Set `FLEET_INFERENCE_TRIALS=5` for the recorded series.
The launcher alternates which comparison configuration goes first. Warm-up is
excluded from the measured window. Import a `trial-N/comparison.json` in Fleet.
The per-trial `decision.json` summarizes the result.

Use `scp` to copy the comparison files back to the laptop. The local Fleet
server accepts saved evidence, so the GPU host needs no UI and no public model
endpoint. Use synthetic prompts and check logs and profiler reports for
machine-specific paths before sharing them.

## Validate the CUDA operator and serving path

Run the numerical check and stock-versus-custom timing on the GPU:

```sh
build/gpu-venv/bin/python benchmarks/inference/cuda/check.py build/rmsnorm-check.json
benchmarks/inference/run_gpu.sh rmsnorm build/inference-mixed.json build/inference-rmsnorm
```

The first command checks float32, float16 and bfloat16 against the PyTorch
reference, including a partial-block shape, and times supported aligned shapes
against the stock operator. The second keeps the scheduler budget fixed and
changes only which unfused RMSNorm implementation serves the requests.
The plugin leaves fused residual RMSNorm on the stock path.

Profile a separate serving session, with the same model revision and settings.
For example, in one terminal on the GPU host:

```sh
FLEET_CUDA_RMSNORM=1 nsys profile --trace=cuda,nvtx --output=build/fleet-rmsnorm-profile \
  build/gpu-venv/bin/python -m vllm.entrypoints.openai.api_server \
  --host 127.0.0.1 --port 8001 --model "$FLEET_MODEL" --revision "$FLEET_MODEL_REVISION" \
  --max-model-len 4096 --dtype float16 --enforce-eager --enable-chunked-prefill \
  --max-num-batched-tokens 512
```

Run a warm request or the capture CLI against that port in a second terminal.
Stop the profiled server to finish the report. Look for
`fleet_rmsnorm_kernel` in the GPU trace before claiming an end-to-end kernel
result. Use unprofiled runs for reported latency and throughput. If the model
never calls the custom operator, keep the result scoped to the standalone
kernel benchmark.
[Nsight Systems guide](https://docs.nvidia.com/nsight-systems/UserGuide/) ·
[vLLM 0.10.2 normalization dispatch](https://github.com/vllm-project/vllm/blob/v0.10.2/vllm/model_executor/layers/layernorm.py)

## Automated checks

```sh
uv run --project backend --locked python -m pytest backend/tests/test_inference_benchmark.py -q
npm --prefix web run build
npm --prefix web test -- inference.spec.ts
```

If the dev console is already running, set `FLEET_TEST_API_PORT=8106` and
`FLEET_TEST_WEB_PORT=5186` on the Playwright command to use separate ports.
The browser checks, fake streaming endpoint and fixtures require no GPU.

## Phase 7 qualification and measured replay

Phase 6 used a Tesla T4 (15,637,086,208 bytes, driver 580.82.07), Qwen2.5-0.5B-Instruct
at revision `7ae557604adf67be50417f59c2c2f167def9a775`, and synthetic question and log
prompts. The local `fleet-colab-results.zip` passed its ZIP integrity check
(SHA-256 `44fdebfb389096c48bf7e8c96afb09280e71698c9b8d695376b7882dbd3d3370`).
It contains the earlier FlexAttention runs. The later
[Colab notebook outputs](https://colab.research.google.com/drive/1o8gWshuCJOWXqkMTZCZQ1j77szoxzT87)
show the stock crash at two concurrent requests followed by a stock
Triton probe with 55 completions across six concurrency levels. The Triton
scheduler and RMSNorm comparisons each completed all 72 requests across
baseline, candidate and recovery and were inconclusive under the original
latency targets. The saved local Triton archive (`fleet-colab-triton-results.zip`)
passed its local integrity check (SHA-256
`1dcb4cf66c84571f7984b1249ab65d9736ee805195b1b7400379c10e868e253d`).
Both raw comparisons passed the version 1 importer and reproduced their
inconclusive decisions. The separate FlexAttention archive remains available. The Colab checkout was at
`f79a36ef6d79b1d6440e7274c684d393f02a624b`.

Use vLLM 0.10.2, Transformers 4.57.3, V1 Triton attention
(`TRITON_ATTN_VLLM_V1`), and stock RMSNorm. Begin with one visible GPU and
ports 8001 and 8002 free. The T4 pilot uses
`7ae557604adf67be50417f59c2c2f167def9a775` for Qwen2.5-0.5B-Instruct and
`989aa7980e4cf806f80c7fef2b1adb7bc71aa306` for Qwen2.5-1.5B-Instruct.
The launcher records Git HEAD, inference source-file
hashes, synthetic fixture digest, model revisions and launch flags. It uses
fresh warmed servers for each arm, disables prefix caching, and samples total
device VRAM every quarter second.

```sh
mkdir -p build
benchmarks/inference/run_multi_gpu.sh build/multi-pilot \
  --short-revision "$SHORT_REVISION" --long-revision "$LONG_REVISION"
```

Qualification runs each model alone and then both together. Read the logs,
`run.json` files and `pilot-summary.json`. Confirm both models complete all
requests, both logs report V1 Triton, and the GPU has headroom. Use the isolated
controls and dual baseline to choose a workload and freeze the policy in an
experiment JSON before any candidate run. The generated policy has starter
values. An unhealthy baseline under the frozen workload makes the result
inconclusive. Qualify a new workload before making a new comparison. Pass it as
`--pilot-experiment PATH` to repeat qualification on an explicit workload.

```sh
benchmarks/inference/run_multi_gpu.sh build/multi-measured \
  --short-revision "$SHORT_REVISION" --long-revision "$LONG_REVISION" \
  --qualification build/multi-pilot --experiment build/multi-frozen.json
```

Import any `trial-*/comparison.json` in the existing inference console.
`summary.json` shows five paired trials, recovery, and the range of each
short latency percentile. The improvement flag requires all five trials to
pass and the slowest candidate percentile to beat the fastest baseline
percentile. Each latency percentile has its eligible count. Miss rates use
all scheduled requests, including queued timeouts and stream errors.

### Colab T4 qualification

The initial 64-token pilot completed 18/18 isolated short requests. The six
isolated long requests timed out after 20 seconds, so no comparison used that
manifest. A second qualification retained the 24 arrivals at 50 ms intervals,
reduced every output cap to 32 tokens, and set a 60-second whole-request
deadline. It completed 18/18 isolated short, 6/6 isolated long and 24/24
shared-GPU requests. Peak sampled VRAM was 4,807 MiB, 7,147 MiB and 11,831 MiB,
respectively, on a 15,360 MiB T4. The dual pilot measured p95 short
arrival-to-first-content of 122 ms and p95 largest streaming gap of 72 ms.
Long p95 arrival-to-completion was 18,578 ms.

The measured comparison freezes the second pilot's manifest. The release
policy allows one short miss out of 18 (6%) and zero long misses. The pilot
latencies were rounded up with margin to 200 ms to short first content,
125 ms for the short streaming gap and 25 seconds for long completion.
These are experimental thresholds for this workload and hardware.

### Five-pair Colab result

Fleet returned **inconclusive**. All 360 scheduled requests completed across
five baselines, five candidates and five recovery runs. Three pairs passed
and two had unhealthy baselines under the frozen policy. Four of the five
recovery runs met the policy. The short p95 arrival-to-first-content range was
117–265 ms at baseline and 126–205 ms with the two-long-job limit. The p95
largest streaming-gap range was 74–140 ms at baseline and 68–112 ms with
the limit. Neither short metric met the experiment's rule for claiming an
improvement across repetitions. Long completion p95 was 18.55–19.01 s at
baseline and 20.11–20.77 s with the limit. Every long request met the 25 s
target. The measured artifacts all returned HTTP 200 through the inference
import API.

Each timing cell lists p95 short first content, short streaming gap, and
long completion in milliseconds. Short misses are out of 18 requests per arm.
There were no long misses out of six per arm, no server failures, and peak
sampled VRAM was 11,831 MiB.

| Trial | Baseline timings | Candidate timings | Recovery timings | Short misses (baseline / candidate / recovery) | Decision | Recovery verified |
| --- | ---: | ---: | ---: | ---: | --- | --- |
| 1 | 117 / 74 / 19,010 | 188 / 105 / 20,261 | 111 / 74 / 18,596 | 0 / 0 / 0 | Pass | Yes |
| 2 | 218 / 140 / 18,559 | 126 / 68 / 20,772 | 216 / 79 / 18,618 | 8 / 0 / 1 | Inconclusive | Yes |
| 3 | 141 / 94 / 18,838 | 205 / 107 / 20,325 | 217 / 124 / 18,666 | 0 / 1 / 2 | Pass | No |
| 4 | 187 / 114 / 18,551 | 199 / 112 / 20,375 | 168 / 112 / 18,569 | 0 / 0 / 0 | Pass | Yes |
| 5 | 265 / 110 / 18,569 | 193 / 109 / 20,107 | 173 / 103 / 18,624 | 3 / 0 / 0 | Inconclusive | Yes |

The first measured attempt ended after its baseline when the next arm could
not rebind its loopback port. The launcher now permits address reuse after
shutdown. The comparison above came from a fresh qualification and a complete
five-pair run under the original frozen policy. The capture launcher SHA-256
was `b2a63bd92225d677d2d7a78326e524fadab498a26e9e59679297706b0cf756e0`.
The local CLI subsequently gained `--pilot-experiment` so the same frozen
workload can be supplied directly at qualification.

The Colab output archive `/content/fleet-phase7-final.tar.gz` bundles both
pilot attempts, the frozen workload, the requalification, the interrupted
measurement and all completed trial traces, logs and summaries. Its Colab
SHA-256 was
`950d1b24d02ee554e388d3103afd78667eb76e5425a9b0cd8fe6d3c6a877e62e`.
