"""Run matched C++ timing trials and retain the measurements behind each decision."""

import argparse
import csv
import io
import json
import math
from pathlib import Path
import statistics
import subprocess
from datetime import UTC, datetime
from typing import Literal

from pydantic import BaseModel

from fleet_release.investigator import ollama_json

SCENARIOS = ("steady", "burst", "shared-stall")
MODES = ("immediate", "batched")
MISS_LIMIT = 0.05


def summarize(rows):
    latencies = sorted(int(row["latency_us"]) for row in rows if row["latency_us"])
    late = sum(
        int(row["latency_us"]) > int(row["deadline_us"])
        for row in rows if row["latency_us"]
    )
    unfinished = len(rows) - len(latencies)
    return {
        "scheduled": len(rows),
        "completed": len(latencies),
        "late": late,
        "unfinished": unfinished,
        "miss_rate": (late + unfinished) / len(rows),
        "mean_us": statistics.mean(latencies) if latencies else None,
        "p95_us": latencies[math.ceil(len(latencies) * .95) - 1] if latencies else None,
        "p95_queue_us": percentile95(rows, "queue_us"),
        "p95_processing_us": percentile95(rows, "processing_us"),
    }


def percentile95(rows, field):
    samples = sorted(int(row[field]) for row in rows if row[field])
    return samples[math.ceil(len(samples) * .95) - 1] if samples else None


def verdict(baseline, candidate):
    if baseline["miss_rate"] > MISS_LIMIT:
        return "inconclusive"
    if candidate["miss_rate"] > MISS_LIMIT:
        return "pause"
    return "pass"


def read_trial(binary, scenario, mode, *, scripted=False, timeout=10):
    command = [binary, scenario, mode]
    if scripted:
        command.append("--scripted-clock")
    trace = subprocess.run(
        command, check=True, capture_output=True, text=True, timeout=timeout,
    ).stdout
    rows = list(csv.DictReader(io.StringIO(trace)))
    if not rows:
        raise ValueError(f"No readings for {scenario}/{mode}")
    return trace, rows


def run_trial(binary, scenario, mode, output, *, scripted=False):
    trace, rows = read_trial(binary, scenario, mode, scripted=scripted)
    output.write_text(trace)
    return rows


def schedule(rows):
    return [(row["scheduled_us"], row["deadline_us"]) for row in rows]


EXPERIMENTS = {
    "restore_batch_size": ("immediate", "Replay the same arrivals with the old batch size."),
    "repeat_candidate": ("batched", "Replay the same arrivals with the current batch size."),
}


class FollowupProposal(BaseModel):
    experiment: Literal["restore_batch_size", "repeat_candidate"]


