import json
import subprocess
import sys
from pathlib import Path

import pytest


BACKEND = Path(__file__).resolve().parents[1]
FIXTURES = BACKEND / "tests" / "fixtures" / "gate"


def run_gate(output, *, evidence=None, target=None, policy=None):
    return subprocess.run(
        [
            sys.executable, "-m", "fleet_release.gate_cli", "evaluate",
            "--policy", str(policy or FIXTURES / "policy.json"),
            "--target", str(target or FIXTURES / "target.json"),
            "--evidence", str(evidence or FIXTURES / "evidence-healthy.json"),
            "--output", str(output),
        ],
        cwd=BACKEND, capture_output=True, text=True,
    )


@pytest.mark.parametrize(("case", "code", "status", "reason", "misses"), [
    ("healthy", 0, "pass", "within_policy", 0),
    ("regression", 1, "block", "candidate_miss_ceiling", 36),
    ("insufficient", 2, "inconclusive", "insufficient_samples", 0),
])
def test_cli_writes_repeatable_decisions(tmp_path, case, code, status, reason, misses):
    evidence = FIXTURES / f"evidence-{case}.json"
    output = tmp_path / "decision.json"
    run = run_gate(output, evidence=evidence)
    assert run.returncode == code, run.stderr
    assert run.stdout == f"{status}: {reason}\n"
    original = output.read_bytes()
    decision = json.loads(original)
    assert (decision["status"], decision["reason"], decision["candidate_misses"]) == (status, reason, misses)
    assert decision["target"] == json.loads((FIXTURES / "target.json").read_bytes())
    assert decision["policy"] == json.loads((FIXTURES / "policy.json").read_bytes())
    assert decision["evaluator_version"]
    assert len(decision["policy_sha256"]) == len(decision["evidence_sha256"]) == 64
    repeat = run_gate(output, evidence=evidence)
    assert repeat.returncode == code, repeat.stderr
    assert output.read_bytes() == original


def test_cli_rejects_invalid_evidence(tmp_path):
    evidence = tmp_path / "broken.json"
    evidence.write_text("{")
    output = tmp_path / "decision.json"
    run = run_gate(output, evidence=evidence)
    assert run.returncode == 3, run.stderr
    assert "evidence" in run.stderr
    assert not output.exists()


def test_cli_requires_independent_target(tmp_path):
    output = tmp_path / "decision.json"
    run = run_gate(output, target=tmp_path / "missing-target.json")
    assert run.returncode == 3, run.stderr
    assert "target" in run.stderr
    assert not output.exists()


def test_cli_reports_output_error(tmp_path):
    run = run_gate(tmp_path / "missing-dir" / "decision.json")
    assert run.returncode == 3, run.stderr
    assert "decision" in run.stderr


def test_external_measurement_example_blocks(tmp_path):
    example = BACKEND.parent / "examples" / "release-gate"
    converted = subprocess.run(
        [sys.executable, str(example / "export_evidence.py"), str(example / "measurements.csv")],
        capture_output=True, text=True,
    )
    assert converted.returncode == 0, converted.stderr
    evidence = tmp_path / "evidence.json"
    evidence.write_text(converted.stdout, encoding="utf-8")
    output = tmp_path / "decision.json"
    run = run_gate(output, evidence=evidence, target=example / "target.json", policy=example / "policy.json")
    assert run.returncode == 1, run.stderr
    decision = json.loads(output.read_bytes())
    assert (decision["reason"], decision["baseline_misses"], decision["candidate_misses"]) == (
        "candidate_miss_ceiling", 1, 4,
    )
