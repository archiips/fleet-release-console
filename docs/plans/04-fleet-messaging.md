# Phase 4 — Fleet messaging and scenarios

[Implementation plan](README.md) · [Phase 3](03-local-investigator.md)

**Goal**

Run one rollout across the physical and virtual fleet through a local broker, with repeatable failure controls.

## To do

- [x] **Run Mosquitto locally.** Add broker configuration under `infra/` and declare command topics by device ID and inbound event topics. Restrict the listener to the local development surface. Keep transport-specific routing out of rollout policy. [Mosquitto MQTT topics](https://mosquitto.org/man/mqtt-7.html)
- [ ] **Connect both adapters.** Publish the same events from the simulator and USB bridge. Use at-least-once delivery handling and existing event identities. Commands should not be retained as state. Verify replay and broker reconnection with persisted operation IDs and application acknowledgments.
- [ ] **Add Node-RED simulator controls.** Export a flow for delayed acknowledgment, disconnect and reconnect. Route it to simulator scenario controls. Reject physical device IDs at the simulator command boundary. Verify each button in a live demo and exercise the equivalent scenario from automated tests.
- [ ] **Scale the demo.** Use two physical boards and 18 virtual devices. Pause on a physical regression and verify that the remaining targets never receive the candidate. Run a healthy rollout and confirm each target receives and acknowledges its intended configuration.
- [ ] **Exercise restart and delayed messages.** Restart the service after a command is delivered but before acknowledgment processing. Inject duplicate and stale events. Verify the dashboard restores the correct record and the service neither double-advances nor reports a false confirmation.

## Gate

- [ ] Backend and browser suites pass with the local broker and in the original simulator mode. Document the broker test launch and cleanup commands.
- [ ] The live mixed-fleet demo passes. Record which devices were physical, per-target outcomes, and what happened across restart and reconnect.
- [x] Check that Node-RED scenario actions are rejected for physical device IDs at the simulator API boundary.

**Evidence**

### Virtual-fleet checkpoint

The virtual-device adapter and the controller use separate MQTT clients in the
API process. SQLite remains the source of pending command intent. The local
simulator can still run without a broker. Node-RED connects through the
simulation-only HTTP control endpoint, which rejects physical device IDs.

- `FLEET_TEST_MQTT=1 uv run --project backend --locked python -m pytest backend/tests -q` — 21 passed with Mosquitto 2.1.4. The integration test observed delivery of the canary command before restarting the API, resumed the original operation, and replayed duplicate and stale acknowledgments.
- `npm --prefix web run build` — passed.
- `npm --prefix web test` and `FLEET_MQTT_PORT=1883 npm --prefix web test` with the local broker running — three browser journeys passed in each mode.
- Node-RED 5.0.10 loaded the checked-in flow. Invoking the three Inject actions through its local admin endpoint produced the expected delay, disconnect, and reconnect state in the simulator. The editor layout was not reviewed manually.

The physical USB adapter and mixed-fleet run remain open. Broker loss in the
middle of a rollout was not exercised separately from API restart. The virtual
simulator and broker services were stopped after verification.
