"""Compare target-verified greedy text and finish reasons on two loopback endpoints."""

import argparse
from urllib.parse import urlsplit

import httpx

from fleet_release.inference_runner import FIXTURES, write

CHECKS = (
    ("question", 8, None),
    ("question", 32, ["\n", "."]),
    ("log", 16, None),
    ("log", 40, ["\n"]),
)


def endpoint(value):
    url = urlsplit(value)
    if url.scheme != "http" or url.hostname not in {"127.0.0.1", "::1", "localhost"}:
        raise argparse.ArgumentTypeError("Use a loopback HTTP model server")
    return value.rstrip("/")


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("baseline", type=endpoint)
    parser.add_argument("candidate", type=endpoint)
    parser.add_argument("model")
    parser.add_argument("output")
    args = parser.parse_args()
    checks = []
    with httpx.Client(timeout=120, trust_env=False) as client:
        for fixture, cap, stop in CHECKS:
            body = {"model": args.model, "messages": [{"role": "user", "content": FIXTURES[fixture]}],
                    "temperature": 0, "max_tokens": cap, "stop": stop, "stream": False, "seed": 0}
            outputs = []
            for url in (args.baseline, args.candidate):
                reply = client.post(f"{url}/v1/chat/completions", json=body)
                reply.raise_for_status()
                choice = reply.json()["choices"][0]
                outputs.append((choice["message"]["content"], choice["finish_reason"]))
            checks.append(outputs[0] == outputs[1] and isinstance(outputs[0][0], str)
                          and bool(outputs[0][0]) and outputs[0][1] in {"stop", "length"})
    write(args.output, checks)
    if not all(checks):
        parser.exit(1, "At least one greedy output check failed\n")


if __name__ == "__main__":
    main()
