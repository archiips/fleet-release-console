# Device workload

This directory contains the portable C++ workload core for the Pico 2. It
aggregates signed synthetic readings in a bounded queue. Immediate mode
processes each reading as it becomes ready. Batch mode processes a full group
or flushes a partial group when the oldest reading reaches its maximum wait.

A measurement window starts with a valid configuration. The input schedule
and clock use the same monotonic microsecond timebase. A reading's queue time
starts at its scheduled availability. Processing time covers the batch
aggregation. The readings in a batch share its completion timestamp. A
reading is late when its completed latency exceeds its configured deadline.
Queue overflow counts as dropped work in the scheduled total, and queued but
unfinished samples remain distinct from completed samples.

## Host checks

From the project root:

```sh
cmake -S firmware -B build/firmware-host -DFLEET_HOST_TESTS=ON
cmake --build build/firmware-host
ctest --test-dir build/firmware-host --output-on-failure
uv run --project backend --locked python -m pytest backend/tests/test_usb_bridge.py -q
```

The deterministic replay compares the same three readings under both modes.
Both modes return the same sum. Under the scripted clock, immediate mode has
zero late readings and batching has one. These results exercise scheduling
and accounting. Physical timing requires a board clock and real device runs.

## USB adapter boundary

`backend/fleet_release/usb_bridge.py` reads newline-delimited JSON from an
already-open serial stream. It requires a matching device heartbeat before
sending configuration commands. It discards corrupt or oversized frames and
requires identity to be re-established after a connection is replaced.
Acknowledgments must match the active operation, configuration, and device.
The rollout service handles measurement correlation and promotion.

The Pico program that schedules synthetic readings, calls this workload using
the SDK clock, and emits USB protocol events is the next integration step.
Physical port discovery, flashing, reconnects and performance measurements are
tracked in the [Phase 2 checklist](../docs/plans/02-devices-and-measurement.md).
