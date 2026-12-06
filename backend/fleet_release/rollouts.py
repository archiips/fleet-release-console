from pathlib import Path
from uuid import uuid4

from . import simulator
from .host_benchmark import MISS_LIMIT
from .live_benchmark import settings
from .protocol import Command, parse_event
from .storage import Storage

ACTIVE = {"canary", "observing", "promoting", "rolling_back", "verifying_recovery"}
TIMEOUT = 5
ACK_PHASES = {"canary", "promoting", "rolling_back"}


class Rollouts:
    def __init__(self, path):
        self.path = Path(path)
        ids = ("pico-01", "pico-02", "pico-03")
        devices = {
            device_id: {"id": device_id, "kind": "virtual", "confirmed_version": "v1",
                        "requested_version": None}
            for device_id in ids
        }
        self.storage = Storage(self.path, {
            "devices": devices, "active": None, "commands": [], "events": [], "history": [],
        })

    def snapshot(self):
        return self.storage.snapshot()

    def start(self, scenario, now):
        with self.storage.update() as state:
            previous = state["active"]
            if previous and previous["status"] in ACTIVE:
                raise ValueError("A rollout is already in progress")
            if previous:
                state["history"].append(previous)
            state["active"] = {
                "id": uuid4().hex,
                "scenario": scenario,
                "status": "canary",
                "reason": None,
                "canary": "pico-01",
                "baseline": "pico-03",
                "targets": ["pico-01", "pico-02"],
                "version": f"v{len(state['history']) + 2}",
                "baseline_version": state["devices"]["pico-03"]["confirmed_version"],
                "prior_versions": {key: state["devices"][key]["confirmed_version"]
                                   for key in ("pico-01", "pico-02")},
                "policy": {"min_samples": 20, "max_miss_increase": 0.1, "timeout": TIMEOUT},
                "started_at": now,
            }
            if scenario == "host_benchmark":
                state["active"]["benchmark_settings"] = settings()
            self._dispatch(state, "pico-01", now)
        return state

    def control(self, device_id, action, now):
        with self.storage.update() as state:
            device = state["devices"].get(device_id)
            if not device or device["kind"] != "virtual":
                raise KeyError(device_id)
            control = device.setdefault("simulation", {})
            if action in {"disconnect", "reconnect"}:
                control["offline"] = action == "disconnect"
                if action == "reconnect":
                    control.pop("ack_after", None)
            elif action == "delay_ack":
                control["ack_after"] = now + 3
        return device

    def store_investigation(self, rollout_id, report):
        with self.storage.update() as state:
            rollout = state["active"]
            if not rollout or rollout["id"] != rollout_id:
                raise ValueError("The selected incident is no longer current")
            rollout["investigation"] = report

    def rollback(self, rollout_id, now):
        with self.storage.update() as state:
            rollout = state["active"]
            if not rollout or rollout["id"] != rollout_id:
                raise ValueError("The selected rollout is no longer current")
            if rollout["status"] != "paused" or rollout["reason"] != "deadline_regression":
                raise ValueError("Only a confirmed canary paused for regression can be rolled back")
            device_id = rollout["canary"]
            prior = rollout["prior_versions"][device_id]
            self._dispatch(state, device_id, now, version=prior)
            rollout.update(status="rolling_back", rollback_version=prior)
        return state

    @staticmethod
    def _dispatch(state, device_id, now, *, version=None):
        rollout = state["active"]
        command = Command(
            schema_version=1, operation_id=uuid4().hex, rollout_id=rollout["id"],
            device_id=device_id, configuration_version=version or rollout["version"],
        )
        state["commands"].append({**command.model_dump(), "sent_at": now, "confirmed": False})
        state["devices"][device_id]["requested_version"] = command.configuration_version

    def receive(self, data, now):
        event = parse_event(data)
        with self.storage.update() as state:
            self._receive(state, event.model_dump(), now)
        return state

    @staticmethod
    def _receive(state, event, now):
        if any(saved["event_id"] == event["event_id"] for saved in state["events"]):
            return
        rollout = state["active"]
        match = next((
            command for command in state["commands"]
            if rollout and command["rollout_id"] == rollout["id"]
            and command["operation_id"] == event.get("operation_id")
        ), None)
        accepted = False
        if match and rollout["status"] in ACTIVE:
            if event["kind"] == "ack":
                accepted = (
                    not match["confirmed"] and match["device_id"] == event["device_id"]
                    and match["configuration_version"] == event["configuration_version"]
                    and now < match["sent_at"] + rollout["policy"]["timeout"]
                )
                if accepted:
                    match["confirmed"] = True
                    device = state["devices"][event["device_id"]]
                    device["confirmed_version"] = event["configuration_version"]
                    device["requested_version"] = None
                    if rollout["status"] == "canary":
                        rollout.update(status="observing", observing_since=now)
                    elif rollout["status"] == "promoting":
                        rollout["status"] = "complete"
                    elif rollout["status"] == "rolling_back":
                        rollout.update(status="verifying_recovery", observing_since=now)
            elif event["kind"] == "measurement" and rollout["status"] in {"observing", "verifying_recovery"}:
                recovery = rollout["status"] == "verifying_recovery"
                expected_run = match["operation_id"] if recovery else rollout["id"]
                expected = {
                    rollout["canary"]: rollout["rollback_version"] if recovery else rollout["version"],
                    rollout["baseline"]: rollout["baseline_version"],
                }
                accepted = (
                    match["device_id"] == rollout["canary"] and match["confirmed"]
                    and event["run_id"] == expected_run
                    and match["configuration_version"] == expected[rollout["canary"]]
                    and expected.get(event["device_id"]) == event["configuration_version"]
                    and rollout["observing_since"] <= now < rollout["observing_since"] + rollout["policy"]["timeout"]
                )
        state["events"].append({**event, "accepted": accepted, "received_at": now})

    @staticmethod
    def _pause(rollout, reason, now):
        rollout.update(status="paused", reason=reason, paused_at=now)

    def tick(self, now, *, simulate=True):
        with self.storage.update() as state:
            rollout = state["active"]
            if not rollout or rollout["status"] not in ACTIVE:
                return state
            commands = [item for item in state["commands"] if item["rollout_id"] == rollout["id"]]
            command = commands[-1]
            status = rollout["status"]
            timeout = rollout["policy"]["timeout"]
            if status in ACK_PHASES:
                if now >= command["sent_at"] + timeout:
                    if status == "rolling_back":
                        rollout.update(status="rollback_failed", recovery_reason="rollback_ack_timeout")
                    else:
                        self._pause(rollout, "ack_timeout" if status == "canary" else "target_ack_timeout", now)
                elif simulate:
                    event = simulator.response(command, rollout, now, state["devices"])
                    if event:
                        self._receive(state, parse_event(event).model_dump(), now)
            else:
                if simulate and now < rollout["observing_since"] + timeout:
                    for event in simulator.comparison(
                        rollout, command, now, state["devices"], recovery=status == "verifying_recovery",
                    ):
                        self._receive(state, parse_event(event).model_dump(), now)
                self._evaluate(state, command, now)
        return state

    def receive_host_comparison(self, operation_id, records, now):
        with self.storage.update() as state:
            rollout = state["active"]
            if not rollout or rollout["scenario"] != "host_benchmark" or rollout["status"] not in {
                "observing", "verifying_recovery",
            }:
                return
            command = state["commands"][-1]
            if command["operation_id"] != operation_id:
                return
            recovery = rollout["status"] == "verifying_recovery"
            run_id = operation_id if recovery else rollout["id"]
            for role, device, version in (
                ("baseline", rollout["baseline"], rollout["baseline_version"]),
                ("candidate", rollout["canary"], command["configuration_version"]),
            ):
                stats, csv = records[role]
                event = parse_event({
                    "schema_version": 1, "kind": "measurement", "event_id": f"{run_id}:{role}",
                    "device_id": device, "operation_id": operation_id, "configuration_version": version,
                    "run_id": run_id, **{key: stats[key] for key in ("scheduled", "completed", "late")},
                }).model_dump()
                if not any(item["event_id"] == event["event_id"] for item in state["events"]):
                    self._receive(state, event, now)
                    state["events"][-1].update(source="host_benchmark", timing=stats, trace_csv=csv)
            self._evaluate(state, command, now)

    def _evaluate(self, state, command, now):
        rollout = state["active"]
        policy = rollout["policy"]
        recovery = rollout["status"] == "verifying_recovery"
        paired = {
            event["device_id"]: event for event in state["events"]
            if event["kind"] == "measurement" and event["accepted"]
            and event["operation_id"] == command["operation_id"]
            and event["scheduled"] >= policy["min_samples"]
        }
        baseline = paired.get(rollout["baseline"])
        candidate = paired.get(rollout["canary"])
        if baseline and candidate and baseline["scheduled"] == candidate["scheduled"]:
            baseline_misses = baseline["scheduled"] - baseline["completed"] + baseline["late"]
            candidate_misses = candidate["scheduled"] - candidate["completed"] + candidate["late"]
            if rollout["scenario"] == "host_benchmark" and baseline_misses > MISS_LIMIT * baseline["scheduled"]:
                if recovery:
                    rollout.update(status="rollback_failed", recovery_reason="insufficient_recovery_evidence")
                else:
                    self._pause(rollout, "insufficient_evidence", now)
            elif (candidate_misses - baseline_misses) > policy["max_miss_increase"] * baseline["scheduled"]:
                if recovery:
                    rollout.update(status="rollback_failed", recovery_reason="recovery_regression")
                else:
                    self._pause(rollout, "deadline_regression", now)
            elif recovery:
                rollout.update(status="recovered", recovered_at=now)
            else:
                rollout["status"] = "promoting"
                self._dispatch(state, "pico-02", now)
        elif now >= rollout["observing_since"] + policy["timeout"]:
            if recovery:
                rollout.update(status="rollback_failed", recovery_reason="insufficient_recovery_evidence")
            else:
                self._pause(rollout, "insufficient_evidence", now)
