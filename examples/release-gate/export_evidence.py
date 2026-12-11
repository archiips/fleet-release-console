"""Map a workload-owned CSV summary to Fleet's evidence schema."""

import argparse
import csv
import json
from pathlib import Path


def measurement(row):
    return {
        "artifact_id": row["artifact"],
        "workload_id": row["workload"],
        "deadline_us": int(row["deadline_us"]),
        "started_at": row["window_start"],
        "ended_at": row["window_end"],
        "closed": {"true": True, "false": False}[row["window_closed"]],
        "scheduled": int(row["offered"]),
        "completed": int(row["finished"]),
        "late": int(row["past_deadline"]),
    }


def export(path: Path) -> dict:
    with path.open(encoding="utf-8", newline="") as stream:
        rows = list(csv.DictReader(stream))
    if len(rows) != 2 or {row["role"] for row in rows} != {"baseline", "candidate"}:
        raise ValueError("expected exactly one baseline and one candidate")
    runs = {row["role"]: row for row in rows}
    baseline, candidate = runs["baseline"], runs["candidate"]
    if baseline["release"] != candidate["release"]:
        raise ValueError("baseline and candidate must belong to the same release")
    return {
        "schema_version": 1,
        "release_id": baseline["release"],
        "baseline_id": baseline["artifact"],
        "candidate_id": candidate["artifact"],
        "baseline": measurement(baseline),
        "candidate": measurement(candidate),
    }


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("csv", type=Path)
    args = parser.parse_args()
    try:
        evidence = export(args.csv)
    except (OSError, KeyError, TypeError, ValueError) as exc:
        parser.error(str(exc))
    print(json.dumps(evidence, indent=2))


if __name__ == "__main__":
    main()
