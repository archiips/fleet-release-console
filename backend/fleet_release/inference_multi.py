"""Version 2 evidence for two models sharing one GPU."""

from hashlib import sha256
from typing import Literal

from pydantic import Field, model_validator

from .inference_benchmark import Contract, Observation, Work, p95


class Route(Contract):
    model: str = Field(min_length=1, max_length=180)
    revision: str = Field(pattern=r"^[a-f0-9]{40}$")
    flags: list[str] = Field(min_length=1, max_length=60)


class Environment(Contract):
    gpu: str = Field(min_length=1)
    driver: str = Field(min_length=1)
    runtime: str = Field(min_length=1)
    commit: str = Field(pattern=r"^[a-f0-9]{40}$")
    prompt_digest: str = Field(pattern=r"^[a-f0-9]{64}$")
    short: Route
    long: Route

    @model_validator(mode="after")
    def distinct_models(self):
        if self.short.model == self.long.model:
            raise ValueError("Routes must use distinct models")
        return self


class RoutedWork(Work):
    model: str = Field(min_length=1, max_length=180)


class Targets(Contract):
    first_ms: float = Field(gt=0, le=120000)
    gap_ms: float = Field(gt=0, le=120000)
    long_ms: float = Field(gt=0, le=120000)
    short_miss_rate: float = Field(ge=0, lt=1)
    long_miss_rate: float = Field(ge=0, lt=1)
    max_dispatch_slip_ms: float = Field(gt=0, le=120000)
    min_gap_samples: int = Field(ge=1, le=500)


class Experiment(Contract):
    manifest: list[RoutedWork] = Field(min_length=2, max_length=500)
    policy: Targets
    deadline_ms: int = Field(gt=0, le=110000)

    @model_validator(mode="after")
    def workload(self):
        if len({item.id for item in self.manifest}) != len(self.manifest):
            raise ValueError("Duplicate request IDs")
        if {item.kind for item in self.manifest} != {"short", "long"}:
            raise ValueError("Both workload classes are required")
        if self.policy.min_gap_samples > sum(item.kind == "short" for item in self.manifest):
            raise ValueError("Gap sample target exceeds short request count")
        return self


class Trace(Observation):
    model: str
    scheduled_ms: int = Field(ge=0, le=120000)
    ready_ms: float = Field(ge=0, le=240000)
    admitted_ms: float | None = Field(ge=0, le=240000)
    status: Literal["complete", "timeout", "error", "cancelled"]

    @model_validator(mode="after")
    def admission(self):
        if not self.scheduled_ms <= self.ready_ms <= self.end_ms:
            raise ValueError("Invalid dispatch time")
        if (self.admitted_ms is None) != (self.sent_ms is None):
            raise ValueError("Admission and send must both be present for sent requests")
        if self.sent_ms is not None and not self.ready_ms <= self.admitted_ms <= self.sent_ms:
            raise ValueError("Invalid admission time")
        if self.sent_ms is None and self.output_tokens is not None:
            raise ValueError("Unsent requests cannot have usage")
        return self


class RoutedRun(Contract):
    id: str = Field(min_length=1, max_length=80)
    config: dict[Literal["long_limit"], Literal[0, 2]]
    environment: Environment
    rows: list[Trace] = Field(min_length=1, max_length=500)
    window_ms: float = Field(gt=0, le=240000)
    peak_vram_mib: int | None = Field(default=None, ge=0)
    server_failures: list[str] = Field(default_factory=list, max_length=2)


class MultiComparison(Experiment):
    schema_version: Literal[2]
    source: Literal["synthetic", "gpu"]
    changed_setting: Literal["long_limit"] = "long_limit"
    baseline: RoutedRun
    candidate: RoutedRun
    recovery: RoutedRun | None = None

    @model_validator(mode="after")
    def matched(self):
        runs = [self.baseline, self.candidate] + ([self.recovery] if self.recovery else [])
        if len({run.id for run in runs}) != len(runs):
            raise ValueError("Run IDs must be distinct")
        expected = {item.id: item for item in self.manifest}
        order = {item.id: index for index, item in enumerate(self.manifest)}
        for run, limit in zip(runs, (0, 2, 0)):
            if run.environment != self.baseline.environment or run.config != {"long_limit": limit}:
                raise ValueError("Environment must match and only long admission may change")
            if self.source == "gpu" and run.peak_vram_mib is None:
                raise ValueError("GPU evidence requires sampled peak VRAM")
            if len(run.rows) != len(expected) or {row.id for row in run.rows} != set(expected):
                raise ValueError("Every scheduled request requires one outcome")
            long_rows = []
            for row in run.rows:
                item = expected[row.id]
                deadline = item.at_ms + self.deadline_ms
                route = getattr(run.environment, item.kind)
                if row.model != item.model or row.model != route.model or row.scheduled_ms != item.at_ms:
                    raise ValueError("Trace route or scheduled arrival differs from manifest")
                if row.end_ms > run.window_ms or (
                    row.output_tokens is not None and row.output_tokens > item.output_cap
                ):
                    raise ValueError("Trace exceeds run bounds or output cap")
                if (row.sent_ms is not None and row.sent_ms >= deadline
                    or row.status == "complete" and row.end_ms > deadline
                    or row.status == "timeout" and row.end_ms < deadline
                    or row.sent_ms is None and row.status not in {"timeout", "cancelled"}):
                    raise ValueError("Trace violates the whole-request deadline")
                if item.kind == "long" and row.admitted_ms is not None:
                    long_rows.append(row)
            if limit:
                fifo = sorted(long_rows, key=lambda row: (row.scheduled_ms, order[row.id]))
                if any(a.admitted_ms > b.admitted_ms for a, b in zip(fifo, fifo[1:])):
                    raise ValueError("Long admissions must follow FIFO order")
                active = []
                for row in fifo:
                    active = [end for end in active if end > row.admitted_ms]
                    if len(active) >= limit:
                        raise ValueError("Long admissions exceed the concurrency limit")
                    active.append(row.end_ms)
        return self


