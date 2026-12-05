# Phase 2 — Physical devices and measurement

[Implementation plan](README.md) · [Phase 1](01-simulator-and-rollout.md)

**Goal**

Use two Pico 2 boards to reproduce a real C++ timing regression and verify operator-approved recovery.

## To do

- [ ] **Set up the boards.** Confirm two data-capable USB connections within the $50 budget. Document the Pico SDK/toolchain, board target, build and UF2 flashing steps. Verify both serial connections and distinct device IDs before adding the workload.
- [ ] **Implement and test the workload.** Put portable scheduling and accounting logic in `firmware/`. Test valid and invalid configuration bounds, immediate service, batching, scheduled versus completed counts, missed deadlines, startup/reset, and full queues. Record timing using a monotonic device clock.
- [ ] **Check firmware behavior in Wokwi.** Load the selected Pico 2 build, record whether boot and command handling are supported for the chosen interface, and add a focused smoke scenario when feasible. Document any emulator limitations and keep physical checks authoritative. [Wokwi Pico 2 support](https://docs.wokwi.com/parts/board-pi-pico-2)
- [ ] **Connect the USB bridge.** Use the Phase 1 fixtures with fake serial input first. Verify truncated frames, reconnect, out-of-date messages, and consistent device IDs. Confirm both boards accept settings and report the actual applied version through the normal UI.
- [ ] **Prove the regression.** Before the comparison, record seed, rate, warm-up, capture duration, deadline, minimum observation count and allowed miss rate. Repeat matched runs and swap board roles. Archive counts and latency percentiles with configuration and run identifiers.
- [ ] **Implement rollback and recovery.** Store the prior version, add operator approval, and wait for the matching acknowledgment before showing restoration. Collect a separate recovery window. Exercise an offline canary and a rollback timeout. Show restoration and health recovery separately in the UI.

## Gate

- [ ] `cmake -S firmware -B build/firmware-host -DFLEET_HOST_TESTS=ON`, `cmake --build build/firmware-host`, and `ctest --test-dir build/firmware-host --output-on-failure` pass with the host-test target introduced here.
- [ ] The documented Pico build produces a UF2, and both physical boards pass boot and status checks.
- [ ] Phase 1 automated checks pass. The hardware demo shows a real pause, a confirmed rollback, and measured recovery without promoting other targets.

**Evidence**

Pending implementation.

### Hardware-free checkpoint

The simulator now supports operator-approved rollback for a confirmed canary
paused by a measured regression. It issues a distinct rollback command, waits
for the device acknowledgment, and checks a separately identified recovery
window. An unconfirmed candidate is ineligible for this rollback flow. A timeout
keeps the old confirmed version visible and does not claim recovery.

Local evidence: 17 backend tests and three WebKit journeys passed, including
rollback with the model unavailable. Physical timing, USB reconnect, Pico
firmware, and Wokwi checks remain pending.
