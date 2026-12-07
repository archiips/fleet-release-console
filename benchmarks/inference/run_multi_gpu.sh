#!/usr/bin/env bash
set -euo pipefail

root=$(cd "$(dirname "$0")/../.." && pwd)
gpu_python="${FLEET_GPU_PYTHON:-$root/build/gpu-venv/bin/python}"
export PYTHONPATH="$root/backend${PYTHONPATH:+:$PYTHONPATH}"
cd "$root"
exec uv run --project "$root/backend" --locked python -m fleet_release.inference_gpu \
  --gpu-python "$gpu_python" "$@"
