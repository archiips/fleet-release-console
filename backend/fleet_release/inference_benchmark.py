"""Matched streaming inference comparisons and deterministic fixture evidence."""

from hashlib import sha256
import json
import math
from typing import Literal
from uuid import uuid4

from pydantic import BaseModel, ConfigDict, Field, model_validator


class Contract(BaseModel):
    model_config = ConfigDict(extra="forbid", allow_inf_nan=False)


class Work(Contract):
    id: str = Field(min_length=1, max_length=80)
    kind: Literal["short", "long"]
    at_ms: int = Field(ge=0, le=120000)
    fixture: Literal["question", "log"]
    output_cap: int = Field(ge=2, le=1024)


class Policy(Contract):
    first_ms: float = Field(gt=0, le=120000)
    gap_ms: float = Field(gt=0, le=120000)
    max_miss_rate: float = Field(ge=0, lt=1)
    max_send_slip_ms: float = Field(gt=0, le=120000)
    min_short: int = Field(ge=1, le=500)
    min_gap_samples: int = Field(ge=1, le=500)


class Observation(Contract):
    id: str
    sent_ms: float | None = Field(default=None, ge=0, le=240000)
    chunks_ms: list[float] = Field(max_length=2048)
    end_ms: float = Field(ge=0, le=240000)
    status: Literal["complete", "timeout", "error"]
    output_tokens: int | None = Field(default=None, ge=0, le=1024)

    @model_validator(mode="after")
    def chronological(self):
        if self.sent_ms is None:
            if self.chunks_ms or self.status == "complete":
                raise ValueError("Unsent requests cannot have content or complete")
        elif not self.sent_ms <= self.end_ms or any(
            not self.sent_ms <= stamp <= self.end_ms for stamp in self.chunks_ms
        ):
            raise ValueError("Response timestamps must be within the request window")
        if self.chunks_ms != sorted(self.chunks_ms):
            raise ValueError("Chunks must be chronological")
        if self.status == "complete" and not self.chunks_ms:
            raise ValueError("Completed responses must contain text")
        return self


class Run(Contract):
    id: str = Field(min_length=1, max_length=80)
    config: dict[str, str | int | bool] = Field(min_length=1, max_length=16)
    rows: list[Observation] = Field(min_length=1, max_length=500)
    window_ms: float = Field(gt=0, le=240000)


class Comparison(Contract):
    schema_version: Literal[1]
    source: Literal["synthetic", "gpu"]
    environment: dict[str, str] = Field(min_length=1, max_length=16)
    changed_setting: Literal["max_num_batched_tokens", "rmsnorm"]
    manifest: list[Work] = Field(min_length=2, max_length=500)
    policy: Policy
    baseline: Run
    candidate: Run
    recovery: Run | None = None

    @model_validator(mode="after")
    def matched(self):
        if self.source == "gpu" and not all(
            self.environment.get(key) for key in ("gpu", "driver", "runtime", "model", "model_revision")
        ):
            raise ValueError("GPU evidence requires GPU, driver, runtime, model and model revision")
        expected = {work.id: work for work in self.manifest}
        if len(expected) != len(self.manifest) or not any(work.kind == "short" for work in self.manifest):
            raise ValueError("Manifest must contain unique requests and include short requests")
        runs = [self.baseline, self.candidate] + ([self.recovery] if self.recovery else [])
        if len({run.id for run in runs}) != len(runs):
            raise ValueError("Run IDs must be distinct")
        if self.baseline.config.keys() != self.candidate.config.keys():
            raise ValueError("Configuration fields differ")
        changed = {key for key, value in self.baseline.config.items() if value != self.candidate.config[key]}
        if changed != {self.changed_setting}:
            raise ValueError("Exactly the selected configuration setting must differ")
        if self.recovery and self.recovery.config != self.baseline.config:
            raise ValueError("Recovery must restore the baseline configuration")
        for run in runs:
            if len(run.rows) != len(expected) or {row.id for row in run.rows} != set(expected):
                raise ValueError("Every scheduled request requires one outcome")
            for row in run.rows:
                work = expected[row.id]
                if row.end_ms > run.window_ms or row.end_ms < work.at_ms or (
                    row.sent_ms is not None and row.sent_ms < work.at_ms
                ):
                    raise ValueError("Request timestamp is outside its scheduled run window")
                if row.output_tokens is not None and row.output_tokens > work.output_cap:
                    raise ValueError("Output token count exceeds manifest cap")
        return self


def p95(values):
    return sorted(values)[math.ceil(len(values) * .95) - 1] if values else None


