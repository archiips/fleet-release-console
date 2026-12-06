"""Capture the Pico benchmark's old, new, and restored settings over USB serial."""

import argparse
import csv
import json
from pathlib import Path
from time import monotonic

from .host_benchmark import MISS_LIMIT, summarize, verdict

HEADER = "scheduled_us,deadline_us,queue_us,processing_us,latency_us"
SCHEDULE = tuple((index // 7) * 36000 + (index % 7) * 400 for index in range(84))
RUNS = (("immediate", "immediate"), ("batched", "batched"), ("recovery", "immediate"))


def send(port, command):
    payload = (command + "\n").encode("ascii")
    if port.write(payload) != len(payload):
        raise OSError("Incomplete serial write")


def read_line(port, expires):
    buffer = bytearray()
    while monotonic() < expires:
        chunk = port.read_until(size=128 - len(buffer))
        buffer.extend(chunk)
        if chunk.endswith(b"\n"):
            return buffer.decode("ascii").rstrip("\r\n")
        if len(buffer) == 128:
            raise ValueError("Oversized Pico response")
    raise TimeoutError("Timed out waiting for Pico response")


def read_capture(port, mode, timeout):
    send(port, f"burst {mode}")
    expires = monotonic() + timeout
    if read_line(port, expires) != HEADER:
        raise ValueError(f"Unexpected CSV header for {mode}")
    lines = [HEADER]
    for scheduled in SCHEDULE:
        line = read_line(port, expires)
        fields = line.split(",")
        if len(fields) != 5 or fields[:2] != [str(scheduled), "10000"]:
            raise ValueError(f"Unexpected schedule or row at {scheduled} us")
        timings = fields[2:]
        if timings != ["", "", ""]:
            if not all(value.isdecimal() for value in timings):
                raise ValueError(f"Invalid timing at {scheduled} us")
            queue, processing, latency = map(int, timings)
            if queue + processing != latency:
                raise ValueError(f"Inconsistent latency at {scheduled} us")
        lines.append(line)
    if read_line(port, expires) != "end":
        raise ValueError(f"Missing end marker or extra rows for {mode}")
    return lines


def capture(port, output, *, timeout=5):
    if output.exists():
        raise FileExistsError(f"Choose a new output directory: {output}")
    send(port, "ping")
    if read_line(port, monotonic() + timeout) != "fleet timing benchmark ready":
        raise ValueError("Port did not respond as Pico benchmark firmware")

    traces = {label: read_capture(port, mode, timeout) for label, mode in RUNS}
    baseline, candidate, recovery = (summarize(list(csv.DictReader(lines))) for lines in traces.values())
    decision = verdict(baseline, candidate)
    report = {
        "source": "pico_usb",
        "host_timing": False,
        "scenario": "burst",
        "miss_limit": MISS_LIMIT,
        "baseline": baseline,
        "candidate": candidate,
        "deadline_gate": decision,
        "recovery": recovery,
        "recovery_verified": decision == "pause" and recovery["miss_rate"] <= MISS_LIMIT,
    }
    output.mkdir(parents=True)
    for label, lines in traces.items():
        (output / f"burst-1-{label}.csv").write_text("\n".join(lines) + "\n", encoding="ascii")
    (output / "report.json").write_text(json.dumps(report, indent=2) + "\n", encoding="ascii")
    return report


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("port", help="Pico USB CDC device, for example /dev/cu.usbmodem123")
    parser.add_argument("output", type=Path, help="New directory for CSVs and report.json")
    args = parser.parse_args()

    try:
        from serial import Serial
    except ImportError:
        parser.error("Install pySerial with uv run --with pyserial==3.5")
    try:
        with Serial(args.port, baudrate=115200, timeout=.2, write_timeout=1) as port:
            port.reset_input_buffer()
            report = capture(port, args.output)
    except (OSError, ValueError) as error:
        parser.exit(1, f"Capture failed: {error}\n")
    print(json.dumps(report, indent=2))
    print(f"Traces and report: {args.output}")


if __name__ == "__main__":
    main()
