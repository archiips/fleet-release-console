"""Assemble version 3 evidence from separately qualified stock and draft captures."""

import argparse
import json

from fleet_release.inference_draft import DraftComparison, evaluate_draft
from fleet_release.inference_runner import load, write


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("baseline")
    parser.add_argument("candidate")
    parser.add_argument("output")
    parser.add_argument("--checks", required=True, help="JSON array of exact greedy-output check outcomes")
    parser.add_argument("--workload", choices=["light", "busy", "mixed"], required=True)
    parser.add_argument("--min-improvement-ms", type=float, required=True)
    parser.add_argument("--source", choices=["synthetic", "gpu"], required=True)
    parser.add_argument("--counters")
    parser.add_argument("--baseline-vram-mib", type=int)
    parser.add_argument("--candidate-vram-mib", type=int)
    args = parser.parse_args()
    baseline, candidate = map(load, (args.baseline, args.candidate))
    if baseline["experiment"] != candidate["experiment"] or baseline["environment"] != candidate["environment"]:
        parser.error("Capture fingerprints or experiment differ")
    checks = load(args.checks)
    if not isinstance(checks, list) or not checks:
        parser.error("Provide the fixed greedy output check results")
    artifact = DraftComparison.model_validate(
        dict(schema_version=3, source=args.source, changed_setting="draft_width",
             workload=args.workload, min_improvement_ms=args.min_improvement_ms,
             output_checks_passed=all(check is True for check in checks), environment=baseline["environment"],
             baseline={**baseline["run"], "environment": baseline["environment"], "peak_vram_mib": args.baseline_vram_mib},
             candidate={**candidate["run"], "environment": candidate["environment"],
                        "counters": load(args.counters) if args.counters else None,
                        "peak_vram_mib": args.candidate_vram_mib}, **baseline["experiment"])
    )
    write(args.output, artifact.model_dump())
    print(json.dumps(evaluate_draft(artifact), indent=2))


if __name__ == "__main__":
    main()
