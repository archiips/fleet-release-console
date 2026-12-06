"""Run matched host workload trials outside the rollout transaction."""

import io
import json
from zipfile import ZIP_DEFLATED, ZipFile

from .host_benchmark import MISS_LIMIT, read_trial, schedule, summarize


def measure(binary, *, recovery):
    records = {}
    schedules = []
    for role, mode in (("baseline", "immediate"), ("candidate", "immediate" if recovery else "batched")):
        trace, rows = read_trial(binary, "burst", mode, timeout=2)
        if len(rows) != 84:
            raise ValueError("Expected 84 scheduled readings")
        schedules.append(schedule(rows))
        records[role] = (summarize(rows), trace)
    if schedules[0] != schedules[1]:
        raise ValueError("Host measurement schedules differ")
    return records


def settings():
    return {
        "workload": "burst",
        "scheduled_readings": 84,
        "group_size": 7,
        "group_interval_us": 36000,
        "reading_interval_us": 400,
        "deadline_us": 10000,
        "max_batch_wait_us": 22000,
        "baseline_max_miss_rate": MISS_LIMIT,
        "batch_size": {"baseline": 1, "candidate": 4, "recovery": 1},
    }


def report_archive(state, rollout_id):
    rollout = next((item for item in [state["active"], *state["history"]]
                    if item and item["id"] == rollout_id and item["scenario"] == "host_benchmark"), None)
    if rollout is None:
        return None

    commands = [command for command in state["commands"] if command["rollout_id"] == rollout_id]
    operations = {command["operation_id"] for command in commands}
    traces = {}
    summaries = {}
    for event in state["events"]:
        if (event.get("source") != "host_benchmark" or not event["accepted"]
                or event["operation_id"] not in operations or "trace_csv" not in event):
            continue
        baseline = event["device_id"] == rollout["baseline"]
        recovery = event["run_id"] != rollout_id
        name = ("recovery-baseline" if baseline else "recovery") if recovery else (
            "baseline" if baseline else "candidate"
        )
        filename = f"{name}.csv"
        traces[filename] = event["trace_csv"]
        summaries[name] = {key: value for key, value in event.items() if key != "trace_csv"}
        summaries[name]["file"] = filename
    if not {"baseline", "candidate"} <= summaries.keys():
        return None

    report = {
        "schema_version": 1,
        "source": "laptop monotonic clock",
        "acknowledgments": "simulated devices",
        "rollout": {key: value for key, value in rollout.items() if key != "investigation"},
        "settings": rollout.get("benchmark_settings") or settings(),
        "settings_provenance": "recorded at rollout start" if "benchmark_settings" in rollout else "original benchmark preset",
        "commands": commands,
        "measurements": summaries,
    }
    archive = io.BytesIO()
    with ZipFile(archive, "w", ZIP_DEFLATED) as bundle:
        bundle.writestr("report.json", json.dumps(report, indent=2) + "\n")
        for filename, trace in traces.items():
            bundle.writestr(filename, trace)
    return archive.getvalue()
