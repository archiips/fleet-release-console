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

The serial benchmark below uses a small interactive command interface. Wiring the
dashboard's JSON commands into the physical firmware remains a separate step.

## Build and flash the Pico 2 W benchmark

Use CMake, an Arm GNU bare-metal toolchain, Git, and Python 3. From the
repository root:

```sh
mkdir -p build/toolchains
git clone --depth 1 --branch 2.2.0 --recurse-submodules --shallow-submodules \
  https://github.com/raspberrypi/pico-sdk.git build/toolchains/pico-sdk-2.2.0
cmake -S firmware/pico -B build/pico2w \
  -DPICO_BOARD=pico2_w -DPICO_SDK_PATH="$PWD/build/toolchains/pico-sdk-2.2.0"
cmake --build build/pico2w
```

The image is `build/pico2w/fleet_pico_benchmark.uf2`. The SDK can build
Picotool during the first build, which requires network access. Hold **BOOTSEL**
while plugging the Pico into a data-capable USB port. Copy the UF2 to the
mounted Pico drive. Once it reboots, connect a serial terminal to the new
USB CDC port (on macOS, usually `/dev/cu.usbmodem*`). Send these commands with
newline endings, waiting for each reply before sending the next:

| Command | Expected response |
| --- | --- |
| `ping` | `fleet timing benchmark ready` |
| `burst immediate` | CSV header, 84 timing rows, and `end` |
| `burst batched` | Same CSV structure and scheduled times |
| `burst immediate` | A fresh old-settings capture for recovery comparison |

## Capture all three runs automatically

Close any serial terminal that is using the board, then run this from the
repository root and substitute its actual port:

```sh
(cd backend && uv run --with pyserial==3.5 python -m fleet_release.pico_capture \
  /dev/cu.usbmodem123 ../build/pico-burst-capture)
```

The tool checks the firmware with `ping`, runs the old, new, and restored
settings in order on one board, and checks all 84 scheduled rows for each
run. It exports three CSVs and a JSON summary using the laptop benchmark's
deadline gate. Choose a fresh output directory for each capture.

For manual capture, save the CSV header and rows from each run. The Pico and laptop share the
arrival schedule, workload code, and CSV format. Each run resets the capture.
The Pico measures against its own monotonic clock. Use the
[host benchmark guide](../docs/host-benchmark.md) for the interpretation of
queue time, processing time, and deadline misses.

Picotool verified the generated image as RP2350 ARM for the Pico 2 W, with USB
standard input and output. Board boot, USB enumeration, and physical timing
measurements remain open. Wokwi's Pico 2 simulator documents partial USB CDC
support. An emulator smoke run was not available for this checkpoint.
[Official SDK build instructions](https://github.com/raspberrypi/pico-sdk) ·
[Wokwi Pico 2 reference](https://docs.wokwi.com/parts/board-pi-pico-2)
