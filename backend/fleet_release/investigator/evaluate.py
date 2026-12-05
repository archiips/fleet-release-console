"""Replay three synthetic incident cases against the configured local model."""

import json
from pathlib import Path
from tempfile import TemporaryDirectory
from time import monotonic

from ..rollouts import Rollouts
from . import investigate


def main():
    scenarios = ("regression", "missing_ack", "missing_data")
    with TemporaryDirectory() as directory:
        for scenario in scenarios:
            fleet = Rollouts(Path(directory) / f"{scenario}.sqlite3")
            fleet.start(scenario, now=100)
            for now in (101, 102, 107):
                state = fleet.tick(now=now)
            started = monotonic()
            report = investigate(state)
            print(json.dumps({
                "scenario": scenario,
                "expected_cause": state["active"]["reason"],
                "seconds": round(monotonic() - started, 2),
                **report,
            }), flush=True)


if __name__ == "__main__":
    main()
