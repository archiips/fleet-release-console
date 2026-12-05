"""Loopback MQTT adapter for the local rollout service and virtual devices."""

import json
import logging
import time
from uuid import uuid4

from paho.mqtt import client as mqtt
from . import simulator
from .protocol import Command, parse_event
from .rollouts import ACK_PHASES, ACTIVE

LOG = logging.getLogger(__name__)
ROOT = "fleet/v1"


def current_request(state):
    rollout = state["active"]
    if not rollout or rollout["status"] not in ACTIVE:
        return None
    command = next(item for item in reversed(state["commands"]) if item["rollout_id"] == rollout["id"])
    kind = "commands" if rollout["status"] in ACK_PHASES else "comparisons"
    envelope = {key: command[key] for key in Command.model_fields}
    return f'{ROOT}/{kind}/{command["device_id"]}', envelope


class MqttTransport:
    def __init__(self, fleet, port):
        self.fleet = fleet
        self.port = port
        self.controller = self._client("controller", (f"{ROOT}/events/+",), self._receive)
        self.virtual_devices = self._client(
            "simulator", (f"{ROOT}/commands/+", f"{ROOT}/comparisons/+"), self._respond,
        )

    @staticmethod
    def _client(role, topics, handler):
        client = mqtt.Client(mqtt.CallbackAPIVersion.VERSION2, client_id=f"fleet-{role}-{uuid4().hex}")

        def connected(client, _userdata, _flags, reason, _properties):
            if not reason.is_failure:
                client.subscribe([(topic, 1) for topic in topics])

        def message(_client, _userdata, packet):
            if packet.retain:
                return
            try:
                data = json.loads(packet.payload)
                if isinstance(data, dict):
                    handler(packet.topic, data)
            except ValueError as error:
                LOG.warning("Ignored invalid local MQTT message: %s", type(error).__name__)

        client.on_connect = connected
        client.on_message = message
        return client

    def start(self):
        for client in (self.controller, self.virtual_devices):
            client.connect_async("127.0.0.1", self.port)
            client.loop_start()

    def close(self):
        for client in (self.controller, self.virtual_devices):
            client.disconnect()
            client.loop_stop()

    def publish_pending(self, state):
        request = current_request(state)
        if request and self.controller.is_connected():
            topic, envelope = request
            self.controller.publish(topic, json.dumps(envelope), qos=1)

    def _receive(self, topic, data):
        event = parse_event(data)
        if topic == f"{ROOT}/events/{event.device_id}":
            self.fleet.receive(data, now=time.time())

    def _respond(self, topic, data):
        state = self.fleet.snapshot()
        request = current_request(state)
        if request != (topic, data):
            return
        rollout = state["active"]
        command = next(item for item in state["commands"] if item["operation_id"] == data["operation_id"])
        now = time.time()
        devices = state["devices"]
        if rollout["status"] in ACK_PHASES:
            event = simulator.response(command, rollout, now, devices)
            events = [event] if event else []
        else:
            events = simulator.comparison(
                rollout, command, now, devices, recovery=rollout["status"] == "verifying_recovery",
            )
        for event in events:
            self.virtual_devices.publish(
                f'{ROOT}/events/{event["device_id"]}', json.dumps(event), qos=1,
            )
