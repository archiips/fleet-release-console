"""Capture streaming requests against a local OpenAI-compatible model server."""

import argparse
import asyncio
import json
from pathlib import Path
from time import perf_counter
from urllib.parse import urlsplit
from uuid import uuid4

import httpx

from .inference_benchmark import Comparison, Observation, Run, Work, evaluate, sample

FIXTURES = {
    "question": "In one paragraph, explain why an application might retry a failed request.",
    "log": "Summarize the repeated failure pattern in this synthetic service log:\n" + "\n".join(
        f"event {index:04} module=worker status=retry queue_depth={index % 17} reason=deadline"
        for index in range(180)
    ),
}


async def read_stream(client, model, item, elapsed, chunks):
    tokens = None
    status = "error"
    try:
        async with client.stream("POST", "/v1/chat/completions", json={
            "model": model, "messages": [{"role": "user", "content": FIXTURES[item.fixture]}],
            "stream": True, "stream_options": {"include_usage": True},
            "max_tokens": item.output_cap, "temperature": 0,
        }) as response:
            response.raise_for_status()
            async for line in response.aiter_lines():
                if not line.startswith("data:"):
                    continue
                payload = line[5:].strip()
                if payload == "[DONE]":
                    status = "complete" if chunks else "error"
                    break
                event = json.loads(payload)
                if event.get("error"):
                    break
                choices = event.get("choices", [])
                if choices and choices[0].get("delta", {}).get("content"):
                    chunks.append(elapsed())
                usage = event.get("usage")
                if usage is not None:
                    tokens = usage.get("completion_tokens")
    except (httpx.HTTPError, ValueError, TypeError, AttributeError):
        status = "error"
    return tokens, status


async def capture(client, model, manifest, config, *, timeout=20):
    clock = perf_counter()
    elapsed = lambda: (perf_counter() - clock) * 1000

    async def stream(item):
        await asyncio.sleep(max(0, (item.at_ms - elapsed()) / 1000))
        sent = elapsed()
        chunks = []
        try:
            async with asyncio.timeout(timeout):
                tokens, status = await read_stream(client, model, item, elapsed, chunks)
        except TimeoutError:
            tokens, status = None, "timeout"
        return Observation(id=item.id, sent_ms=sent, chunks_ms=chunks, end_ms=elapsed(),
                           status=status, output_tokens=tokens)

    rows = await asyncio.gather(*(stream(item) for item in manifest))
    return Run(id=uuid4().hex, config=config, rows=rows, window_ms=elapsed())


def write(path, data):
    with Path(path).open("x") as output:
        json.dump(data, output, indent=2, allow_nan=False)
        output.write("\n")


def load(path):
    return json.loads(Path(path).read_text())


async def record(args):
    endpoint = urlsplit(args.endpoint)
    if endpoint.scheme != "http" or endpoint.hostname not in {"127.0.0.1", "localhost", "::1"}:
        raise ValueError("The inference endpoint must be loopback HTTP")
    experiment = load(args.experiment)
    manifest = [Work.model_validate(row) for row in experiment["manifest"]]
    environment = load(args.environment)
    model = environment["model"]
    config = json.loads(args.config)
    async with httpx.AsyncClient(base_url=args.endpoint, trust_env=False,
                                limits=httpx.Limits(max_connections=len(manifest))) as client:
        warmup = await capture(client, model, [Work(id="warmup", kind="short", at_ms=0,
                                                 fixture="question", output_cap=8)], config)
        if warmup.rows[0].status != "complete":
            raise RuntimeError("Model warm-up failed. Check the server and model name.")
        run = await capture(client, model, manifest, config)
    write(args.output, {"experiment": experiment, "environment": environment, "run": run.model_dump()})


def main():
    cli = argparse.ArgumentParser(description=__doc__)
    commands = cli.add_subparsers(dest="task", required=True)
    fixture = commands.add_parser("fixture", help="Write a simulated comparison for the Fleet UI")
    fixture.add_argument("output")
    manifest = commands.add_parser("manifest", help="Write the mixed workload and starter policy")
    manifest.add_argument("output")
    manifest.add_argument("--short-only", action="store_true")
    run = commands.add_parser("capture", help="Record a warmed run against a loopback server")
    run.add_argument("experiment")
    run.add_argument("environment")
    run.add_argument("output")
    run.add_argument("--endpoint", default="http://127.0.0.1:8001")
    run.add_argument("--config", required=True)
    merge = commands.add_parser("assemble", help="Validate and combine capture files")
    for name in ("baseline", "candidate", "output"):
        merge.add_argument(name)
    merge.add_argument("--recovery")
    merge.add_argument("--setting", choices=("max_num_batched_tokens", "rmsnorm"), default="max_num_batched_tokens")
    merge.add_argument("--source", choices=("gpu", "synthetic"), required=True)
    args = cli.parse_args()
    try:
        if args.task == "fixture":
            write(args.output, sample().model_dump())
        elif args.task == "manifest":
            example = sample()
            write(args.output, {"manifest": [entry.model_dump() for entry in example.manifest
                                                      if not args.short_only or entry.kind == "short"],
                                "policy": example.policy.model_dump()})
        elif args.task == "capture":
            asyncio.run(record(args))
        else:
            baseline, candidate = map(load, (args.baseline, args.candidate))
            recovery = load(args.recovery) if args.recovery else None
            for other in [candidate] + ([recovery] if recovery else []):
                if any(baseline[key] != other[key] for key in ("experiment", "environment")):
                    raise ValueError("Captures use different workload, policy or environment")
            comparison = Comparison.model_validate({
                "schema_version": 1, "source": args.source, "changed_setting": args.setting,
                **baseline["experiment"], "environment": baseline["environment"],
                "baseline": baseline["run"], "candidate": candidate["run"],
                "recovery": recovery["run"] if recovery else None,
            })
            write(args.output, comparison.model_dump())
            print(json.dumps(evaluate(comparison), indent=2))
    except (ValueError, OSError, RuntimeError, KeyError) as error:
        cli.exit(1, f"{error}\n")


if __name__ == "__main__":
    main()
