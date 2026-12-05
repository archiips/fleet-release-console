# Simulation, integrations, and hardware

## Three ways to exercise the system

- **Fleet simulation.** Python virtual devices use the shared command and event formats. A scenario defines device identity, current version, response timing, and expected outcomes. Use it to reproduce success, a missing acknowledgment, a duplicate message, and a reconnect. Start with three devices. A demo may expand to 18 virtual devices and two physical boards.
- **Firmware emulation.** Wokwi supports the Pico 2 with partial peripheral emulation. Use it to check firmware startup, configuration validation, and reported status once the chosen firmware build and interface are verified in Wokwi. Use short CI checks if they fit the available quota. Physical boards provide the performance results. [Pico 2 support](https://docs.wokwi.com/parts/board-pi-pico-2), [Wokwi CI](https://docs.wokwi.com/wokwi-ci/getting-started)
- **Repeatable inputs.** Use a fixed or seeded sequence of sensor-like readings. Both physical boards process the same sequence. Virtual devices can replay labeled example metrics for fleet and interface checks.

## Integration choices

| Integration | Purpose | When it belongs |
| --- | --- | --- |
| Eclipse Mosquitto | Run a local MQTT broker for configuration commands, device status, and measurements. The USB bridge speaks MQTT on behalf of each physical board. | Once a simulated rollout and a USB device work through the shared event model. Exercise reconnect and duplicate delivery through the broker. [Mosquitto](https://mosquitto.org/) |
| Node-RED | Provide a visual panel for triggering a virtual device disconnect, reconnect, or delayed acknowledgment. Commands target simulated scenarios. | After the simulator has repeatable scenarios. Keep scenario behavior in Python so the same cases can run unattended. [Node-RED MQTT publishing](https://cookbook.nodered.org/mqtt/publish-to-topic) |
| Ollama | Run the investigator on the laptop with structured output. Add read-only tool calls once the summary-based investigator has an evaluation baseline. | Once a real incident includes enough evidence to investigate. [Structured outputs](https://docs.ollama.com/capabilities/structured-outputs), [Tool calling](https://docs.ollama.com/capabilities/tool-calling) |
| GitHub Actions | Run the simulator and service checks without attached boards. Optionally run a short Wokwi firmware check as a separate job. | Once each check can reproduce its scenario independently. |
| AWS IoT Jobs | Reference design for rollout and abort behavior. A later experiment can connect one virtual device to the managed service. | Optional extension. The core demo runs locally and owns its rollout logic. [AWS IoT Jobs](https://docs.aws.amazon.com/iot/latest/developerguide/jobs-configurations-details.html) |

## Hardware budget

The simulated version uses an existing laptop and can start at $0. Allow $25–$40 for a typical physical setup, with a $50 ceiling including shipping and tax. These are budgeting figures, not a stocked shopping cart.

| Item | Budget |
| --- | --- |
| Two Raspberry Pi Pico 2 boards | $10 at the manufacturer's $5 list price per board. [Raspberry Pi pricing](https://www.raspberrypi.com/news/raspberry-pi-pico-2-our-new-5-microcontroller-board-on-sale-now/) |
| Two Micro-USB data cables | $0 if available already. Allow roughly $6–$16 if buying both. Choose the laptop-side connector to match the ports or hub. |
| Hub or adapters | $0 if suitable ports are available. Reserve up to $15 if needed, subject to the total cap. |
| Local software and model | No planned recurring charge. Check model latency and memory use on the laptop before buying additional hardware. |

The USB setup supplies power and data. The seeded workload avoids an initial sensor purchase. A sensor or enclosure can be added if it improves a specific demonstration.
