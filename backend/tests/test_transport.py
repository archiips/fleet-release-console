from fastapi.testclient import TestClient

from fleet_release.api import create_app
from fleet_release.rollouts import Rollouts


def test_external_transport_needs_a_real_event(tmp_path):
    service = Rollouts(tmp_path / "fleet.db")
    started = service.start("healthy", now=100)
    command = started["commands"][0]
    still_waiting = service.tick(now=102, simulate=False)
    assert still_waiting["active"]["status"] == "canary"
    assert still_waiting["events"] == []
    reopened = Rollouts(service.path)
    event = {
        "schema_version": 1, "kind": "ack", "event_id": "ack",
        "operation_id": command["operation_id"], "device_id": command["device_id"],
        "configuration_version": command["configuration_version"],
    }
    assert reopened.receive(event, now=103)["active"]["status"] == "observing"
    assert len(reopened.receive(event, now=103)["events"]) == 1
    assert reopened.tick(now=104, simulate=False)["active"]["status"] == "observing"


def test_simulator_controls_cannot_modify_nonvirtual_device(tmp_path):
    service = Rollouts(tmp_path / "fleet.db")
    with service.storage.update() as state:
        state["devices"]["pico-01"]["kind"] = "physical"
    with TestClient(create_app(service.path, mqtt_port=None)) as client:
        response = client.post("/api/simulator/devices/pico-01", json={"action": "disconnect"})
        assert response.status_code == 404
        assert "simulation" not in client.get("/api/fleet").json()["devices"]["pico-01"]


def test_simulator_delay_disconnect_and_reconnect(tmp_path):
    service = Rollouts(tmp_path / "fleet.db")
    service.start("healthy", now=100)
    service.control("pico-01", "delay_ack", now=100)
    assert service.tick(now=102)["active"]["status"] == "canary"
    service.control("pico-01", "disconnect", now=102)
    assert service.tick(now=103)["active"]["status"] == "canary"
    service.control("pico-01", "reconnect", now=103)
    assert service.tick(now=104)["active"]["status"] == "observing"
