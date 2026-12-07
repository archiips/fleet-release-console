# Fleet Release Console

Try a settings change on one device before it reaches the rest of the fleet.
The console compares that test device with one on the old settings, pauses when
readings start missing their deadlines, and lets an operator undo the change
and verify recovery.

**[Open the hosted demo](https://fleet-release-console.vercel.app/)** ·
**[Run locally](#quickstart)** · **[Reproduce the experiments](#experiments)**

![Fleet rollout demo showing the test device and the option to restore its old settings](docs/images/rollout-demo.png)

## What to try

| Walkthrough | What you can see |
| --- | --- |
| Device rollout | Send an update to a simulated device, see the rollout pause, and verify a rollback. |
| Measured laptop benchmark | Replay a burst of readings and see which ones missed their deadlines. |
| GPU inference | In the local showcase, open the measured T4 comparison to inspect a short reply while long jobs share the GPU. |
| Inside an AI reply | Use the local showcase to step through draft verification and how Fleet matches trace and log evidence. Both scenes are illustrative. |

![The 3D replay follows draft tokens through the verifier and shows the rejected token leaving a separate path](docs/images/inference-lab.png)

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

## Experiments

Open the [local showcase](http://127.0.0.1:5173/project.html#inference) while
Vite is running. The standalone showcase build also runs without the API.

- [Device simulation and laptop measurements](docs/host-benchmark.md) explain
  the rollout policy and how to capture fresh timing traces.
- [GPU experiments](docs/gpu-inference.md) cover the Phase 6 and 7 replays,
  configuration, exact commands, and five paired T4 results.
- [Phase 8 workflow](benchmarks/inference/phase8/README.md) explains draft
  comparison inputs, diagnosis controls, and current measurement status.

## Optional capabilities

| Capability | Guide |
| --- | --- |
| Run a local Ollama investigation with evidence links | [Local model setup](docs/local-llm.md) and [evaluation results](docs/investigator-evaluation.md) |
| Compare measured latency and test an Ollama-proposed follow-up | [Laptop benchmark and reproducible commands](docs/host-benchmark.md) |
| Flash a Pico 2 W and collect USB timing traces | [Firmware build and capture guide](firmware/README.md) |
| Run MQTT or trigger a virtual disconnect from Node-RED | [Optional local MQTT and Node-RED](docs/simulation-and-integrations.md#optional-local-mqtt-and-node-red) |

## Contribute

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
See the [roadmap](docs/plans/README.md) for the GPU experiments, their evidence, and remaining checks.

<details>
<summary>Build the showcase and component credits</summary>

Run `npm --prefix web run build:showcase` to produce the static site in
`web/dist`. To preview the development version locally, visit
[`/project.html`](http://127.0.0.1:5173/project.html) on the Vite server.
Production uses the repository’s Vercel configuration.

The showcase uses adapted 21st.dev Magic UI components.
See the [component license](web/src/demo/magic-ui/LICENSE).

</details>