def summarize_multi(comparison, run):
    classes = {}
    model_rates = {}
    for kind in ("short", "long"):
        route = getattr(run.environment, kind)
        rows = [row for row in run.rows if row.model == route.model]
        complete = [row for row in rows if row.status == "complete"]
        first = {row.id: row.chunks_ms[0] - row.scheduled_ms for row in rows if row.chunks_ms}
        gaps = {row.id: max(b - a for a, b in zip(row.chunks_ms, row.chunks_ms[1:]))
                for row in rows if len(row.chunks_ms) >= 2}
        sent = [row for row in rows if row.sent_ms is not None]
        if kind == "short":
            misses = sum(row.status != "complete" or first[row.id] > comparison.policy.first_ms
                         or gaps.get(row.id, 0) > comparison.policy.gap_ms for row in rows)
        else:
            misses = sum(row.status != "complete" or row.end_ms - row.scheduled_ms > comparison.policy.long_ms
                         for row in rows)
        lengths = [row.output_tokens for row in rows if row.output_tokens is not None]
        model_rates[route.model] = {
            "tokens_per_second": sum(lengths) * 1000 / run.window_ms if lengths else None,
            "output_lengths": lengths,
        }
        classes[kind] = {
            "scheduled": len(rows), "completed": len(complete), "failed": len(rows) - len(complete),
            "misses": misses, "miss_rate": misses / len(rows),
            "scheduled_first_p95_ms": p95(list(first.values())), "first_samples": len(first),
            "first_p95_ms": p95([row.chunks_ms[0] - row.sent_ms for row in sent if row.chunks_ms]),
            "gap_p95_ms": p95(list(gaps.values())), "gap_samples": len(gaps),
            "scheduled_send_p95_ms": p95([row.sent_ms - row.scheduled_ms for row in sent]),
            "send_samples": len(sent),
            "completion_p95_ms": p95([row.end_ms - row.scheduled_ms for row in complete]),
            "completion_samples": len(complete),
            "dispatch_slip_p95_ms": p95([row.ready_ms - row.scheduled_ms for row in rows]),
        }
    return {
        "classes": classes, "models": model_rates, "tokens_per_second": None,
        "requests_per_second": sum(c["completed"] for c in classes.values()) * 1000 / run.window_ms,
        "server_failures": run.server_failures, "peak_vram_mib": run.peak_vram_mib,
    }


def evaluate_multi(comparison):
    runs = {"baseline": comparison.baseline, "candidate": comparison.candidate}
    if comparison.recovery:
        runs["recovery"] = comparison.recovery
    summaries = {role: summarize_multi(comparison, run) for role, run in runs.items()}
    policy = comparison.policy

    def usable(summary):
        return all(c["dispatch_slip_p95_ms"] <= policy.max_dispatch_slip_ms
                   for c in summary["classes"].values())

    def within(summary):
        return (not summary["server_failures"]
                and summary["classes"]["short"]["miss_rate"] <= policy.short_miss_rate
                and summary["classes"]["long"]["miss_rate"] <= policy.long_miss_rate)

    def enough(summary):
        return summary["classes"]["short"]["gap_samples"] >= policy.min_gap_samples

    baseline, candidate = summaries["baseline"], summaries["candidate"]
    if not (usable(baseline) and within(baseline) and enough(baseline) and usable(candidate)):
        decision, reason = "inconclusive", "Baseline health or dispatch quality is insufficient."
    elif not within(candidate):
        decision, reason = "pause", "The candidate exceeded a class miss budget or a server failed."
    elif not enough(candidate):
        decision, reason = "inconclusive", "Too few short replies had measurable streaming gaps."
    else:
        decision, reason = "pass", "Both request classes met their miss budgets."
    recovery = summaries.get("recovery")
    return {"decision": decision, "reason": reason, "summaries": summaries,
            "recovery_verified": bool(recovery and usable(recovery) and within(recovery) and enough(recovery)),
            "manifest_sha256": sha256(Experiment.model_validate(
                comparison.model_dump(include={"manifest", "policy", "deadline_ms"})
            ).model_dump_json().encode()).hexdigest()}
