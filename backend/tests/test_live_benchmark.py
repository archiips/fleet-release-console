import io
import json
from zipfile import ZipFile

from fastapi.testclient import TestClient

from fleet_release.api import create_app
from fleet_release.rollouts import Rollouts


def observing(tmp_path):
    fleet = Rollouts(tmp_path / "fleet.sqlite3")
    started = fleet.start("host_benchmark", now=0)
    return fleet, started["commands"][-1]["operation_id"]


def test_host_scenario_requires_an_enabled_runner(tmp_path):
    with TestClient(create_app(tmp_path / "fleet.sqlite3")) as client:
        assert not client.get("/api/fleet").json()["benchmark_enabled"]
        assert client.post("/api/rollouts", json={"scenario": "host_benchmark"}).status_code == 409


def test_host_scenario_never_substitutes_simulated_measurements(tmp_path):
    fleet, _ = observing(tmp_path)
    fleet.tick(now=1)
    assert fleet.tick(now=2)["active"]["status"] == "observing"
    assert fleet.tick(now=6)["active"]["reason"] == "insufficient_evidence"
    assert not any(event["kind"] == "measurement" for event in fleet.snapshot()["events"])


def test_host_comparison_rejects_stale_operation_and_unhealthy_baseline(tmp_path):
    fleet, operation = observing(tmp_path)
    fleet.tick(now=1)
    stats = {"scheduled": 84, "completed": 84, "late": 8}
    records = {"baseline": (stats, "baseline"), "candidate": (stats, "candidate")}
    fleet.receive_host_comparison("stale", records, now=2)
    assert fleet.snapshot()["active"]["status"] == "observing"
    fleet.receive_host_comparison(operation, records, now=2)
    state = fleet.snapshot()
    assert state["active"]["reason"] == "insufficient_evidence"
    assert len(state["commands"]) == 1
    assert len([event for event in state["events"] if event.get("source") == "host_benchmark"]) == 2


def test_rollback_requires_a_new_matched_live_pair(tmp_path):
    fleet, operation = observing(tmp_path)
    fleet.tick(now=1)
    healthy = {"scheduled": 84, "completed": 84, "late": 0}
    baseline = (healthy, "baseline")
    candidate = ({**healthy, "late": 36}, "candidate")
    fleet.receive_host_comparison(operation, {"baseline": baseline, "candidate": candidate}, now=2)
    paused = fleet.snapshot()
    assert paused["active"]["reason"] == "deadline_regression"
    assert paused["devices"]["pico-02"]["confirmed_version"] == "v1"
    rolled_back = fleet.rollback(paused["active"]["id"], now=3)
    recovery_operation = rolled_back["commands"][-1]["operation_id"]
    fleet.tick(now=4)
    recovery_records = {"baseline": baseline, "candidate": (healthy, "recovery trace")}
    fleet.receive_host_comparison(operation, recovery_records, now=4.5)
    assert fleet.snapshot()["active"]["status"] == "verifying_recovery"
    fleet.receive_host_comparison(recovery_operation, recovery_records, now=5)
    state = fleet.snapshot()
    assert state["active"]["status"] == "recovered"
    assert state["events"][-1]["run_id"] == recovery_operation
    assert state["events"][-1]["trace_csv"] == "recovery trace"

def test_benchmark_report_exports_only_selected_rollout(tmp_path):
    path = tmp_path / "fleet.sqlite3"
    with TestClient(create_app(path)) as client:
        assert client.get("/api/rollouts/unknown/benchmark-report").status_code == 404

    fleet = Rollouts(path)
    state = fleet.start("host_benchmark", now=0)
    rollout_id = state["active"]["id"]
    operation = state["commands"][-1]["operation_id"]
    started = state["active"]["started_at"]
    fleet.tick(now=started + 1)
    stats = {"scheduled": 84, "completed": 84, "late": 0}
    baseline = (stats, "old trace\n")
    candidate = ({**stats, "late": 36}, "new trace\n")
    fleet.receive_host_comparison(operation, {"baseline": baseline, "candidate": candidate}, now=started + 2)
    report_url = f"/api/rollouts/{rollout_id}/benchmark-report"
    with TestClient(create_app(path)) as client:
        response = client.get(report_url)
        assert response.status_code == 200
        assert response.headers["content-type"] == "application/zip"
        with ZipFile(io.BytesIO(response.content)) as archive:
            assert set(archive.namelist()) == {"report.json", "baseline.csv", "candidate.csv"}
            report = json.loads(archive.read("report.json"))
            assert report["rollout"]["reason"] == "deadline_regression"
            assert report["settings"]["batch_size"]["candidate"] == 4
            assert report["measurements"]["candidate"]["late"] == 36

    command = fleet.rollback(rollout_id, now=started + 3)["commands"][-1]
    fleet.tick(now=started + 4)
    fleet.receive_host_comparison(command["operation_id"], {
        "baseline": (stats, "fresh baseline\n"), "candidate": (stats, "restored trace\n"),
    }, now=started + 5)
    another = fleet.start("healthy", now=started + 6)["active"]["id"]
    with TestClient(create_app(path)) as client:
        response = client.get(report_url)
        assert client.get(f"/api/rollouts/{another}/benchmark-report").status_code == 404
        with ZipFile(io.BytesIO(response.content)) as archive:
            assert set(archive.namelist()) == {
                "report.json", "baseline.csv", "candidate.csv", "recovery-baseline.csv", "recovery.csv",
            }
            assert archive.read("candidate.csv") == b"new trace\n"
            assert archive.read("recovery-baseline.csv") == b"fresh baseline\n"
            assert archive.read("recovery.csv") == b"restored trace\n"
            report = json.loads(archive.read("report.json"))
            assert report["rollout"]["id"] == rollout_id
            assert report["rollout"]["status"] == "recovered"
