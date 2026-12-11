"""Convert one matched host benchmark report trial into release-gate evidence."""

from .gate import Evidence, Target


def adapt_host_report(
    report: dict, observed: Target, workload_id: str, scenario: str, trial: int,
) -> Evidence:
    # The runner checks identical arrival schedules before writing each pair.
    pairs = report["scenarios"].get(scenario, [])
    matching = [pair for pair in pairs if pair["trial"] == trial]
    if len(matching) != 1:
        raise ValueError(f"expected one matching host benchmark trial {trial}")
    pair = matching[0]
    deadlines = pair.get("deadlines_us")
    if not isinstance(deadlines, list) or len(deadlines) != 1:
        raise ValueError("host benchmark trial must record a common deadline")
    windows = pair.get("windows", {})
    if not {"immediate", "batched"}.issubset(windows):
        raise ValueError("host benchmark trial must record both collection windows")
    clock = report["host_timing"]
    if type(clock) is not bool:
        raise ValueError("host benchmark report must identify the timing source")
    source = "host" if clock else "scripted"
    measurements = {}
    for side, mode in (("baseline", "immediate"), ("candidate", "batched")):
        counts = pair[side]
        window = windows[mode]
        measurements[side] = {
            "artifact_id": getattr(observed, f"{side}_id"),
            "workload_id": f"{workload_id}:{scenario}:{source}",
            "deadline_us": deadlines[0],
            "started_at": window["started_at"],
            "ended_at": window["ended_at"],
            "closed": True,
            "scheduled": counts["scheduled"],
            "completed": counts["completed"],
            "late": counts["late"],
        }
    return Evidence(schema_version=1, **observed.model_dump(), **measurements)
