# Host workload benchmark

The benchmark runs the portable C++ device workload on a laptop using a monotonic clock. Run it before flashing boards to check whether a configuration meets per-reading deadlines. The same input schedule can later be used on hardware.

## Reproduce

From the repository root, with CMake, a C++17 compiler, and uv installed:

```sh
cmake -S firmware -B build/firmware-host -DFLEET_HOST_TESTS=ON -DFLEET_HOST_BENCHMARK=ON -DCMAKE_BUILD_TYPE=Release
cmake --build build/firmware-host
ctest --test-dir build/firmware-host --output-on-failure
(cd backend && uv run --locked python -m fleet_release.host_benchmark \
  ../build/firmware-host/fleet_host_benchmark ../build/host-benchmark-run --verify-rollback)
```

Choose a new output directory for each run. Each CSV records scheduled time, deadline, wait before processing, processing time, and total latency in microseconds. Blank timings represent readings that never completed within the capture window. The JSON records counts, p95, run order, both gate decisions, and recovery results.

## Experiment

Each trial compares immediate processing with batches of up to four and a 22 ms maximum batch wait. The 10 ms deadline and input schedule stay fixed. There are 84 readings per run. The driver admits all due readings even when the process wakes up late. Five pairs run per scenario by default, and configuration order alternates to reduce order effects.

The average-only check passes when the candidate mean is at or below 10 ms. The deadline gate counts every late or unfinished reading, pauses if a healthy baseline is followed by a candidate above the 5% miss limit, and withholds judgment if the baseline itself exceeds that limit. The optional rollback flag approves a separate run with the old settings for each paused pair.

| Scenario | Workload | Average-only | Deadline gate |
| --- | --- | --- | --- |
| Steady | One reading every 1.5 ms | Pass in 5/5 | Pass in 5/5 |
| Burst | Seven readings 0.4 ms apart, every 36 ms | Pass in 5/5 | Pause in 5/5 |
| Shared stall | Steady arrivals with an injected 30 ms servicing pause in both configurations | Pass in 5/5 | Inconclusive in 5/5 |

In the recorded host run, the batched burst mean was 9.72–9.75 ms, yet 36 of 84 readings missed the deadline in every trial. The immediate baseline missed zero. Candidate p95 queue time was about 22.2 ms, while p95 processing time was 0–1 µs at the clock's resolution. All five separate rollback runs met the deadline gate.

These figures reflect one laptop run with synthetic input arrivals. Repeat runs can vary with host scheduling. The shared stall is controlled by the benchmark. The results characterize this workload and these settings on the host. Hardware timing remains a separate checkpoint. The public showcase replays the three CSV captures from the first burst comparison and recovery. The showcase runs in the browser and serves the recorded readings.

## Ask Ollama for a follow-up

Start local Ollama with an installed model. From the repository root:

```sh
(cd backend && FLEET_OLLAMA_MODEL=phi4-mini:latest uv run --locked python -m fleet_release.host_benchmark \
  ../build/firmware-host/fleet_host_benchmark ../build/host-benchmark-investigation --investigate)
```

The model receives measured summary statistics and proposes one of two experiments. It can repeat the candidate to check reproducibility, or restore the previous batch size and replay the same arrivals. The CLI displays the proposal and runs it only after the operator types `yes`. Python calculates the result, validates the matching schedule, and saves `burst-followup.csv` alongside the report. A declined or unavailable proposal leaves the original benchmark results available.

In a local smoke run, `phi4-mini:latest` proposed restoring the batch size. After approval, the workload completed all 84 readings on time. This run checks the integration and the approval flow. Model experiment selection can vary.

## Pull request verification

GitHub Actions runs the same C++ workload on a scripted clock. The check must
pass the steady case, pause the batched burst, withhold judgment after a shared
stall, and verify the old settings in a fresh recovery run. It also checks
that the average-only rule misses the scripted burst regression.

The Actions run summary shows the decisions. Download
`rollout-benchmark-evidence` from the run to inspect the CSVs and reports.
`benchmark-contract/` contains scripted inputs and timings.
`benchmark-runner/` contains three wall-clock trials for diagnosis. Their
timing decisions are recorded for review and are independent of the
scripted-clock assertions. Both datasets come from runner workloads.

To reproduce the required decision check locally after building the host target:

```sh
(cd backend && uv run --locked python -m fleet_release.host_benchmark \
  ../build/firmware-host/fleet_host_benchmark ../build/benchmark-contract \
  --trials 1 --check-contract)
```

## Run the benchmark from the live console

Build the laptop executable using the CMake commands above. Stop any existing
API server and start it again from the repository root:

```sh
(cd backend && FLEET_BENCHMARK_BINARY=../build/firmware-host/fleet_host_benchmark \
  uv run --locked uvicorn fleet_release.api:app --host 127.0.0.1 --port 8000)
```

With the web dev server running, select **Live laptop benchmark** and click
**Test update**. The service runs the same 84-reading input once with
immediate processing and once with batching. The console uses those fresh
measurements for the rollout decision. Open **Candidate measurement** to
compare the p95 queue and processing times, and download the per-reading CSV.
Approve rollback to collect a new baseline and a new run on the restored
immediate-processing settings. The CSVs remain available after reload.

Choose **Replay this run** below the rollout controls to animate the timings
from that rollout. **Send 7 readings** plays the selected reading group.
After recovery, **Show restored settings** adds the post-rollback trace.

Version confirmations come from the in-process virtual devices. Benchmark
results come from the host workload using its monotonic clock. This mode
requires the in-process transport. When the executable fails or a matched
pair is missing, the release waits for evidence and then pauses. A baseline
that misses more than 5% of readings also holds the release for insufficient
evidence. The console's existing rollout policy compares the candidate's
deadline-miss rate with the baseline's.

### Download a rollout report

After the first matched comparison, choose **Download run report** next to
**Replay this run**. The ZIP contains the original baseline and candidate
CSVs. Download it again after recovery to include the new recovery baseline and
restored-settings CSV. `report.json` records the decision, policy, benchmark
settings, commands, and measurement summaries. Use the reproduction commands
above to rerun the same workload on another laptop.
