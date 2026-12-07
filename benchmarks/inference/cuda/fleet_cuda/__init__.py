"""Optional inference-worker hook for the pinned vLLM RMSNorm implementation."""

from functools import lru_cache
from importlib.metadata import version
import os
from pathlib import Path


@lru_cache(maxsize=1)
def extension():
    from torch.utils.cpp_extension import load

    return load("fleet_rmsnorm_cuda", [str(Path(__file__).with_name("rmsnorm.cu"))],
                extra_cuda_cflags=["-O3", "-lineinfo"])


def register():
    if os.environ.get("FLEET_CUDA_RMSNORM") != "1":
        return
    if version("vllm") != "0.10.2":
        raise RuntimeError("Fleet's serving hook targets vLLM 0.10.2")
    from vllm.model_executor.layers import layernorm

    stock = layernorm.rms_norm
    if getattr(stock, "_fleet_cuda_hook", False):
        return

    def replacement(x, weight, epsilon):
        if not (x.is_cuda and weight.is_cuda and x.is_contiguous() and weight.is_contiguous()
                and x.dtype == weight.dtype and x.ndim and weight.ndim == 1):
            return stock(x, weight, epsilon)
        return extension().rmsnorm(x, weight, epsilon)

    replacement._fleet_cuda_hook = True
    layernorm.rms_norm = replacement
