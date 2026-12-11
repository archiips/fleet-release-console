"""Evaluate a matched deadline experiment for a caller-owned release target."""

import hashlib
import json
import re
from datetime import datetime
from typing import Annotated, Literal

from pydantic import (
    AwareDatetime,
    BaseModel,
    BeforeValidator,
    ConfigDict,
    Field,
    StringConstraints,
    model_validator,
)

Identifier = Annotated[str, StringConstraints(strip_whitespace=True, min_length=1, max_length=256)]
BasisPoints = Annotated[int, Field(ge=0, le=10_000)]
SchemaVersion = Annotated[int, Field(ge=1, le=1)]
RFC3339_TIMESTAMP = re.compile(
    r"[0-9]{4}-[0-9]{2}-[0-9]{2}[Tt][0-9]{2}:[0-9]{2}:[0-9]{2}"
    r"(?:\.[0-9]+)?(?:[Zz]|[+-][0-9]{2}:[0-9]{2})"
)


def require_explicit_timezone(value: object) -> object:
    if isinstance(value, datetime):
        return value
    if isinstance(value, str) and RFC3339_TIMESTAMP.fullmatch(value):
        return value
    raise ValueError("expected an RFC 3339 timestamp with an explicit time zone")


Timestamp = Annotated[AwareDatetime, BeforeValidator(require_explicit_timezone)]


class Contract(BaseModel):
    model_config = ConfigDict(extra="forbid", frozen=True)


class Target(Contract):
    release_id: Identifier
    baseline_id: Identifier
    candidate_id: Identifier


class Policy(Contract):
    schema_version: SchemaVersion = Field(strict=True)
    min_samples: Annotated[int, Field(strict=True, gt=0)]
    max_baseline_miss_bps: BasisPoints = Field(strict=True)
    max_candidate_miss_bps: BasisPoints = Field(strict=True)
    max_miss_increase_bps: BasisPoints = Field(strict=True)


class Measurement(Contract):
    artifact_id: Identifier
    workload_id: Identifier
    deadline_us: Annotated[int, Field(strict=True, gt=0)]
    started_at: Timestamp
    ended_at: Timestamp
    closed: Annotated[bool, Field(strict=True)]
    scheduled: Annotated[int, Field(strict=True, ge=0)]
    completed: Annotated[int, Field(strict=True, ge=0)]
    late: Annotated[int, Field(strict=True, ge=0)]

    @model_validator(mode="after")
    def validate_measurement(self):
        if not self.late <= self.completed <= self.scheduled:
            raise ValueError("expected late <= completed <= scheduled")
        if self.ended_at <= self.started_at:
            raise ValueError("measurement end must follow its start")
        return self

    @property
    def misses(self):
        return self.late + self.scheduled - self.completed


class Evidence(Target):
    schema_version: SchemaVersion = Field(strict=True)
    baseline: Measurement
    candidate: Measurement


Status = Literal["pass", "block", "inconclusive"]
Reason = Literal[
    "within_policy", "target_mismatch", "artifact_mismatch", "open_window",
    "unmatched_workload", "insufficient_samples", "unhealthy_baseline",
    "candidate_miss_ceiling", "miss_increase",
]


class Decision(Contract):
    schema_version: Literal[1] = 1
    status: Status
    reason: Reason
    target: Target
    policy: Policy
    baseline_scheduled: int
    candidate_scheduled: int
    baseline_misses: int | None
    candidate_misses: int | None
    policy_sha256: str
    evidence_sha256: str


def contract_digest(model: Contract) -> str:
    canonical = json.dumps(model.model_dump(mode="json"), sort_keys=True, separators=(",", ":"))
    return hashlib.sha256(canonical.encode("utf-8")).hexdigest()


def _classify(policy: Policy, evidence: Evidence, target: Target) -> tuple[Status, Reason]:
    baseline, candidate = evidence.baseline, evidence.candidate
    if (evidence.release_id, evidence.baseline_id, evidence.candidate_id) != (
        target.release_id, target.baseline_id, target.candidate_id
    ):
        return "inconclusive", "target_mismatch"
    if (baseline.artifact_id, candidate.artifact_id) != (target.baseline_id, target.candidate_id):
        return "inconclusive", "artifact_mismatch"
    if not baseline.closed or not candidate.closed:
        return "inconclusive", "open_window"
    if (baseline.workload_id, baseline.deadline_us, baseline.scheduled) != (
        candidate.workload_id, candidate.deadline_us, candidate.scheduled
    ):
        return "inconclusive", "unmatched_workload"

    offered = baseline.scheduled
    if offered < policy.min_samples:
        return "inconclusive", "insufficient_samples"
    if baseline.misses * 10_000 > policy.max_baseline_miss_bps * offered:
        return "inconclusive", "unhealthy_baseline"
    if candidate.misses * 10_000 > policy.max_candidate_miss_bps * offered:
        return "block", "candidate_miss_ceiling"
    if (candidate.misses - baseline.misses) * 10_000 > policy.max_miss_increase_bps * offered:
        return "block", "miss_increase"
    return "pass", "within_policy"


def evaluate(policy: Policy, evidence: Evidence, target: Target) -> Decision:
    """Return a deterministic decision for a target supplied independently of evidence."""
    status, reason = _classify(policy, evidence, target)
    baseline, candidate = evidence.baseline, evidence.candidate
    return Decision(
        status=status, reason=reason, target=target, policy=policy,
        baseline_scheduled=baseline.scheduled, candidate_scheduled=candidate.scheduled,
        baseline_misses=baseline.misses if baseline.closed else None,
        candidate_misses=candidate.misses if candidate.closed else None,
        policy_sha256=contract_digest(policy), evidence_sha256=contract_digest(evidence),
    )
