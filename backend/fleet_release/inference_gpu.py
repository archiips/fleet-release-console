"""Qualify and replay two loopback vLLM servers on one CUDA device."""

import argparse
import asyncio
from contextlib import AsyncExitStack, asynccontextmanager
from hashlib import sha256
import json
import os
from pathlib import Path
import signal
import socket
import subprocess

import httpx

from .inference_multi import Environment, Experiment, MultiComparison, evaluate_multi, summarize_multi
from .inference_replay import pilot, prompt_digest, replay
from .inference_runner import load, write


def gpu_info(fields):
    values = subprocess.check_output(
        ["nvidia-smi", f"--query-gpu={fields}", "--format=csv,noheader,nounits"], text=True
    ).strip().splitlines()
    if len(values) != 1:
        raise RuntimeError("The launcher requires one GPU visible to nvidia-smi")
    return [value.strip() for value in values[0].split(",")]


def environment(args):
    runtime = subprocess.check_output([args.gpu_python, "-c", """
from importlib.metadata import version
import json
import torch
if version('vllm') != '0.10.2' or version('transformers') != '4.57.3' or torch.cuda.device_count() != 1:
    raise SystemExit('Use vLLM 0.10.2 and Transformers 4.57.3 with one CUDA device')
print(json.dumps(dict(vllm=version('vllm'), transformers=version('transformers'),
                      torch=torch.__version__, cuda=torch.version.cuda,
                      attention='TRITON_ATTN_VLLM_V1', rmsnorm='stock', engine='V1')))
"""], text=True).strip()
    gpu, driver, total = gpu_info("name,driver_version,memory.total")
    commit = subprocess.check_output(["git", "rev-parse", "HEAD"], text=True).strip()

    def route(model, revision, port, fraction):
        return {"model": model, "revision": revision, "flags": [
            "--host", "127.0.0.1", "--port", str(port), "--model", model, "--revision", revision,
            "--max-model-len", "4096", "--dtype", "float16", "--enforce-eager",
            "--no-enable-prefix-caching", "--enable-chunked-prefill", "--max-num-batched-tokens", "2048",
            "--gpu-memory-utilization", str(fraction),
        ]}

    return Environment(gpu=gpu, driver=driver, runtime=runtime, commit=commit, prompt_digest=prompt_digest(),
                       short=route(args.short_model, args.short_revision, 8001, .30),
                       long=route(args.long_model, args.long_revision, 8002, .45)), int(total)


@asynccontextmanager
async def server(args, route, directory, kind):
    flags = route.flags
    port = int(flags[flags.index("--port") + 1])
    with socket.socket() as probe:
        probe.setsockopt(socket.SOL_SOCKET, socket.SO_REUSEADDR, 1)
        probe.bind(("127.0.0.1", port))
    with (directory / f"{kind}.server.log").open("x") as log:
        process = await asyncio.create_subprocess_exec(
            args.gpu_python, "-m", "vllm.entrypoints.openai.api_server", *flags,
            env={**os.environ, "VLLM_USE_V1": "1", "VLLM_ATTENTION_BACKEND": "TRITON_ATTN_VLLM_V1",
                 "FLEET_CUDA_RMSNORM": "0"},
            stdout=log, stderr=log, start_new_session=True,
        )
        try:
            async with httpx.AsyncClient(base_url=f"http://127.0.0.1:{port}", trust_env=False,
                                        timeout=None, limits=httpx.Limits(max_connections=500)) as client:
                async with asyncio.timeout(300):
                    while True:
                        if process.returncode is not None:
                            raise RuntimeError(f"{kind} server exited during startup. See {log.name}")
                        try:
                            health = await client.get("/health", timeout=1)
                            if health.is_success:
                                models = await client.get("/v1/models", timeout=2)
                                models.raise_for_status()
                                if route.model not in {entry["id"] for entry in models.json()["data"]}:
                                    raise RuntimeError(f"{kind} server returned a different model")
                                break
                        except httpx.TransportError:
                            pass
                        await asyncio.sleep(1)
                yield client, process
        finally:
            try:
                os.killpg(process.pid, signal.SIGTERM)
            except ProcessLookupError:
                pass
            try:
                await asyncio.wait_for(process.wait(), 15)
            except TimeoutError:
                pass
            # Also reap workers left in the process group after the parent exits.
            try:
                os.killpg(process.pid, signal.SIGKILL)
            except ProcessLookupError:
                pass
            await process.wait()


async def capture(args, env, experiment, directory, kinds, limit):
    directory.mkdir()
    readings = []
    stop = asyncio.Event()

    async def monitor():
        while not stop.is_set():
            readings.append(int((await asyncio.to_thread(gpu_info, "memory.used"))[0]))
            try:
                await asyncio.wait_for(stop.wait(), .25)
            except TimeoutError:
                continue

    async with AsyncExitStack() as stack:
        task = asyncio.create_task(monitor())

        async def finish_monitor():
            stop.set()
            await task
            write(directory / "vram-mib.json", readings)

        stack.push_async_callback(finish_monitor)
        servers = {kind: await stack.enter_async_context(server(args, getattr(env, kind), directory, kind))
                   for kind in kinds}
        clients = {kind: pair[0] for kind, pair in servers.items()}
        workload = [item for item in experiment.manifest if item.kind in kinds]
        warmup = [next(item for item in workload if item.kind == kind).model_copy(update={"at_ms": 0})
                  for kind in kinds]
        warm = await replay(clients, warmup, env, limit=0, deadline_ms=experiment.deadline_ms)
        write(directory / "warmup.json", warm.model_dump())
        if any(row.status != "complete" for row in warm.rows):
            raise RuntimeError(f"Warm-up failed. See {directory}")
        run = await replay(clients, workload, env, limit=limit, deadline_ms=experiment.deadline_ms)
        for kind, (client, process) in servers.items():
            try:
                (await client.get("/health", timeout=2)).raise_for_status()
            except httpx.HTTPError:
                run.server_failures.append(kind)
            else:
                if process.returncode is not None:
                    run.server_failures.append(kind)
    run.peak_vram_mib = max(readings)
    write(directory / "run.json", run.model_dump())
    return run


