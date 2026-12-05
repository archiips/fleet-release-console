import pytest
from pydantic import ValidationError

from fleet_release.protocol import Measurement, parse_event
from fleet_release.rollouts import Rollouts


@pytest.fixture
def rig(tmp_path):
    return Rollouts(tmp_path / "fleet.db")


def prepare(rig, scenario="healthy"):
    return rig.start(scenario, now=100)


def test_canary_is_only_initial_target(rig):
    state = prepare(rig)
    assert [command["device_id"] for command in state["commands"]] == ["pico-01"]
    state = rig.tick(now=101)
    assert state["active"]["status"] == "observing"
    state = rig.tick(now=102)
    assert state["active"]["status"] == "promoting"
    assert [command["device_id"] for command in state["commands"]] == ["pico-01", "pico-02"]
    state = rig.tick(now=103)
    assert state["active"]["status"] == "complete"
    assert state["devices"]["pico-03"]["confirmed_version"] == "v1"


@pytest.mark.parametrize(("scenario", "reason"), [
    ("regression", "deadline_regression"),
    ("missing_ack", "ack_timeout"),
    ("missing_data", "insufficient_evidence"),
])
def test_failures_stop_before_second_target(rig, scenario, reason):
    prepare(rig, scenario)
    for now in (101, 102, 106, 107):
        state = rig.tick(now=now)
    assert state["active"]["status"] == "paused"
    assert state["active"]["reason"] == reason
    assert len(state["commands"]) == 1


def test_duplicate_and_stale_events_survive_restart(rig):
    state = prepare(rig)
    command = state["commands"][0]
    ack = {
        "schema_version": 1, "event_id": "ack", "kind": "ack",
        "device_id": command["device_id"], "operation_id": command["operation_id"],
        "configuration_version": "v2",
    }
    reopened = Rollouts(rig.path)
    assert reopened.snapshot()["commands"] == state["commands"]
    reopened.receive({**ack, "event_id": "stale", "operation_id": "other-run"}, now=100)
    assert reopened.snapshot()["active"]["status"] == "canary"
    reopened.receive(ack, now=101)
    reopened.receive(ack, now=101)
    assert reopened.snapshot()["active"]["status"] == "observing"
    assert len(reopened.snapshot()["events"]) == 2


def test_mismatched_evidence_does_not_promote(rig):
    prepare(rig, "missing_data")
    state = rig.tick(now=101)
    command = state["commands"][0]
    rig.receive({
        "schema_version": 1, "event_id": "wrong-window", "kind": "measurement",
        "device_id": command["device_id"], "operation_id": command["operation_id"],
        "configuration_version": "v2", "run_id": "earlier", "scheduled": 20,
        "completed": 20, "late": 0,
    }, now=102)
    assert rig.tick(now=106)["active"]["reason"] == "insufficient_evidence"


def test_rejects_bad_protocol_fields():
    with pytest.raises(ValidationError):
        parse_event({"schema_version": 2, "kind": "ack", "device_id": "pico-01"})
    with pytest.raises(ValidationError):
        Measurement(scheduled=5, completed=6, late=0)
    with pytest.raises(ValidationError):
        Measurement(scheduled="5", completed=5, late=0)


def test_active_run_cannot_be_replaced(rig):
    prepare(rig)
    with pytest.raises(ValueError):
        prepare(rig, "regression")


def test_late_ack_never_confirms_timed_out_update(rig):
    state = prepare(rig, "missing_ack")
    command = state["commands"][0]
    rig.tick(now=106)
    state = rig.receive({
        "schema_version": 1, "event_id": "late", "kind": "ack",
        "device_id": command["device_id"], "operation_id": command["operation_id"],
        "configuration_version": "v2",
    }, now=107)
    assert state["active"]["reason"] == "ack_timeout"
    assert state["devices"]["pico-01"]["confirmed_version"] == "v1"
    assert state["devices"]["pico-01"]["requested_version"] == "v2"
    assert state["events"][-1]["accepted"] is False


def test_confirmed_canary_rollback_requires_fresh_recovery_window(rig):
    prepare(rig, "regression")
    rig.tick(now=101)
    paused = rig.tick(now=102)
    rollout_id = paused["active"]["id"]
    with pytest.raises(ValueError):
        rig.rollback("another-rollout", now=103)
    state = rig.rollback(rollout_id, now=103)
    assert state["active"]["status"] == "rolling_back"
    assert state["devices"]["pico-01"]["confirmed_version"] == "v2"
    assert state["commands"][-1]["configuration_version"] == "v1"
    assert state["commands"][-1]["operation_id"] != state["commands"][0]["operation_id"]
    reopened = Rollouts(rig.path)
    restored = reopened.tick(now=104)
    assert restored["active"]["status"] == "verifying_recovery"
    assert restored["devices"]["pico-01"]["confirmed_version"] == "v1"
    recovered = reopened.tick(now=105)
    assert recovered["active"]["status"] == "recovered"
    assert {event["run_id"] for event in recovered["events"] if event["kind"] == "measurement"} == {
        rollout_id, recovered["commands"][-1]["operation_id"],
    }
    assert all(command["device_id"] == "pico-01" for command in recovered["commands"])


def test_unconfirmed_candidate_is_not_eligible_for_canary_rollback(rig):
    prepare(rig, "missing_ack")
    paused = rig.tick(now=106)
    with pytest.raises(ValueError):
        rig.rollback(paused["active"]["id"], now=107)


def test_rollback_timeout_never_claims_restoration(rig):
    prepare(rig, "regression")
    rig.tick(now=101)
    paused = rig.tick(now=102)
    rig.rollback(paused["active"]["id"], now=103)
    state = rig.tick(now=109)
    assert state["active"]["status"] == "rollback_failed"
    assert state["devices"]["pico-01"]["confirmed_version"] == "v2"
    assert state["devices"]["pico-01"]["requested_version"] == "v1"
