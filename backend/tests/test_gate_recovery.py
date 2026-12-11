import json
import subprocess
import sys
from pathlib import Path

import pytest


BACKEND = Path(__file__).resolve().parents[1]
FIXTURES = BACKEND / "tests" / "fixtures" / "gate"


def gate(*args):
    return subprocess.run(
        [sys.executable, "-m", "fleet_release.gate_cli", *map(str, args)],
        cwd=BACKEND, capture_output=True, text=True,
    )


@pytest.fixture
def recovery_files(tmp_path):
    blocked = tmp_path / "blocked.json"
    blocked_evidence = tmp_path / "blocked-evidence.json"
    blocked_evidence.write_bytes((FIXTURES / "evidence-regression.json").read_bytes())
    run = gate("evaluate", "--policy", FIXTURES / "policy.json", "--target", FIXTURES / "target.json",
               "--evidence", blocked_evidence, "--output", blocked)
    assert run.returncode == 1 and blocked.is_file(), run.stderr
    target = json.loads((FIXTURES / "rollback-target.json").read_bytes())
    evidence = json.loads((FIXTURES / "recovery-healthy.json").read_bytes())
    return blocked, blocked_evidence, target, evidence


def recover(tmp_path, recovery_files, output=None):
    blocked, blocked_evidence, target, evidence = recovery_files
    target_file = tmp_path / "rollback.json"
    evidence_file = tmp_path / "recovery-evidence.json"
    target_file.write_text(json.dumps(target), encoding="utf-8")
    evidence_file.write_text(json.dumps(evidence), encoding="utf-8")
    output = output or tmp_path / "recovery.json"
    run = gate("recover", "--blocked-decision", blocked, "--blocked-evidence", blocked_evidence,
               "--rollback-target", target_file, "--evidence", evidence_file, "--output", output)
    return run, output


def test_recovery_verifies_at_baseline_ceiling_and_keeps_blocked_decision(tmp_path, recovery_files):
    blocked = recovery_files[0]
    original = blocked.read_bytes()
    run, output = recover(tmp_path, recovery_files)
    assert run.returncode == 0, run.stderr
    first = output.read_bytes()
    report = json.loads(first)
    assert (report["status"], report["reason"], report["misses"]) == ("recovered", "within_policy", 5)
    assert report["kind"] == "recovery"
    assert report["rollback_target"]["rollback_id"] == "rollback-1"
    assert len(report["blocked_decision_sha256"]) == len(report["recovery_evidence_sha256"]) == 64
    assert blocked.read_bytes() == original
    repeat, _ = recover(tmp_path, recovery_files)
    assert repeat.returncode == 0
    assert output.read_bytes() == first


@pytest.mark.parametrize(("section", "changes", "code", "status", "reason"), [
    ("evidence", {"rollback_id": "rollback-2"}, 2, "inconclusive", "recovery_target_mismatch"),
    ("evidence", {"release_id": "r2"}, 2, "inconclusive", "recovery_target_mismatch"),
    ("target", {"restored_id": "sha:new"}, 1, "failed", "wrong_restored_artifact"),
    ("measurement", {"artifact_id": "sha:new"}, 1, "failed", "wrong_restored_artifact"),
    ("measurement", {"started_at": "2026-12-10T12:00:59Z"}, 2, "inconclusive", "stale_window"),
    ("target", {"completed_at": "2026-12-10T12:00:05Z"}, 2, "inconclusive", "stale_window"),
    ("measurement", {"closed": False}, 2, "inconclusive", "open_window"),
    ("measurement", {"workload_id": "other-v1"}, 2, "inconclusive", "unmatched_workload"),
    ("measurement", {"deadline_us": 20000}, 2, "inconclusive", "unmatched_workload"),
    ("measurement", {"scheduled": 19, "completed": 19, "late": 0}, 2, "inconclusive", "insufficient_samples"),
    ("measurement", {"late": 5}, 1, "failed", "recovery_miss_ceiling"),
])
def test_recovery_rejects_unsafe_or_incomplete_evidence(tmp_path, recovery_files, section, changes, code, status, reason):
    _, _, target, evidence = recovery_files
    {"target": target, "evidence": evidence, "measurement": evidence["measurement"]}[section].update(changes)
    run, output = recover(tmp_path, recovery_files)
    assert run.returncode == code, run.stderr
    report = json.loads(output.read_bytes())
    assert (report["status"], report["reason"]) == (status, reason)
    if reason == "open_window":
        assert report["misses"] is None


@pytest.mark.parametrize("tamper", ["block-report", "blocked-evidence", "passing-release", "numeric-time"])
def test_recovery_refuses_invalid_inputs(tmp_path, recovery_files, tamper):
    blocked, blocked_evidence, target, _ = recovery_files
    if tamper == "block-report":
        original = json.loads(blocked.read_bytes())
        original["candidate_misses"] += 1
        blocked.write_text(json.dumps(original), encoding="utf-8")
    elif tamper == "blocked-evidence":
        original = json.loads(blocked_evidence.read_bytes())
        original["candidate"]["late"] -= 1
        blocked_evidence.write_text(json.dumps(original), encoding="utf-8")
    elif tamper == "passing-release":
        blocked_evidence.write_bytes((FIXTURES / "evidence-healthy.json").read_bytes())
        run = gate("evaluate", "--policy", FIXTURES / "policy.json", "--target", FIXTURES / "target.json",
                   "--evidence", blocked_evidence, "--output", blocked)
        assert run.returncode == 0, run.stderr
    else:
        target["completed_at"] = 1796904060
    run, output = recover(tmp_path, recovery_files)
    assert run.returncode == 3, run.stderr
    assert run.stderr.startswith("fleet-gate:")
    assert not output.exists()


def test_recovery_cannot_replace_blocked_decision(tmp_path, recovery_files):
    blocked = recovery_files[0]
    original = blocked.read_bytes()
    run, _ = recover(tmp_path, recovery_files, output=blocked)
    assert run.returncode == 3
    assert "output must be separate" in run.stderr
    assert blocked.read_bytes() == original