async def execute(args):
    env, total = environment(args)
    out = Path(args.output)
    manifest_path = args.experiment or args.pilot_experiment
    experiment = Experiment.model_validate(load(manifest_path)) if manifest_path else pilot(env)
    if any(item.model != getattr(env, item.kind).model for item in experiment.manifest):
        raise ValueError("The workload model IDs must match server routes")
    out.mkdir()
    write(out / "environment.json", env.model_dump())
    write(out / "experiment.json", experiment.model_dump())
    backend = Path(__file__).resolve().parent
    sources = {path.name: sha256(path.read_bytes()).hexdigest()
               for path in sorted(backend.glob("inference*.py"))}
    write(out / "source-sha256.json", sources)
    both = ("short", "long")
    if not args.experiment:
        for name, kinds in (("short-alone", ("short",)), ("long-alone", ("long",)), ("dual-baseline", both)):
            run = await capture(args, env, experiment, out / name, kinds, 0)
            if run.server_failures or any(row.status != "complete" for row in run.rows):
                raise RuntimeError(f"Qualification failed in {name}")
            if run.peak_vram_mib >= total * .95:
                raise RuntimeError(f"Qualification lacks VRAM headroom in {name}")
        write(out / "pilot-summary.json", summarize_multi(experiment,
              type(run).model_validate(load(out / "dual-baseline" / "run.json"))))
        return
    qualified = Path(args.qualification)
    if Environment.model_validate(load(qualified / "environment.json")) != env:
        raise ValueError("Qualification environment must match the measured experiment")
    if load(qualified / "source-sha256.json") != sources:
        raise ValueError("Qualification and comparison must use identical capture code")
    if not (qualified / "pilot-summary.json").is_file():
        raise ValueError("A successful qualification is required")
    comparisons = []
    for index in range(5):
        trial = out / f"trial-{index + 1}"
        trial.mkdir()
        roles = ("baseline", "candidate") if index % 2 == 0 else ("candidate", "baseline")
        runs = {}
        for role in (*roles, "recovery"):
            runs[role] = await capture(args, env, experiment, trial / role, both, 2 if role == "candidate" else 0)
        comparison = MultiComparison(schema_version=2, source="gpu", **experiment.model_dump(), **runs)
        write(trial / "comparison.json", comparison.model_dump())
        evaluation = evaluate_multi(comparison)
        write(trial / "decision.json", evaluation)
        comparisons.append(evaluation)
    evidence = {}
    for metric in ("scheduled_first_p95_ms", "gap_p95_ms"):
        values = {role: [item["summaries"][role]["classes"]["short"][metric] for item in comparisons]
                  for role in ("baseline", "candidate")}
        bounds = {role: [min(samples), max(samples)] if None not in samples else None
                  for role, samples in values.items()}
        evidence[metric] = {
            "per_trial_ms": values, "range_ms": bounds,
            "improved_beyond_baseline_range": bool(
                all(item["decision"] == "pass" for item in comparisons)
                and bounds["baseline"] and bounds["candidate"]
                and bounds["candidate"][1] < bounds["baseline"][0]
            ),
        }
    decisions = [item["decision"] for item in comparisons]
    write(out / "summary.json", {"trials": comparisons, "short_latency": evidence,
                                "decision": decisions[0] if len(set(decisions)) == 1 else "inconclusive",
                                "recovery_verified": all(item["recovery_verified"] for item in comparisons)})


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("output")
    parser.add_argument("--gpu-python", required=True)
    parser.add_argument("--short-model", default="Qwen/Qwen2.5-0.5B-Instruct")
    parser.add_argument("--long-model", default="Qwen/Qwen2.5-1.5B-Instruct")
    parser.add_argument("--short-revision", required=True)
    parser.add_argument("--long-revision", required=True)
    workload = parser.add_mutually_exclusive_group()
    workload.add_argument("--experiment", help="Frozen post-pilot workload and targets")
    workload.add_argument("--pilot-experiment", help="Custom workload for qualification only")
    parser.add_argument("--qualification", help="Successful qualification output directory")
    args = parser.parse_args()
    if bool(args.experiment) != bool(args.qualification):
        parser.error("--experiment and --qualification must be supplied together")
    try:
        async def run():
            loop = asyncio.get_running_loop()
            task = asyncio.current_task()
            loop.add_signal_handler(signal.SIGTERM, task.cancel)
            await execute(args)

        asyncio.run(run())
    except (KeyboardInterrupt, asyncio.CancelledError):
        parser.exit(130, "Capture interrupted\n")
    except (OSError, ValueError, RuntimeError, TimeoutError, subprocess.CalledProcessError) as error:
        parser.exit(1, f"{error}\n")


if __name__ == "__main__":
    main()
