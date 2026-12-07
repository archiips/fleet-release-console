"""Matched draft-off/on evidence using the existing inference trace contract."""

from typing import Literal

from pydantic import Field, model_validator

from .inference_benchmark import Comparison, Contract, Run, evaluate, p95


class DraftCounters(Contract):
    proposed: int = Field(gt=0)
    accepted: int = Field(ge=0)
    verification_steps: int | None = Field(default=None, ge=0)

    @model_validator(mode="after")
    def possible(self):
        if self.accepted > self.proposed:
            raise ValueError("Accepted tokens exceed proposed tokens")
        return self


class DraftRun(Run):
    environment: dict[str, str]
    counters: DraftCounters | None = None
    peak_vram_mib: int | None = Field(default=None, gt=0)


class DraftComparison(Comparison):
    schema_version: Literal[3]
    changed_setting: Literal["draft_width"]
    workload: Literal["light", "busy", "mixed"]
    min_improvement_ms: float = Field(gt=0)
    output_checks_passed: bool
    baseline: DraftRun
    candidate: DraftRun
    recovery: DraftRun | None = None

    @model_validator(mode="after")
    def draft_only(self):
        if self.baseline.config != {"draft_width": 0} or self.candidate.config not in (
            {"draft_width": 2}, {"draft_width": 4}, {"draft_width": 8},
        ):
            raise ValueError("Expected draft disabled and a supported candidate width")
        for run in (self.baseline, self.candidate, self.recovery):
            if run and run.environment != self.environment:
                raise ValueError("Run fingerprints differ")
        if self.baseline.counters or self.recovery and self.recovery.counters:
            raise ValueError("Stock decoding cannot report drafting")
        if self.source == "gpu":
            for key in ("tokenizer_revision", "draft_model", "draft_revision", "attention", "target_precision"):
                if not self.environment.get(key):
                    raise ValueError(f"Missing serving fingerprint: {key}")
        return self


def evaluate_draft(comparison):
    result = evaluate(comparison)
    policy = comparison.policy
    for role, summary in result["summaries"].items():
        run = getattr(comparison, role)
        rows = {row.id: row for row in run.rows}
        for kind, metrics in summary["classes"].items():
            workload = [item for item in comparison.manifest if item.kind == kind]
            first = [rows[item.id].chunks_ms[0] - item.at_ms for item in workload if rows[item.id].chunks_ms]
            completed = [rows[item.id].end_ms - item.at_ms for item in workload if rows[item.id].status == "complete"]
            metrics["first_samples"] = len(first)
            metrics["completion_samples"] = len(completed)
            metrics["completion_p95_ms"] = p95(completed)
            misses = 0
            for item in workload:
                row = rows[item.id]
                largest_gap = max((b - a for a, b in zip(row.chunks_ms, row.chunks_ms[1:])), default=0)
                misses += (row.status != "complete" or row.chunks_ms[0] - item.at_ms > policy.first_ms
                           or largest_gap > policy.gap_ms)
            metrics["misses"] = misses
            metrics["miss_rate"] = misses / len(workload) if workload else None
        summary["draft_acceptance"] = run.counters.accepted / run.counters.proposed if run.counters else None
        summary["peak_vram_mib"] = run.peak_vram_mib
    def healthy(role):
        short = result["summaries"][role]["classes"]["short"]
        return short["miss_rate"] <= policy.max_miss_rate

    if not healthy("baseline"):
        result.update(decision="inconclusive", recovery_verified=False)
    elif result["decision"] == "pass" and not healthy("candidate"):
        result.update(decision="pause", recovery_verified=False)
    if comparison.recovery and not healthy("recovery"):
        result["recovery_verified"] = False
    if not comparison.output_checks_passed or comparison.source == "gpu" and not comparison.candidate.counters:
        result.update(decision="inconclusive", recovery_verified=False)
    return result


def evaluate_repetitions(comparisons):
    if len(comparisons) < 5:
        raise ValueError("At least five pairs are needed")
    first = comparisons[0]
    fixed = ("workload", "environment", "policy", "manifest", "min_improvement_ms", "source")
    if any(any(getattr(pair, key) != getattr(first, key) for key in fixed) or
           pair.candidate.config != first.candidate.config for pair in comparisons):
        raise ValueError("Repetitions must share a single frozen experiment")
    ids = [run.id for pair in comparisons for run in (pair.baseline, pair.candidate, pair.recovery) if run]
    if len(ids) != len(set(ids)):
        raise ValueError("Repetitions reused an existing capture")
    results = [evaluate_draft(pair) for pair in comparisons]
    improvement = {}
    for metric in ("scheduled_first_p95_ms", "gap_p95_ms"):
        stock, draft = (
            [row["summaries"][role]["classes"]["short"][metric] for row in results]
            for role in ("baseline", "candidate")
        )
        improvement[metric] = (
            all(row["decision"] == "pass" for row in results) and None not in stock + draft
            and min(stock) - max(draft) >= first.min_improvement_ms
        )
    return {"trials": results, "speedup": improvement}
