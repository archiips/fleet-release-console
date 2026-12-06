"""Run matched host workload trials outside the rollout transaction."""

from .host_benchmark import read_trial, schedule, summarize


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
