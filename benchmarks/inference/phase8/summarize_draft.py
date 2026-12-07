"""Evaluate at least five distinct pairs from one frozen workload."""

import argparse

from fleet_release.inference_draft import DraftComparison, evaluate_repetitions
from fleet_release.inference_runner import load, write


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("output")
    parser.add_argument("pairs", nargs="+")
    args = parser.parse_args()
    comparisons = [DraftComparison.model_validate(load(path)) for path in args.pairs]
    write(args.output, evaluate_repetitions(comparisons))


if __name__ == "__main__":
    main()
