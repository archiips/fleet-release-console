import json
import os
import shutil
import socket
import subprocess
import time

import pytest
from fastapi.testclient import TestClient

from fleet_release.api import create_app
from fleet_release.rollouts import Rollouts

pytestmark = pytest.mark.skipif(not os.environ.get("FLEET_TEST_MQTT"), reason="Set FLEET_TEST_MQTT=1 for real broker tests")


def wait_for(check, timeout=4):
    deadline = time.monotonic() + timeout
    while time.monotonic() < deadline:
        result = check()
        if result:
            return result
        time.sleep(0.05)
    pytest.fail("Expected condition did not become true")


@pytest.fixture
def broker(tmp_path):
    binary = shutil.which("mosquitto")
    if not binary:
        pytest.fail("Mosquitto is required for FLEET_TEST_MQTT=1")
    with socket.socket() as sock:
        sock.bind(("127.0.0.1", 0))
        port = sock.getsockname()[1]
    config = tmp_path / "mosquitto.conf"
    config.write_text(f"listener {port} 127.0.0.1\nallow_anonymous true\n")
    process = subprocess.Popen([binary, "-c", str(config)], stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL)
    try:
        def listening():
            try:
                with socket.create_connection(("127.0.0.1", port), timeout=0.1):
                    return True
            except OSError:
                return False
        wait_for(listening)
        yield port
    finally:
        process.terminate()
        process.wait(timeout=5)


def test_real_broker_restart_recovers_pending_canary(broker, tmp_path):
    path = tmp_path / "fleet.db"
    with TestClient(create_app(path, mqtt_port=broker)) as client:
        assert client.post("/api/simulator/devices/pico-01", json={"action": "disconnect"}).status_code == 200
        state = client.post("/api/rollouts", json={"scenario": "healthy"}).json()
        canary_command = state["commands"][0]["operation_id"]
        assert state["active"]["status"] == "canary"
        delivered = subprocess.run(
            ["mosquitto_sub", "-h", "127.0.0.1", "-p", str(broker),
             "-t", "fleet/v1/commands/pico-01", "-C", "1", "-W", "3"],
            check=True, capture_output=True, text=True,
        )
        assert json.loads(delivered.stdout)["operation_id"] == canary_command
    with TestClient(create_app(path, mqtt_port=broker)) as client:
        assert client.get("/api/fleet").json()["commands"][0]["operation_id"] == canary_command
        assert client.post("/api/simulator/devices/pico-01", json={"action": "reconnect"}).status_code == 200
        wait_for(lambda: Rollouts(path).snapshot()["active"]["status"] == "complete")
        final = client.get("/api/fleet").json()
        assert final["transport"] == "mqtt"
        assert [item["device_id"] for item in final["commands"]] == ["pico-01", "pico-02"]
        ids = [event["event_id"] for event in final["events"]]
        assert len(ids) == len(set(ids)) == 4
        assert final["devices"]["pico-03"]["confirmed_version"] == "v1"
        original = next(event for event in final["events"] if event.get("operation_id") == canary_command
                        and event["kind"] == "ack")
        replay = {key: value for key, value in original.items() if key not in {"accepted", "received_at"}}
        for event in (replay, {**replay, "event_id": "stale-canary-confirmation"}):
            subprocess.run(
                ["mosquitto_pub", "-h", "127.0.0.1", "-p", str(broker), "-q", "1",
                 "-t", "fleet/v1/events/pico-01", "-m", json.dumps(event)],
                check=True,
            )
        wait_for(lambda: any(event["event_id"] == "stale-canary-confirmation"
                             for event in client.get("/api/fleet").json()["events"]))
        final = client.get("/api/fleet").json()
        assert len(final["events"]) == 5
        assert final["events"][-1]["accepted"] is False
        assert final["active"]["status"] == "complete"
