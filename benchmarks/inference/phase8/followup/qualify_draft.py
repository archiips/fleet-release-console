"""Run one greedy qualification arm in a fresh vLLM process."""

import argparse
from hashlib import sha256
from importlib.metadata import version
import json
import os
from pathlib import Path
from time import perf_counter

TARGET = "Qwen/Qwen2.5-1.5B-Instruct"
TARGET_REVISION = "989aa7980e4cf806f80c7fef2b1adb7bc71aa306"
DRAFT = "Qwen/Qwen2.5-0.5B-Instruct"
DRAFT_REVISION = "7ae557604adf67be50417f59c2c2f167def9a775"


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("arm", choices=("stock", "draft"))
    parser.add_argument("output", type=Path)
    parser.add_argument("--runtime", choices=("0.15.1", "0.34.0"), default="0.34.0")
    parser.add_argument("--compact", action="store_true", help="Use the matched T4 compact settings")
    parser.add_argument("--pilot-rounds", type=int, choices=(2, 3))
    args = parser.parse_args()
    if version("vllm") != args.runtime:
        parser.error(f"Qualification requires vLLM {args.runtime}")
    if args.runtime == "0.15.1" and version("transformers") != "4.57.3":
        parser.error("vLLM 0.15.1 qualification used Transformers 4.57.3")
    if args.compact:
        os.environ["VLLM_ENABLE_V1_MULTIPROCESSING"] = "0"
    from huggingface_hub import snapshot_download
    import torch
    from vllm import LLM, SamplingParams

    if torch.cuda.device_count() != 1:
        parser.error("Expose exactly one CUDA device")
    target_snapshot = snapshot_download(TARGET, revision=TARGET_REVISION, local_files_only=True)
    speculative = None
    if args.arm == "draft":
        draft_snapshot = snapshot_download(DRAFT, revision=DRAFT_REVISION, local_files_only=True)
        speculative = {"method": "draft_model", "model": draft_snapshot, "num_speculative_tokens": 4}
    serving = ({"max_model_len": 1024, "max_num_seqs": 8, "max_num_batched_tokens": 1024,
                "gpu_memory_utilization": .48} if args.compact else
               {"max_model_len": 2048, "gpu_memory_utilization": .65})
    model = LLM(
        model=target_snapshot, tokenizer=target_snapshot,
        dtype="float16", enforce_eager=True,
        enable_prefix_caching=False, attention_backend="TRITON_ATTN", disable_log_stats=False,
        speculative_config=speculative, **serving,
    )
    prompts = ["The capital of France is", "The integers after one are", "Repeat this exactly: blue. Red."]
    params = [
        SamplingParams(temperature=0, max_tokens=8),
        SamplingParams(temperature=0, max_tokens=16),
        SamplingParams(temperature=0, max_tokens=32, stop=["."]),
    ]
    replies = [reply.outputs[0] for reply in model.generate(prompts, params, use_tqdm=False)]
    metrics = {metric.name: metric.value for metric in model.get_metrics()
               if "spec_decode" in metric.name and hasattr(metric, "value")}
    result = {
        "arm": args.arm, "target": TARGET, "target_revision": TARGET_REVISION,
        "draft": DRAFT, "draft_revision": DRAFT_REVISION,
        "runtime": {pkg: version(pkg) for pkg in ("vllm", "transformers", "torch")},
        "gpu": torch.cuda.get_device_name(), "attention": "TRITON_ATTN", "draft_width": 4 if speculative else 0,
        "serving": serving, "compact": args.compact,
        "outputs": [{"tokens": list(reply.token_ids), "finish": reply.finish_reason, "text": reply.text}
                    for reply in replies],
        "draft_metrics": metrics,
    }
    if args.pilot_rounds:
        simple, _, _ = prompts
        context = "Summarize this report. " + "A worker delayed a queued operation. " * 40
        workloads = {"light": [simple], "busy": [simple] * 8, "mixed": [simple] * 4 + [context] * 4}
        sampling = SamplingParams(temperature=0, max_tokens=32)
        result["pilot"] = []
        for name, inputs in workloads.items():
            model.generate(inputs, sampling, use_tqdm=False)
            for index in range(args.pilot_rounds):
                started = perf_counter()
                generated = model.generate(inputs, sampling, use_tqdm=False)
                elapsed = perf_counter() - started
                tokens = [list(entry.outputs[0].token_ids) for entry in generated]
                result["pilot"].append({
                    "workload": name, "round": index + 1, "seconds": elapsed,
                    "requests": len(inputs), "output_tokens": sum(map(len, tokens)),
                    "output_sha256": sha256(json.dumps(tokens).encode()).hexdigest(),
                })
    with args.output.open("x") as output:
        json.dump(result, output, indent=2)
        output.write("\n")


if __name__ == "__main__":
    main()
