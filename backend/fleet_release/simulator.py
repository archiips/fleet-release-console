def response(command, rollout, now, devices):
    device = devices[command["device_id"]]
    simulation = device.get("simulation", {})
    if device["kind"] != "virtual" or simulation.get("offline"):
        return None
    if now < max(command["sent_at"] + 1, simulation.get("ack_after", 0)):
        return None
    if command["device_id"] == rollout["canary"] and rollout["scenario"] == "missing_ack":
        return None
    return {
        "schema_version": 1,
        "kind": "ack",
        "event_id": f'{command["operation_id"]}:ack',
        "device_id": command["device_id"],
        "operation_id": command["operation_id"],
        "configuration_version": command["configuration_version"],
    }


def comparison(rollout, command, now, devices, *, recovery=False):
    if any(devices[key]["kind"] != "virtual" or devices[key].get("simulation", {}).get("offline")
           for key in (rollout["canary"], rollout["baseline"])):
        return []
    if rollout["scenario"] in {"missing_data", "host_benchmark"} or now < rollout["observing_since"] + 1:
        return []
    run_id = command["operation_id"] if recovery else rollout["id"]
    common = {
        "schema_version": 1,
        "kind": "measurement",
        "operation_id": command["operation_id"],
        "run_id": run_id,
        "scheduled": 20,
        "completed": 20,
    }
    return [
        {**common, "event_id": f"{run_id}:baseline", "device_id": rollout["baseline"],
         "configuration_version": rollout["baseline_version"], "late": 0},
        {**common, "event_id": f"{run_id}:candidate", "device_id": rollout["canary"],
         "configuration_version": command["configuration_version"],
         "late": 0 if recovery else 8 if rollout["scenario"] == "regression" else 1},
    ]
