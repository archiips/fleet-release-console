"""Compare rule and model outputs on synthetic incident cases."""

import argparse
import json
import os
from pathlib import Path
from tempfile import TemporaryDirectory
from time import monotonic

from ..rollouts import Rollouts
from . import SUMMARIES, investigate

CASES = {
    "regression": ("regression", "deadline_regression"),
    "missing_ack": ("missing_ack", "ack_timeout"),
    "missing_data": ("missing_data", "insufficient_evidence"),
    "short_window": ("missing_data", "insufficient_evidence"),
    "unmatched_windows": ("missing_data", "insufficient_evidence"),
    "stale_ack": ("missing_ack", "ack_timeout"),
}


def scenario_state(path, name, scenario):
    fleet = Rollouts(path)
    state = fleet.start(scenario, now=100)
    operation_id = state["commands"][0]["operation_id"]
    rollout = state["active"]
    fleet.tick(now=101)
    if name == "stale_ack":
        fleet.receive({
            "schema_version": 1, "kind": "ack", "event_id": "stale-confirmation",
            "operation_id": "previous-operation", "device_id": rollout["canary"],
            "configuration_version": rollout["version"],
        }, now=102)
    if name in {"short_window", "unmatched_windows"}:
        baseline_count, candidate_count = (5, 5) if name == "short_window" else (20, 25)
        for device, label, count, version in (
            (rollout["baseline"], "baseline", baseline_count, rollout["baseline_version"]),
            (rollout["canary"], "candidate", candidate_count, rollout["version"]),
        ):
            fleet.receive({
                "schema_version": 1, "kind": "measurement", "event_id": f"sample-{label}",
                "device_id": device, "operation_id": operation_id, "run_id": rollout["id"],
                "configuration_version": version, "scheduled": count, "completed": count, "late": 0,
            }, now=102)
    fleet.tick(now=102)
    return fleet.tick(now=107)


def score(path, name, *, generate=None):
    scenario, expected = CASES[name]
    state = scenario_state(path, name, scenario)
    reason = state["active"]["reason"]
    baseline = {"cause": reason, "summary": SUMMARIES[reason], "matches_expected": reason == expected}
    started = monotonic()
    outcome = investigate(state) if generate is None else investigate(state, generate=generate)
    seconds = round(monotonic() - started, 2)
    report = outcome["report"] or {}
    return {
        "scenario": name,
        "expected_pause_reason": expected,
        "rule_baseline": baseline,
        "model_matches_expected": report.get("cause") == expected,
        "seconds": seconds,
        **outcome,
    }


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--suite", choices=("smoke", "extended"), default="smoke")
    args = parser.parse_args()
    cases = list(CASES)[:3] if args.suite == "smoke" else list(CASES)
    with TemporaryDirectory() as directory:
        results = [score(Path(directory) / f"{name}.sqlite3", name) for name in cases]
    print(json.dumps({
        "suite": args.suite,
        "model": os.environ.get("FLEET_OLLAMA_MODEL", "qwen3:4b"),
        "total": len(results),
        "rule_matches": sum(result["rule_baseline"]["matches_expected"] for result in results),
        "model_matches": sum(result["model_matches_expected"] for result in results),
        "valid_reports": sum(result["status"] == "ready" for result in results),
        "results": results,
    }, indent=2))


if __name__ == "__main__":
    main()