def investigate_burst(binary, output, trial, *, propose=ollama_json, approve=input):
    try:
        proposal = FollowupProposal.model_validate(propose(
            FollowupProposal.model_json_schema(),
            "Pick one follow-up experiment from the supplied menu. Restoring batch size "
            "tests whether the misses are reversible; repeating the candidate tests "
            "reproducibility. Use only the supplied measured evidence.",
            {"trial": trial, "experiments": {key: value[1] for key, value in EXPERIMENTS.items()}},
        ))
    except OSError:
        return {"status": "model_unavailable"}
    except (ValueError, TypeError, KeyError):
        return {"status": "invalid_proposal"}

    mode, description = EXPERIMENTS[proposal.experiment]
    outcome = {"experiment": proposal.experiment, "description": description}
    try:
        approved = approve(f"Ollama proposes: {description} Type yes to run it: ").strip() == "yes"
    except (EOFError, KeyboardInterrupt):
        approved = False
    if not approved:
        return {**outcome, "status": "declined"}

    rows = run_trial(binary, "burst", mode, output / "burst-followup.csv")
    path = output / f"burst-{trial['trial']}-immediate.csv"
    baseline_rows = list(csv.DictReader(io.StringIO(path.read_text())))
    if schedule(rows) != schedule(baseline_rows):
        raise ValueError("Unmatched follow-up schedule")
    measurement = summarize(rows)
    return {**outcome, "status": "measured", "measurement": measurement,
            "deadline_gate": verdict(trial["baseline"], measurement)}


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("binary", type=Path)
    parser.add_argument("output", type=Path, help="New directory for raw CSV traces and report.json")
    parser.add_argument("--trials", type=int, default=5)
    parser.add_argument("--verify-rollback", action="store_true",
                        help="Rerun paused trials on the old settings and measure recovery")
    parser.add_argument("--investigate", action="store_true",
                        help="Ask local Ollama for one follow-up and prompt before running it")
    parser.add_argument("--check-contract", action="store_true",
                        help="Use a scripted clock and enforce the expected release decisions")
    args = parser.parse_args()
    if args.check_contract and args.investigate:
        parser.error("--investigate requires measured host timing")
    if args.trials < 1:
        parser.error("--trials must be positive")
    args.output.mkdir(parents=True, exist_ok=False)
    binary = args.binary.resolve()
    results = {}
    for scenario in SCENARIOS:
        pairs = []
        for index in range(args.trials):
            order = MODES if index % 2 == 0 else MODES[::-1]
            rows, windows = {}, {}
            for mode in order:
                started_at = datetime.now(UTC)
                trace, rows[mode] = read_trial(binary, scenario, mode, scripted=args.check_contract)
                ended_at = datetime.now(UTC)
                windows[mode] = {"started_at": started_at.isoformat(), "ended_at": ended_at.isoformat()}
                (args.output / f"{scenario}-{index + 1}-{mode}.csv").write_text(trace)
            if schedule(rows["immediate"]) != schedule(rows["batched"]):
                raise ValueError(f"Unmatched schedules in {scenario}, trial {index + 1}")
            baseline, candidate = (summarize(rows[mode]) for mode in MODES)
            deadline = int(rows["batched"][0]["deadline_us"])
            mean = candidate["mean_us"]
            decision = verdict(baseline, candidate)
            pair = {
                "trial": index + 1, "run_order": order, "baseline": baseline, "candidate": candidate,
                "deadlines_us": sorted({int(row["deadline_us"]) for row in rows["batched"]}),
                "windows": windows,
                "average_only": "pass" if mean is not None and mean <= deadline else "pause",
                "deadline_gate": decision,
            }
            if (args.verify_rollback or args.check_contract) and decision == "pause":
                recovery_rows = run_trial(
                    binary, scenario, "immediate", args.output / f"{scenario}-{index + 1}-recovery.csv",
                    scripted=args.check_contract,
                )
                if schedule(recovery_rows) != schedule(rows["immediate"]):
                    raise ValueError(f"Unmatched recovery schedule in {scenario}, trial {index + 1}")
                recovery = summarize(recovery_rows)
                pair["recovery"] = {
                    **recovery, "verified": recovery["miss_rate"] <= MISS_LIMIT,
                }
            pairs.append(pair)
        results[scenario] = pairs

    expected = {"steady": "pass", "burst": "pause", "shared-stall": "inconclusive"}
    report = {"host_timing": not args.check_contract, "miss_limit": MISS_LIMIT, "scenarios": results}
    if args.check_contract:
        failures = []
        for scenario, pairs in results.items():
            for pair in pairs:
                if pair["deadline_gate"] != expected[scenario]:
                    failures.append(f"{scenario} trial {pair['trial']}: expected {expected[scenario]}")
                if scenario == "burst" and (
                    pair["average_only"] != "pass" or not pair.get("recovery", {}).get("verified")
                ):
                    failures.append(f"burst trial {pair['trial']}: expected average-only pass and recovery")
        report["contract"] = {"expected": expected, "failures": failures}
    (args.output / "report.json").write_text(json.dumps(report, indent=2) + "\n")
    if args.investigate:
        paused = next((pair for pair in results["burst"] if pair["deadline_gate"] == "pause"), None)
        report["investigation"] = (
            investigate_burst(binary, args.output, paused) if paused else {"status": "no_paused_burst"}
        )
        (args.output / "report.json").write_text(json.dumps(report, indent=2) + "\n")
        print(f"Follow-up: {report['investigation']}")
    for scenario, pairs in results.items():
        print(f"{scenario}: " + ", ".join(
            f"{pair['average_only']}/{pair['deadline_gate']}" for pair in pairs
        ))
    print(f"Decisions shown as average-only/deadline-gate. Traces and report: {args.output}")
    if args.check_contract and failures:
        raise SystemExit("\n".join(failures))


if __name__ == "__main__":
    main()
