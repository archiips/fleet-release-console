# Fleet Release Console

Try a settings change on one device before it reaches the rest of the fleet.
The console compares that test device with one on the old settings, pauses when
readings start missing their deadlines, and lets an operator undo the change
and verify recovery.

**[Open the interactive demo](https://fleet-release-console.vercel.app/)** ·
**[Replay the measured benchmark](https://fleet-release-console.vercel.app/#measured)** ·
**[Run locally](#quickstart)**

![Fleet rollout demo showing the test device and the option to restore its old settings](docs/images/rollout-demo.png)

## What to try

| If you want to… | Start here |
| --- | --- |
| See how a rollout pauses and recovers | Open the public demo and select **Send the update to one device**. The interactive 3D bench uses simulated devices and a saved investigation report. |
| See what an average can hide | In the benchmark replay, select **Send 7 readings**. Across the captured laptop run, the new settings averaged 9.73 ms, while 36 of 84 readings missed their 10 ms deadline. |
| Run your own rollout | Follow the quickstart below. The Python simulator runs locally with the React console and SQLite. |
| Run a rollout on fresh laptop timings | Enable the [live laptop benchmark](docs/host-benchmark.md#run-the-benchmark-from-the-live-console), then test the update and download the traces from the console. |
| Reproduce the performance experiment | Build the C++ workload, run matched trials, and inspect the CSVs using the [benchmark guide](docs/host-benchmark.md). |

![Benchmark replay showing seven readings finished on the old settings and three overdue on the new settings](docs/images/benchmark-queue.png)

## Quickstart

You need Git, [uv](https://docs.astral.sh/uv/getting-started/installation/),
Python 3.12 or newer, and Node.js 22.20 or newer in the Node 22 line. The
default simulator runs without boards, a broker, or a model. If needed, uv
can install Python with `uv python install 3.13`.

**Terminal 1 — start the API**

```sh
git clone https://github.com/archiips/fleet-release-console.git
cd fleet-release-console/backend
uv sync --locked
uv run --locked uvicorn fleet_release.api:app --host 127.0.0.1 --port 8000
```

**Terminal 2 — start the web app from the repository root**

```sh
npm --prefix web ci
npm --prefix web run dev
```

Open [the local console](http://127.0.0.1:5173). Choose **Measured regression**
and click **Start rollout**. Once the rollout pauses, open the incident evidence,
then select **Approve canary rollback**. Wait for **Recovery verified**. Try
**Healthy update** to see a release reach the remaining device.

Use Ctrl+C in both terminals to stop. To start with a fresh database and keep
the previous evidence, restart the API from `backend/` with
`FLEET_DB=fresh-demo.sqlite3 uv run --locked uvicorn fleet_release.api:app`.

## Optional capabilities

| Capability | Guide |
| --- | --- |
| Run a local Ollama investigation with evidence links | [Local model setup](docs/local-llm.md) and [evaluation results](docs/investigator-evaluation.md) |
| Compare measured latency and test an Ollama-proposed follow-up | [Laptop benchmark and reproducible commands](docs/host-benchmark.md) |
| Flash a Pico 2 W and collect USB timing traces | [Firmware build and capture guide](firmware/README.md) |
| Run MQTT or trigger a virtual disconnect from Node-RED | [Optional local MQTT and Node-RED](docs/simulation-and-integrations.md#optional-local-mqtt-and-node-red) |

## Test a change

From the repository root, after installing dependencies with the quickstart:

```sh
uv run --project backend --locked python -m pytest backend/tests -q
npm --prefix web run build
```

Stop the development servers before running Playwright. It starts its own
API and frontend.

```sh
cd web
npx playwright install webkit
npm test
```

See [benchmark guide](docs/host-benchmark.md)
for the C++ benchmark and report format. If you’re fixing a rollout or
timing issue, include the scenario, expected decision, actual outcome, and
reproduction command with the change.

## Project layout and status

| Path | What lives there |
| --- | --- |
| [`backend/`](backend/) | Python API, rollout policy, simulator, SQLite persistence, and local investigator |
| [`firmware/`](firmware/) | C++ workload, host runner, and Pico 2 W build |
| [`web/`](web/) | Local React console and browser-only showcase |
| [`infra/`](infra/) | Optional Mosquitto broker and Node-RED flow |
| [`docs/`](docs/) | System design, evaluation, and [phase checklists](docs/plans/README.md) |

The simulator, laptop benchmark, and local model integration have been exercised.
The Pico 2 W image builds, and the USB capture tool has been tested using a
virtual serial port. Physical boot, board timings, and a mixed-fleet rollout
remain open. See the [Phase 2 checklist](docs/plans/02-devices-and-measurement.md).
The [GPU inference guide](docs/gpu-inference.md) covers the local simulated
walkthrough, single-GPU benchmark, and CUDA C++ operator experiment. The
[Phase 6 checklist](docs/plans/06-gpu-inference-validation.md) tracks verification.

<details>
<summary>Build the showcase and component credits</summary>

Run `npm --prefix web run build:showcase` to produce the static site in
`web/dist`. To preview the development version locally, visit
[`/project.html`](http://127.0.0.1:5173/project.html) on the Vite server.
Production uses the repository’s Vercel configuration.

The showcase uses adapted 21st.dev Magic UI components.
See the [component license](web/src/demo/magic-ui/LICENSE).

</details>
