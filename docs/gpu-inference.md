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
