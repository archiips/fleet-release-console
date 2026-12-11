from copy import deepcopy

import pytest

from fleet_release.gate import Policy, Target, evaluate
from fleet_release.host_gate_adapter import adapt_host_report


@pytest.fixture
def report():
    return {
        "host_timing": True,
        "scenarios": {"burst": [{
            "trial": 1,
            "deadlines_us": [10000],
            "windows": {
                "immediate": {"started_at": "2026-12-10T12:00:00Z", "ended_at": "2026-12-10T12:00:01Z"},
                "batched": {"started_at": "2026-12-10T12:00:01Z", "ended_at": "2026-12-10T12:00:02Z"},
            },
            "baseline": {"scheduled": 84, "completed": 84, "late": 0, "miss_rate": 0},
            "candidate": {"scheduled": 84, "completed": 80, "late": 32, "miss_rate": 36 / 84},
        }]},
    }


@pytest.fixture
def observed():
    return Target(release_id="release-42", baseline_id="old-config", candidate_id="new-config")


def test_adapter_preserves_trial_counts_and_uses_independent_target(report, observed):
    evidence = adapt_host_report(report, observed, "arrivals-v1", "burst", 1)
    assert evidence.baseline.deadline_us == evidence.candidate.deadline_us == 10000
    assert evidence.candidate.started_at == evidence.baseline.ended_at
    assert evidence.candidate.workload_id == evidence.baseline.workload_id == "arrivals-v1:burst:host"
    assert (evidence.candidate.scheduled, evidence.candidate.completed, evidence.candidate.late) == (84, 80, 32)
    policy = Policy(schema_version=1, min_samples=20, max_baseline_miss_bps=500,
                    max_candidate_miss_bps=1000, max_miss_increase_bps=500)
    result = evaluate(policy, evidence, observed)
    assert (result.status, result.reason, result.candidate_misses) == ("block", "candidate_miss_ceiling", 36)
    stale = adapt_host_report(report, observed.model_copy(update={"candidate_id": "stale-config"}),
                              "arrivals-v1", "burst", 1)
    assert evaluate(policy, stale, observed).reason == "target_mismatch"


def test_adapter_distinguishes_scripted_from_measured_workload(report, observed):
    fixture = deepcopy(report)
    fixture["host_timing"] = False
    evidence = adapt_host_report(fixture, observed, "arrivals-v1", "burst", 1)
    assert evidence.candidate.workload_id == "arrivals-v1:burst:scripted"


@pytest.mark.parametrize("deadlines", [None, [], [10000, 20000]])
def test_adapter_requires_recorded_common_deadline(report, observed, deadlines):
    pair = report["scenarios"]["burst"][0]
    pair["deadlines_us"] = deadlines
    with pytest.raises(ValueError, match="common deadline"):
        adapt_host_report(report, observed, "arrivals-v1", "burst", 1)


def test_adapter_requires_recorded_windows(report, observed):
    del report["scenarios"]["burst"][0]["windows"]
    with pytest.raises(ValueError, match="windows"):
        adapt_host_report(report, observed, "arrivals-v1", "burst", 1)


def test_adapter_rejects_an_unknown_trial(report, observed):
    with pytest.raises(ValueError, match="trial 2"):
        adapt_host_report(report, observed, "arrivals-v1", "burst", 2)
