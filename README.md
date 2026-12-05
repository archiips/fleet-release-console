# Fleet Release Console

Fleet Release Console is a local-first dashboard for rolling out configuration changes to a small device fleet. It deploys a change to one device, checks its health against a device on the previous configuration, and pauses the release if the change causes a regression. A local LLM investigates the incident and points the operator to the evidence. The operator can restore the prior configuration and verify recovery from the same dashboard.

The design uses two USB-connected Raspberry Pi Pico 2 boards for measurable device behavior and a Python simulator for the rest of the fleet. Phase 1 runs the staged rollout with three virtual devices.

- [Product and system design](docs/design.md)
- [Simulation, integrations, and hardware budget](docs/simulation-and-integrations.md)

- [Implementation plan and phase checklists](docs/plans/README.md)
- [Local LLM setup and evaluation](docs/local-llm.md)
- [Run the laptop workload benchmark](docs/host-benchmark.md)

## Run the simulator

Install [uv](https://docs.astral.sh/uv/) and Node.js 22.20 or newer in the Node 22 line. From the project root, start the API in one terminal:

```sh
cd backend
uv sync --locked
uv run uvicorn fleet_release.api:app --host 127.0.0.1 --port 8000
```

In another terminal, from the project root:

```sh
npm --prefix web ci
npm --prefix web run dev
```

Open [the console](http://127.0.0.1:5173). Try **Healthy update** and **Missing acknowledgment**. The canary is `pico-01`, and `pico-03` stays on the baseline. Each run issues a new demo configuration revision. The simulator controls acknowledgment and measurement outcomes. The console preserves the last confirmed revision when an update times out.

Use Ctrl+C in both terminals to stop the simulator. To start a fresh demo without deleting existing evidence, restart the API with a new path, for example `FLEET_DB=fresh-demo.sqlite3 uv run uvicorn fleet_release.api:app`.

## Verify Phase 1

From the project root:

```sh
uv run --project backend --locked python -m pytest backend/tests -q
npm --prefix web run build
```

Stop the development servers before running the browser tests. The tests start their own API and frontend.

```sh
cd web
npx playwright install webkit
npm test
```

## Investigate and recover from a simulated regression

See the [local LLM guide](docs/local-llm.md) for installation, model selection, and troubleshooting.

To enable local AI, run Ollama and select an installed model. For example, start
the API with `FLEET_OLLAMA_MODEL=phi4-mini:latest uv run uvicorn fleet_release.api:app`
from `backend/` if that model is installed. The default model tag is `qwen3:4b`.

1. Choose **Measured regression** and start the rollout.
2. After it pauses, choose **Investigate incident**. The console always shows
   the rule-based explanation. A usable model report also links to its evidence.
3. Choose **Approve canary rollback**. The console waits for device confirmation
   and then checks a separate simulated measurement window.
4. Once **Recovery verified** appears, try a **Healthy update**.

This rollback flow covers a confirmed canary paused for a measured regression.
Timeout cases with an uncertain applied version remain paused. Recovery timing
comes from the simulator. To replay the three local model smoke cases, run
`FLEET_OLLAMA_MODEL=phi4-mini:latest uv run python -m fleet_release.investigator.evaluate`
from `backend/` and review the explanations alongside the expected causes.

## Optional local MQTT and Node-RED

The original simulator works without a broker. To exercise MQTT instead,
install Mosquitto and start it in a separate terminal at the project root:

```sh
mosquitto -c infra/mosquitto.conf
```

Start the API from `backend/` with
`FLEET_MQTT_PORT=1883 uv run --locked uvicorn fleet_release.api:app`.
The API and virtual-device adapter use separate MQTT connections. The service
publishes configuration commands under `fleet/v1/commands/<device-id>` and
measurement requests under `fleet/v1/comparisons/<device-id>`. Devices publish
acknowledgments and measurements under `fleet/v1/events/<device-id>`. Pending
operations are retried from SQLite with the same operation ID. Commands are
published with QoS 1 and without retained state. The broker is loopback-only
and intended for a trusted local demo.

Start Node-RED with the exported control flow in an isolated user directory.
From the project root:

```sh
node_red_dir=$(mktemp -d)
cp infra/node-red-flows.json "$node_red_dir/flows.json"
npx --yes node-red@5.0.10 --userDir "$node_red_dir" --settings "$PWD/infra/node-red-settings.cjs"
```

Open [Node-RED](http://127.0.0.1:1880). The flow has buttons to delay an
acknowledgment by three seconds, disconnect the virtual canary, and reconnect
it. Try disconnecting before starting a healthy rollout, then reconnecting
before the five-second acknowledgment deadline. Disconnect keeps the
simulator offline until reconnect. The API rejects these controls for
nonvirtual devices.

Stop the services with Ctrl+C. For the real broker integration test, install
Mosquitto and run
`FLEET_TEST_MQTT=1 uv run --project backend --locked python -m pytest backend/tests -q`
from the project root. This suite launches its own isolated broker. To run the
browser suite in MQTT mode, keep the documented broker running and use
`FLEET_MQTT_PORT=1883 npm --prefix web test`. Stop the manually started API and
frontend first so Playwright can launch its own servers.

## Device workload development

See [device workload and USB adapter checks](firmware/README.md) for the C++
host replay and simulated serial tests.

## Project showcase

[Open the public interactive demo](https://fleet-release-console.vercel.app/).

With the frontend running, open [the browser-only replay](http://127.0.0.1:5173/project.html).
An interactive Three.js bench shows how the canary moves through update and rollback.
The replay uses synthetic records for the regression, evidence review, and recovery. It works without the API or local model. The regular
console uses the same comparison and timeline components with live rollout
records.

`npm --prefix web run build:showcase` produces the static deployment in
`web/dist`. The root Vercel configuration deploys that entrypoint. See the
[model evaluation report](docs/investigator-evaluation.md) for the expanded
synthetic comparison and how to reproduce it.

The current Vercel project was deployed with the CLI. To update it from a linked
checkout, run `npx vercel deploy --prod` from the repository root. Automatic
deployment on GitHub push depends on connecting this repository in the Vercel
project's Git settings.

The showcase includes adapted Magic UI components from 21st.dev
([Animated Beam](https://dev.21st.dev/@dillionverma/components/animated-beam),
[Number Ticker](https://mcp.21st.dev/@dillionverma/components/number-ticker), and
[Shimmer Button](https://21st.dev/@dillionverma/components/shimmer-button)).
[Component license](web/src/demo/magic-ui/LICENSE).
