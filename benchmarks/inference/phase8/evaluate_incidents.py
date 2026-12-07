"""Run holdout diagnostics against local Ollama and emit per-case scores."""

import argparse
import json
from pathlib import Path

from fleet_release.inference_incident import Incident, diagnose, ollama_specialist


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--split", choices=("development", "holdout"), default="holdout")
    args = parser.parse_args()
    root = Path(__file__).parent
    cases = json.loads((root / "cases.json").read_text())
    answers = json.loads((root / "answer-key.json").read_text())
    results = []
    for mode in ("combined", "serial", "parallel"):
        for entry in cases:
            if entry["split"] != args.split:
                continue
            case = Incident.model_validate(entry["case"])
            actual = diagnose(case, ollama_specialist, mode)
            expected = answers[case.id]
            found = {ref for finding in actual["findings"].values() if finding for ref in finding["evidence_ids"]}
            relevant = set(expected["evidence"])
            results.append({"case": case.id, "mode": mode, **actual,
                            "correct": actual["fault"] == expected["fault"],
                            "citation_precision": len(found & relevant) / len(found) if found else None,
                            "citation_recall": len(found & relevant) / len(relevant) if relevant else None,
                            "false_accusation": expected["fault"] == "healthy" and actual["fault"] not in {"unknown", "healthy"},
                            "appropriate_abstention": expected["fault"] == actual["fault"] == "unknown"})
    print(json.dumps(results, indent=2))


if __name__ == "__main__":
    main()
