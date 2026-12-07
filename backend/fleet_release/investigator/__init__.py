import json
import os
from typing import Literal
from urllib.request import Request, urlopen

from pydantic import BaseModel, Field, ValidationError


class Report(BaseModel):
    cause: Literal["deadline_regression", "ack_timeout", "target_ack_timeout", "insufficient_evidence"]
    explanation: str = Field(min_length=1, max_length=1200)
    evidence_ids: list[str] = Field(min_length=1, max_length=5)
    next_check: str = Field(min_length=1, max_length=500)


SUMMARIES = {
    "deadline_regression": "The canary exceeded the allowed increase in deadline misses compared with the baseline.",
    "ack_timeout": "The canary did not provide a matching acknowledgment before the deadline.",
    "target_ack_timeout": "A remaining target did not provide a matching acknowledgment before the deadline.",
    "insufficient_evidence": "The service did not receive enough matched measurements to promote the rollout.",
}


def ollama_json(schema, instructions, snapshot, *, options=None):
    payload = {
        "model": os.environ.get("FLEET_OLLAMA_MODEL", "qwen3:4b"),
        "stream": False,
        "think": False,
        "format": schema,
        "messages": [
            {"role": "system", "content": instructions},
            {"role": "user", "content": json.dumps(snapshot)},
        ],
    }
    if options is not None:
        payload["options"] = options
    request = Request(
        "http://127.0.0.1:11434/api/chat", data=json.dumps(payload).encode(),
        headers={"Content-Type": "application/json"},
    )
    with urlopen(request, timeout=20) as response:
        return json.loads(json.load(response)["message"]["content"])


def ollama(snapshot):
    return ollama_json(Report.model_json_schema(), (
        "Explain this rollout incident using only its supplied records. "
        "Cite record IDs and never infer a root cause that the evidence does not establish. "
        "The pause reason describes the observed symptom. Preserve uncertainty about its cause. "
        "If the record cannot explain the incident, say so and suggest a read-only check."
    ), snapshot)


def investigate(state, *, generate=ollama):
    rollout = state["active"]
    reason = rollout["reason"]
    summary = SUMMARIES[reason]
    commands = [record for record in state["commands"]
                if record["rollout_id"] == rollout["id"]
                and record["configuration_version"] == rollout["version"]]
    operation_ids = {record["operation_id"] for record in commands}
    records = [{"id": record["operation_id"], "kind": "command",
                "device_id": record["device_id"], "confirmed": record["confirmed"]}
               for record in commands]
    records += [
        {"id": event["event_id"], **{
            key: event[key] for key in ("kind", "device_id", "configuration_version", "scheduled", "completed", "late", "source", "timing")
            if key in event
        }}
        for event in state["events"]
        if event["accepted"] and event.get("operation_id") in operation_ids
    ][-16:]
    policy_keys = {
        "deadline_regression": ("max_miss_increase",),
        "insufficient_evidence": ("min_samples",),
        "ack_timeout": ("timeout",),
        "target_ack_timeout": ("timeout",),
    }
    relevant_policy = {key: rollout["policy"][key] for key in policy_keys[reason]}
    snapshot = {"source": "laptop benchmark" if rollout["scenario"] == "host_benchmark" else "simulation", "reason": reason, "summary": summary,
                "policy": relevant_policy, "records": records}
    outcome = {"rollout_id": rollout["id"], "summary": summary, "report": None}
    try:
        report = Report.model_validate(generate(snapshot))
    except OSError:
        return {**outcome, "status": "unavailable"}
    except (ValidationError, ValueError, TypeError, KeyError):
        return {**outcome, "status": "invalid"}
    if report.cause not in {reason, "insufficient_evidence"} or not set(report.evidence_ids) <= {row["id"] for row in records}:
        return {**outcome, "status": "invalid"}
    return {**outcome, "status": "ready", "report": report.model_dump()}
