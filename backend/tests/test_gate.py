import json
from copy import deepcopy
from pathlib import Path

import pytest
from pydantic import ValidationError

from fleet_release.gate import Evidence, Policy, Target, evaluate


FIXTURES = Path(__file__).parent / "fixtures" / "gate"


@pytest.fixture
def packet():
    return json.loads((FIXTURES / "evidence-healthy.json").read_bytes())


@pytest.fixture
def policy():
    return Policy.model_validate_json((FIXTURES / "policy.json").read_bytes())


@pytest.fixture
def target():
    return Target.model_validate_json((FIXTURES / "target.json").read_bytes())


def decide(packet, policy, target):
    return evaluate(policy, Evidence.model_validate(packet), target)


def test_equal_threshold_passes_and_one_extra_late_frame_blocks(packet, policy, target):
    packet["baseline"]["late"] = 5
    packet["candidate"].update(late=8, completed=98)
    result = decide(packet, policy, target)
    assert (result.status, result.reason, result.candidate_misses) == ("pass", "within_policy", 10)
    assert len(result.evidence_sha256) == len(result.policy_sha256) == 64
    assert decide(deepcopy(packet), policy, target) == result
    packet["candidate"]["late"] += 1
    blocked = decide(packet, policy, target)
    assert (blocked.status, blocked.reason) == ("block", "candidate_miss_ceiling")
    assert blocked.evidence_sha256 != result.evidence_sha256


@pytest.mark.parametrize(("side", "changes", "reason"), [
    ("candidate", {"late": 6}, "miss_increase"),
    ("baseline", {"late": 6}, "unhealthy_baseline"),
    ("candidate", {"closed": False}, "open_window"),
    ("candidate", {"scheduled": 99, "completed": 99}, "unmatched_workload"),
    ("candidate", {"deadline_us": 11_000}, "unmatched_workload"),
    ("candidate", {"workload_id": "other"}, "unmatched_workload"),
    ("candidate", {"artifact_id": "sha:stale"}, "artifact_mismatch"),
])
def test_policy_and_evidence_reasons(packet, policy, target, side, changes, reason):
    packet[side].update(changes)
    result = decide(packet, policy, target)
    assert result.reason == reason
    assert result.status == ("block" if reason == "miss_increase" else "inconclusive")


def test_consistent_but_wrong_release_cannot_pass(packet, policy, target):
    packet.update(release_id="r2", candidate_id="sha:stale")
    packet["candidate"]["artifact_id"] = "sha:stale"
    assert decide(packet, policy, target).reason == "target_mismatch"


@pytest.mark.parametrize(("case", "status", "reason", "misses"), [
    ("healthy", "pass", "within_policy", 0),
    ("regression", "block", "candidate_miss_ceiling", 36),
    ("insufficient", "inconclusive", "insufficient_samples", 0),
])
def test_standalone_contract_fixtures(policy, target, case, status, reason, misses):
    evidence = Evidence.model_validate_json((FIXTURES / f"evidence-{case}.json").read_bytes())
    result = evaluate(policy, evidence, target)
    assert (result.status, result.reason, result.candidate_misses) == (status, reason, misses)


@pytest.mark.parametrize(("side", "baseline_misses", "candidate_misses"), [
    ("baseline", None, 0),
    ("candidate", 0, None),
])
def test_open_window_miss_count_is_unknown(packet, policy, target, side, baseline_misses, candidate_misses):
    packet[side].update(closed=False, completed=3, late=1)
    result = decide(packet, policy, target)
    assert (result.status, result.reason) == ("inconclusive", "open_window")
    assert (result.baseline_misses, result.candidate_misses) == (baseline_misses, candidate_misses)


@pytest.mark.parametrize("timestamp", [1796904000, 1796904000.0, "1796904000"])
def test_numeric_timestamps_are_rejected(packet, timestamp):
    packet["candidate"]["started_at"] = timestamp
    with pytest.raises(ValidationError) as error:
        Evidence.model_validate_json(json.dumps(packet))
    assert error.value.errors()[0]["loc"] == ("candidate", "started_at")


@pytest.mark.parametrize("changes", [
    {"late": 101}, {"completed": 101}, {"scheduled": -1},
    {"late": True}, {"deadline_us": "10000"}, {"mystery": 5},
    {"ended_at": "2026-12-10T11:59:59Z"}, {"ended_at": "2026-12-10T12:01:00"},
])
def test_invalid_evidence(packet, policy, target, changes):
    packet["candidate"].update(changes)
    with pytest.raises(ValidationError):
        decide(packet, policy, target)


@pytest.mark.parametrize("version", [0, 2, True, "1"])
def test_unsupported_schema(packet, policy, target, version):
    packet["schema_version"] = version
    with pytest.raises(ValidationError):
        decide(packet, policy, target)


def test_recovered_burst_counts_pass(policy, target):
    packet = json.loads((FIXTURES / "evidence-regression.json").read_bytes())
    packet["candidate"]["late"] = 0
    assert decide(packet, policy, target).status == "pass"
