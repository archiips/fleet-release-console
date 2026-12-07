"""Check numerical equivalence and record stock/custom GPU event timings."""

import argparse
import json
from pathlib import Path
import statistics

import torch
from vllm.model_executor.layers.layernorm import rms_norm as stock

from fleet_cuda import extension


def timings(function, x, weight, repeats):
    for _ in range(20):
        function(x, weight, 1e-6)
    start, end = torch.cuda.Event(enable_timing=True), torch.cuda.Event(enable_timing=True)
    samples = []
    for _ in range(5):
        start.record()
        for _ in range(repeats):
            function(x, weight, 1e-6)
        end.record()
        end.synchronize()
        samples.append(start.elapsed_time(end) * 1000 / repeats)
    return {"us_samples": samples, "median_us": statistics.median(samples)}


@torch.inference_mode()
def main():
    cli = argparse.ArgumentParser(description=__doc__)
    cli.add_argument("output", type=Path)
    args = cli.parse_args()
    if not torch.cuda.is_available():
        cli.error("This check requires a CUDA-capable GPU")
    torch.manual_seed(42)
    custom = extension().rmsnorm
    results = []
    for dtype, tolerance in [(torch.float32, 1e-5), (torch.float16, 3e-3), (torch.bfloat16, 3e-2)]:
        for rows, width in ((1, 1024), (16, 1536), (128, 2048), (7, 1031)):
            x = torch.randn(rows, width, device="cuda", dtype=dtype)
            weights = torch.randn(width, device="cuda", dtype=dtype)
            reference = (x.float() * (x.float().square().mean(-1, keepdim=True) + 1e-6).rsqrt()).to(dtype) * weights
            torch.testing.assert_close(custom(x, weights, 1e-6), reference, atol=tolerance, rtol=tolerance)
            if width == 1031:
                continue  # Exercise a partial block without assuming stock alignment support.
            torch.testing.assert_close(custom(x, weights, 1e-6), stock(x, weights, 1e-6),
                                       atol=tolerance, rtol=tolerance)
            results.append({"dtype": str(dtype), "rows": rows, "width": width,
                            "stock": timings(stock, x, weights, 200),
                            "custom": timings(custom, x, weights, 200)})
    with args.output.open("x") as output:
        json.dump({"gpu": torch.cuda.get_device_name(), "torch": torch.__version__,
                   "cuda": torch.version.cuda, "results": results}, output, indent=2)


if __name__ == "__main__":
    main()
