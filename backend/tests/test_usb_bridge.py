import json

import pytest

from fleet_release.protocol import Command
from fleet_release.usb_bridge import UsbBridge


def frame(**data):
    return json.dumps({"schema_version": 1, "device_id": "board-1", **data}).encode() + b"\n"


def heartbeat(**overrides):
    return frame(**{"kind": "heartbeat", "event_id": "boot-1", "configuration_version": "v1", **overrides})


def ack(**overrides):
    return frame(**{"kind": "ack", "event_id": "ack-1", "operation_id": "op-1",
                    "configuration_version": "v2", **overrides})


class FakeSerial:
    def __init__(self):
        self.incoming = []
        self.written = []

    def read(self, _size):
        next_item = self.incoming.pop(0) if self.incoming else b""
        if isinstance(next_item, Exception):
            raise next_item
        return next_item

    def write(self, data):
        self.written.append(data)
        return len(data)


@pytest.fixture
def rig():
    serial = FakeSerial()
    bridge = UsbBridge("board-1", serial)
    command = Command(schema_version=1, device_id="board-1", operation_id="op-1",
                      rollout_id="release-1", configuration_version="v2")
    return serial, bridge, command


def test_split_heartbeat_and_correlated_ack(rig):
    serial, bridge, command = rig
    hello = heartbeat()
    serial.incoming.extend([hello[:8], hello[8:]])
    assert bridge.poll() == []
    with pytest.raises(ValueError):
        bridge.send(command)
    assert bridge.poll()[0].event_id == "boot-1"
    bridge.send(command)
    assert json.loads(serial.written[0]) == command.model_dump()
    serial.incoming.append(
        ack(event_id="stale", operation_id="earlier-op") +
        ack(event_id="wrong-board", device_id="board-2") + ack()
    )
    assert [event.event_id for event in bridge.poll()] == ["ack-1"]


def test_disconnect_discards_partial_frame_and_requires_new_heartbeat(rig):
    serial, bridge, command = rig
    serial.incoming.extend([heartbeat(), ack()[:20], OSError("unplugged")])
    bridge.poll()
    bridge.send(command)
    bridge.poll()
    with pytest.raises(OSError):
        bridge.poll()
    new_serial = FakeSerial()
    bridge.attach(new_serial)
    new_serial.incoming.append(ack()[20:] + ack() + heartbeat(event_id="boot-2"))
    assert [event.event_id for event in bridge.poll()] == ["boot-2"]
    new_serial.incoming.append(ack())
    assert bridge.poll() == []
    bridge.send(command)
    new_serial.incoming.append(ack())
    assert bridge.poll()[0].operation_id == "op-1"


def test_bad_frames_do_not_poison_following_records(rig):
    serial, bridge, _ = rig
    serial.incoming.extend([b"x" * 4096, b"x" * 30 + b"\n{}\n" + heartbeat()])
    assert bridge.poll() == []
    assert [event.event_id for event in bridge.poll()] == ["boot-1"]


def test_bridge_and_rollout_preserve_baseline_and_operation_identity(tmp_path):
    from fleet_release.rollouts import Rollouts

    serial = FakeSerial()
    bridge = UsbBridge("pico-01", serial)
    fleet = Rollouts(tmp_path / "fleet.db")
    started = fleet.start("healthy", now=100)
    outgoing = started["commands"][0]
    command = Command.model_validate({key: outgoing[key] for key in Command.model_fields})
    serial.incoming.append(heartbeat(device_id="pico-01"))
    bridge.poll()
    bridge.send(command)
    serial.incoming.append(
        ack(device_id="pico-01", event_id="stale", operation_id="op-1") +
        ack(device_id="pico-01", operation_id=command.operation_id)
    )
    for event in bridge.poll():
        state = fleet.receive(event.model_dump(), now=101)
    assert state["active"]["status"] == "observing"
    assert [event["event_id"] for event in state["events"]] == ["ack-1"]
    assert len(state["commands"]) == 1
    assert state["devices"]["pico-03"]["confirmed_version"] == "v1"


def test_partial_write_invalidates_identification(rig):
    class ShortWriter(FakeSerial):
        def write(self, data):
            return len(data) - 1

    _, bridge, command = rig
    serial = ShortWriter()
    bridge.attach(serial)
    serial.incoming.append(heartbeat())
    bridge.poll()
    with pytest.raises(OSError):
        bridge.send(command)
    with pytest.raises(ValueError):
        bridge.send(command)
