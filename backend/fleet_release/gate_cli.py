"""Evaluate release evidence against an independently supplied target."""

import argparse
import json
import sys
from pathlib import Path
from tempfile import NamedTemporaryFile

from pydantic import BaseModel, ValidationError

from .gate import Evidence, Policy, Target, evaluate
from .host_gate_adapter import adapt_host_report

EVALUATOR_VERSION = "1.0.0"
EXIT_CODES = {"pass": 0, "block": 1, "inconclusive": 2}


class GateArgumentParser(argparse.ArgumentParser):
    def error(self, message: str) -> None:
        self.print_usage(sys.stderr)
        self.exit(3, f"{self.prog}: {message}\n")


def read_model[T: BaseModel](path: Path, model: type[T]) -> T:
    label = model.__name__.lower()
    try:
        return model.model_validate_json(path.read_bytes())
    except OSError as exc:
        raise ValueError(f"could not read {label}: {exc.strerror}") from exc
    except ValidationError as exc:
        raise ValueError(f"invalid {label} ({exc.error_count()} validation errors)") from exc


def write_json(output: Path, payload: str) -> None:
    with NamedTemporaryFile(dir=output.parent, mode="w", encoding="utf-8", delete=False) as stream:
        temporary = Path(stream.name)
        try:
            stream.write(payload + "\n")
            stream.close()
            temporary.replace(output)
        finally:
            temporary.unlink(missing_ok=True)


def require_separate_output(output: Path, *inputs: Path) -> None:
    if output.resolve() in {path.resolve() for path in inputs}:
        raise ValueError("output must be separate from the inputs")


def adapt_host(args: argparse.Namespace) -> int:
    try:
        require_separate_output(args.output, args.report, args.observed)
        observed = read_model(args.observed, Target)
        report = json.loads(args.report.read_bytes())
        evidence = adapt_host_report(report, observed, args.workload_id, args.scenario, args.trial)
        write_json(args.output, evidence.model_dump_json(indent=2))
    except ValidationError as exc:
        print(f"fleet-gate: invalid host evidence ({exc.error_count()} validation errors)", file=sys.stderr)
        return 3
    except (AttributeError, KeyError, TypeError):
        print("fleet-gate: invalid host benchmark report structure", file=sys.stderr)
        return 3
    except (OSError, ValueError) as exc:
        print(f"fleet-gate: {exc}", file=sys.stderr)
        return 3
    return 0


def main() -> int:
    parser = GateArgumentParser(prog="fleet-gate", description=__doc__)
    commands = parser.add_subparsers(dest="command", required=True)
    command = commands.add_parser("evaluate", help="Write a decision for a measurement packet")
    command.add_argument("--policy", type=Path, required=True)
    command.add_argument("--target", type=Path, required=True, help="Expected target from staging metadata")
    command.add_argument("--evidence", type=Path, required=True)
    command.add_argument("--output", type=Path, required=True)
    adapter = commands.add_parser("adapt-host", help="Convert a host benchmark trial to gate evidence")
    adapter.add_argument("--report", type=Path, required=True)
    adapter.add_argument("--observed", type=Path, required=True, help="Release and artifact IDs recorded by the collector")
    adapter.add_argument("--workload-id", required=True, help="Workload version and warm-up settings")
    adapter.add_argument("--scenario", required=True)
    adapter.add_argument("--trial", type=int, required=True)
    adapter.add_argument("--output", type=Path, required=True)
    args = parser.parse_args()
    if args.command == "adapt-host":
        return adapt_host(args)

    try:
        policy = read_model(args.policy, Policy)
        target = read_model(args.target, Target)
        evidence = read_model(args.evidence, Evidence)
        require_separate_output(args.output, args.policy, args.target, args.evidence)
    except (OSError, ValueError) as exc:
        print(f"fleet-gate: {exc}", file=sys.stderr)
        return 3

    try:
        decision = evaluate(policy, evidence, target)
        report = {"evaluator_version": EVALUATOR_VERSION, **decision.model_dump(mode="json")}
        payload = json.dumps(report, sort_keys=True, separators=(",", ":"))
        write_json(args.output, payload)
    except OSError as exc:
        print(f"fleet-gate: could not write decision: {exc.strerror}", file=sys.stderr)
        return 3
    except Exception:
        print("fleet-gate: evaluation failed", file=sys.stderr)
        return 3

    print(f"{decision.status}: {decision.reason}")
    return EXIT_CODES[decision.status]


if __name__ == "__main__":
    raise SystemExit(main())
