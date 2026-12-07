"""Capture and assemble two-model replays using the Phase 6 streaming reader."""

import asyncio
from hashlib import sha256
import json
from uuid import uuid4

from .inference_multi import Experiment, MultiComparison, RoutedRun, RoutedWork, Trace
from .inference_runner import FIXTURES, read_stream


def prompt_digest():
    return sha256(json.dumps(FIXTURES, sort_keys=True).encode()).hexdigest()


def pilot(environment):
    manifest = []
    for index in range(24):
        kind = "long" if index in (0, 1, 2, 8, 9, 10) else "short"
        manifest.append(RoutedWork(id=f"request-{index + 1:02}", kind=kind,
                                   model=getattr(environment, kind).model, at_ms=index * 50,
                                   fixture="log" if kind == "long" else "question", output_cap=64))
    return Experiment(manifest=manifest, deadline_ms=20000, policy={
        "first_ms": 600, "gap_ms": 220, "long_ms": 5000, "short_miss_rate": .1,
        "long_miss_rate": 0, "max_dispatch_slip_ms": 50, "min_gap_samples": 12,
    })


async def replay(clients, manifest, environment, *, limit, deadline_ms):
    loop = asyncio.get_running_loop()
    epoch = loop.time()
    elapsed = lambda: (loop.time() - epoch) * 1000
    slots = asyncio.Semaphore(limit) if limit else None

    async def request(item):
        deadline = epoch + (item.at_ms + deadline_ms) / 1000
        ready = elapsed()
        sent = admitted = usage = None
        acquired = False
        chunks = []
        try:
            async with asyncio.timeout_at(deadline):
                if loop.time() >= deadline:
                    raise TimeoutError
                if slots is not None and item.kind == "long":
                    await slots.acquire()
                    acquired = True
                admitted_at = elapsed()
                if loop.time() >= deadline:
                    raise TimeoutError
                admitted = admitted_at
                sent = admitted_at
                usage, status = await read_stream(clients[item.kind], item.model, item, elapsed, chunks)
                if loop.time() >= deadline:
                    status = "timeout"
        except TimeoutError:
            status = "timeout"
        finally:
            ended = elapsed()
            if acquired:
                slots.release()
        return Trace(id=item.id, model=item.model, scheduled_ms=item.at_ms, ready_ms=ready,
                     admitted_ms=admitted, sent_ms=sent, chunks_ms=chunks, end_ms=ended,
                     status=status, output_tokens=usage)

    # Submit by scheduled arrival, with manifest order breaking ties. Semaphore
    # waiters retain that order even when an earlier waiter times out.
    tasks = {}
    async with asyncio.TaskGroup() as group:
        for item in sorted(manifest, key=lambda item: item.at_ms):
            await asyncio.sleep(max(0, (item.at_ms - elapsed()) / 1000))
            tasks[item.id] = group.create_task(request(item))
    return RoutedRun(id=uuid4().hex, config={"long_limit": limit}, environment=environment,
                     rows=[tasks[item.id].result() for item in manifest], window_ms=elapsed())


def sample_multi():
    from .inference_multi import Environment

    environment = Environment(
        gpu="Shared GPU (simulated)", driver="fixture", runtime="fixture", commit="0" * 40,
        prompt_digest=prompt_digest(),
        short={"model": "Qwen2.5-0.5B-Instruct", "revision": "0" * 40, "flags": ["fixture"]},
        long={"model": "Qwen2.5-1.5B-Instruct", "revision": "1" * 40, "flags": ["fixture"]},
    )
    experiment = pilot(environment)

    def run(role, limit):
        rows = []
        active = []
        for item in experiment.manifest:
            start = item.at_ms
            if item.kind == "long" and limit:
                active = [end for end in active if end > start]
                if len(active) == limit:
                    start = min(active)
                    active = [end for end in active if end > start]
                active.append(start + 440)
            first = start + (120 if item.kind == "long" else (65 if limit else 285))
            gap = 38 if limit or item.kind == "long" else 135
            rows.append(Trace(id=item.id, model=item.model, scheduled_ms=item.at_ms, ready_ms=item.at_ms,
                              admitted_ms=start, sent_ms=start, chunks_ms=[first, first + gap],
                              end_ms=start + 440 if item.kind == "long" else first + gap + 5,
                              status="complete", output_tokens=24))
        return RoutedRun(id=role, config={"long_limit": limit}, environment=environment,
                         rows=rows, window_ms=max(row.end_ms for row in rows))

    return MultiComparison(schema_version=2, source="synthetic", **experiment.model_dump(),
                           baseline=run("baseline", 0), candidate=run("candidate", 2), recovery=run("recovery", 0))
