#!/usr/bin/env bash
set -euo pipefail

if [[ $# -ne 3 ]]; then
  echo "Usage: $0 scheduler|rmsnorm EXPERIMENT_JSON NEW_OUTPUT_DIR" >&2
  exit 2
fi
kind=$1
case "$kind" in
  scheduler|rmsnorm) ;;
  *) echo "Unknown comparison: $kind" >&2; exit 2 ;;
esac
: "${FLEET_MODEL:?Set FLEET_MODEL to a Hugging Face model ID}"
: "${FLEET_MODEL_REVISION:?Set FLEET_MODEL_REVISION to the exact model commit}"
root=$(cd "$(dirname "$0")/../.." && pwd)
gpu_python="${FLEET_GPU_PYTHON:-$root/build/gpu-venv/bin/python}"
experiment=$(python3 -c 'from pathlib import Path; import sys; print(Path(sys.argv[1]).resolve(strict=True))' "$2")
out=$(python3 -c 'from pathlib import Path; import sys; print(Path(sys.argv[1]).resolve())' "$3")
port=${FLEET_INFERENCE_PORT:-8001}
trials=${FLEET_INFERENCE_TRIALS:-1}
[[ "$trials" =~ ^[1-9][0-9]*$ ]] || { echo "Trial count must be positive" >&2; exit 2; }
mkdir "$out"
runner() { (cd "$root/backend" && uv run --locked python -m fleet_release.inference_runner "$@"); }

"$gpu_python" - "$out/environment.json" <<'PY'
from importlib.metadata import version
import json
import os
from pathlib import Path
import subprocess
import sys

import torch

if version("vllm") != "0.10.2" or torch.cuda.device_count() != 1:
    raise SystemExit("Use vLLM 0.10.2 with exactly one visible CUDA device")
drivers = subprocess.check_output(["nvidia-smi", "--query-gpu=driver_version",
                                   "--format=csv,noheader"], text=True).splitlines()
Path(sys.argv[1]).write_text(json.dumps({
    "gpu": torch.cuda.get_device_name(), "vram_bytes": str(torch.cuda.get_device_properties(0).total_memory),
    "driver": drivers[0], "runtime": f"vllm={version('vllm')} torch={torch.__version__} cuda={torch.version.cuda}",
    "model": os.environ["FLEET_MODEL"], "model_revision": os.environ["FLEET_MODEL_REVISION"],
}, indent=2) + "\n")
PY

server=""
stop_server() {
  if [[ -n "$server" ]]; then
    kill "$server" 2>/dev/null || true
    wait "$server" 2>/dev/null || true
    server=""
  fi
}
trap stop_server EXIT
trap 'exit 130' INT
trap 'exit 143' TERM

capture_run() {
  local directory=$1 role=$2 budget=$3 custom=$4 mode config
  if curl -fsS --connect-timeout 1 --max-time 2 "http://127.0.0.1:$port/health" >/dev/null 2>&1; then
    echo "Port $port already serves a healthy endpoint" >&2
    return 1
  fi
  mode=stock
  if [[ "$custom" == 1 ]]; then mode=custom; fi
  config="{\"max_num_batched_tokens\":$budget,\"rmsnorm\":\"$mode\",\"max_model_len\":4096,\"dtype\":\"float16\"}"
  FLEET_CUDA_RMSNORM="$custom" "$gpu_python" -m vllm.entrypoints.openai.api_server \
    --host 127.0.0.1 --port "$port" --model "$FLEET_MODEL" --revision "$FLEET_MODEL_REVISION" \
    --max-model-len 4096 --dtype float16 --enforce-eager --enable-chunked-prefill \
    --max-num-batched-tokens "$budget" >"$directory/$role.server.log" 2>&1 &
  server=$!
  local ready=0
  for ((attempt=0; attempt<300; attempt++)); do
    if ! kill -0 "$server" 2>/dev/null; then
      echo "Server exited. Check $directory/$role.server.log" >&2
      return 1
    fi
    if curl -fsS --connect-timeout 1 --max-time 2 "http://127.0.0.1:$port/health" >/dev/null 2>&1; then
      ready=1
      break
    fi
    sleep 1
  done
  if [[ "$ready" != 1 ]]; then
    echo "Server startup timed out. Check $directory/$role.server.log" >&2
    return 1
  fi
  runner capture "$experiment" "$out/environment.json" "$directory/$role.json" \
    --endpoint "http://127.0.0.1:$port" --config "$config"
  stop_server
}

change=max_num_batched_tokens
candidate_budget=2048
candidate_custom=0
if [[ "$kind" == rmsnorm ]]; then
  command -v nvcc >/dev/null || { echo "Install a compatible CUDA toolkit with nvcc" >&2; exit 1; }
  "$gpu_python" -c 'from fleet_cuda import extension; extension()'
  change=rmsnorm
  candidate_budget=512
  candidate_custom=1
fi
for ((trial=1; trial<=trials; trial++)); do
  folder="$out/trial-$trial"
  mkdir "$folder"
  if (( trial % 2 )); then
    capture_run "$folder" baseline 512 0
    capture_run "$folder" candidate "$candidate_budget" "$candidate_custom"
  else
    capture_run "$folder" candidate "$candidate_budget" "$candidate_custom"
    capture_run "$folder" baseline 512 0
  fi
  capture_run "$folder" recovery 512 0
  runner assemble "$folder/baseline.json" "$folder/candidate.json" "$folder/comparison.json" \
    --recovery "$folder/recovery.json" --setting "$change" --source gpu >"$folder/decision.json"
  echo "Fleet import: $folder/comparison.json"
done