def summarize(comparison, run):
    by_id = {row.id: row for row in run.rows}
    classes = {}
    for kind in ("short", "long"):
        requests = [item for item in comparison.manifest if item.kind == kind]
        rows = [by_id[item.id] for item in requests]
        first = {row.id: row.chunks_ms[0] - row.sent_ms for row in rows if row.chunks_ms}
        gaps = {row.id: max(b - a for a, b in zip(row.chunks_ms, row.chunks_ms[1:]))
                for row in rows if len(row.chunks_ms) >= 2}
        misses = sum(row.status != "complete" or first.get(row.id, math.inf) > comparison.policy.first_ms
                     or gaps.get(row.id, 0) > comparison.policy.gap_ms for row in rows)
        slip = [by_id[item.id].sent_ms - item.at_ms for item in requests if by_id[item.id].sent_ms is not None]
        classes[kind] = {
            "scheduled": len(rows), "completed": sum(row.status == "complete" for row in rows),
            "misses": misses, "miss_rate": misses / len(rows) if rows else None, "first_p95_ms": p95(list(first.values())),
            "scheduled_first_p95_ms": p95([by_id[item.id].chunks_ms[0] - item.at_ms
                                          for item in requests if by_id[item.id].chunks_ms]),
            "gap_p95_ms": p95(list(gaps.values())), "gap_samples": len(gaps),
            "send_slip_p95_ms": p95(slip), "unsent": len(rows) - len(slip),
        }
    tokens = [row.output_tokens for row in run.rows]
    return {"classes": classes, "requests_per_second": sum(row.status == "complete" for row in run.rows) * 1000 / run.window_ms,
            "tokens_per_second": sum(tokens) * 1000 / run.window_ms if all(value is not None for value in tokens) else None}


def evaluate(comparison):
    runs = {"baseline": comparison.baseline, "candidate": comparison.candidate}
    if comparison.recovery:
        runs["recovery"] = comparison.recovery
    summaries = {key: summarize(comparison, run) for key, run in runs.items()}
    baseline, candidate = (summaries[key]["classes"]["short"] for key in ("baseline", "candidate"))
    policy = comparison.policy

    def usable(metrics):
        return (metrics["scheduled"] >= policy.min_short and metrics["gap_samples"] >= policy.min_gap_samples
                and metrics["send_slip_p95_ms"] is not None
                and metrics["send_slip_p95_ms"] <= policy.max_send_slip_ms)

    if not all(usable(metrics) for metrics in (baseline, candidate)) or baseline["miss_rate"] > policy.max_miss_rate:
        decision = "inconclusive"
    else:
        decision = "pause" if candidate["miss_rate"] > policy.max_miss_rate else "pass"
    recovery = summaries.get("recovery", {}).get("classes", {}).get("short")
    recovery_verified = bool(decision == "pause" and recovery and usable(recovery)
                             and recovery["miss_rate"] <= policy.max_miss_rate)
    manifest_hash = sha256(json.dumps([item.model_dump() for item in comparison.manifest], sort_keys=True).encode()).hexdigest()
    return {"decision": decision, "recovery_verified": recovery_verified, "summaries": summaries,
            "manifest_sha256": manifest_hash}


def sample():
    manifest = [Work(id=f"request-{i}", kind="long" if i % 4 == 1 else "short",
                     at_ms=i * 50, fixture="log" if i % 4 == 1 else "question", output_cap=64)
                for i in range(24)]

    def run(candidate):
        rows = []
        for i, item in enumerate(manifest):
            # Keep slow short requests adjacent to long-prompt arrivals.
            pauses = candidate and i % 4 == 0
            delay = 110 if pauses else 24
            first = item.at_ms + 30
            rows.append(Observation(id=item.id, sent_ms=item.at_ms,
                                    chunks_ms=[first, first + delay, first + delay + 24],
                                    end_ms=first + delay + 25, status="complete",
                                    output_tokens=48 if item.kind == "long" and candidate else 24))
        return Run(id=uuid4().hex, config={"max_num_batched_tokens": 2048 if candidate else 512},
                   rows=rows, window_ms=1400)

    return Comparison(schema_version=1, source="synthetic", environment={"fixture": "mixed-load-v1"},
                      changed_setting="max_num_batched_tokens", manifest=manifest,
                      policy=Policy(first_ms=100, gap_ms=80, max_miss_rate=.05, max_send_slip_ms=20,
                                    min_short=12, min_gap_samples=12),
                      baseline=run(False), candidate=run(True), recovery=run(False))
