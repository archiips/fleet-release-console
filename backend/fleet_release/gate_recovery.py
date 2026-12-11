"""Verify deadline health after a deployer has restored a blocked release's baseline."""

from typing import Literal

from pydantic import Field

from .gate import (
    Contract,
    Decision,
    Evidence,
    Identifier,
    Measurement,
    SchemaVersion,
    Target,
    Timestamp,
    contract_digest,
    evaluate,
)


class PromotionReport(Decision):
    evaluator_version: Identifier


class RollbackIdentity(Contract):
    schema_version: SchemaVersion = Field(strict=True)
    release_id: Identifier
    rollback_id: Identifier


class RollbackTarget(RollbackIdentity):
    restored_id: Identifier
    completed_at: Timestamp


class RecoveryEvidence(RollbackIdentity):
    measurement: Measurement


RecoveryStatus = Literal["recovered", "failed", "inconclusive"]
RecoveryReason = Literal[
    "within_policy", "recovery_target_mismatch", "wrong_restored_artifact", "stale_window",
    "open_window", "unmatched_workload", "insufficient_samples", "recovery_miss_ceiling",
]


class RecoveryDecision(Contract):
    schema_version: Literal[1] = 1
    kind: Literal["recovery"] = "recovery"
    status: RecoveryStatus
    reason: RecoveryReason
    blocked_target: Target
    rollback_target: RollbackTarget
    blocked_decision_sha256: str
    recovery_evidence_sha256: str
    policy_sha256: str
    min_samples: int
    max_miss_bps: int
    scheduled: int
    misses: int | None


def _classify_recovery(
    blocked: Decision, blocked_evidence: Evidence, target: RollbackTarget, evidence: RecoveryEvidence,
) -> tuple[RecoveryStatus, RecoveryReason]:
    measurement = evidence.measurement
    baseline = blocked_evidence.baseline
    if (target.release_id, target.rollback_id) != (evidence.release_id, evidence.rollback_id):
        return "inconclusive", "recovery_target_mismatch"
    if target.release_id != blocked.target.release_id:
        return "inconclusive", "recovery_target_mismatch"
    if target.restored_id != blocked.target.baseline_id or measurement.artifact_id != target.restored_id:
        return "failed", "wrong_restored_artifact"
    if not measurement.closed:
        return "inconclusive", "open_window"

    prior_end = max(baseline.ended_at, blocked_evidence.candidate.ended_at)
    if target.completed_at < prior_end or measurement.started_at < target.completed_at:
        return "inconclusive", "stale_window"
    if (measurement.workload_id, measurement.deadline_us) != (baseline.workload_id, baseline.deadline_us):
        return "inconclusive", "unmatched_workload"
    if measurement.scheduled < blocked.policy.min_samples:
        return "inconclusive", "insufficient_samples"
    if measurement.misses * 10_000 > blocked.policy.max_baseline_miss_bps * measurement.scheduled:
        return "failed", "recovery_miss_ceiling"
    return "recovered", "within_policy"


def evaluate_recovery(
    blocked: PromotionReport, blocked_evidence: Evidence, target: RollbackTarget, evidence: RecoveryEvidence,
) -> RecoveryDecision:
    """Reproduce the block before evaluating evidence for a separate rollback operation."""
    original = evaluate(blocked.policy, blocked_evidence, blocked.target)
    if original.status != "block" or original.model_dump() != blocked.model_dump(exclude={"evaluator_version"}):
        raise ValueError("blocked decision does not match the original evaluation")

    status, reason = _classify_recovery(original, blocked_evidence, target, evidence)
    measurement = evidence.measurement
    return RecoveryDecision(
        status=status,
        reason=reason,
        blocked_target=original.target,
        rollback_target=target,
        blocked_decision_sha256=contract_digest(blocked),
        recovery_evidence_sha256=contract_digest(evidence),
        policy_sha256=original.policy_sha256,
        min_samples=original.policy.min_samples,
        max_miss_bps=original.policy.max_baseline_miss_bps,
        scheduled=measurement.scheduled,
        misses=measurement.misses if measurement.closed else None,
    )
