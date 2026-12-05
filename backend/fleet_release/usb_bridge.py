"""Newline-delimited device protocol over an already-open serial stream."""

import json
from typing import Protocol

from .protocol import Acknowledgment, Command, Heartbeat, MeasurementEvent, parse_event

MAX_FRAME_BYTES = 4096


class SerialStream(Protocol):
    def read(self, size: int) -> bytes: ...
    def write(self, data: bytes) -> int: ...


class UsbBridge:
    def __init__(self, device_id: str, stream: SerialStream):
        self.device_id = device_id
        self.attach(stream)

    def attach(self, stream: SerialStream) -> None:
        """Bind a replacement stream. Its device identity must be confirmed again."""
        self._reset()
        self._stream = stream

    def _reset(self) -> None:
        self._stream: SerialStream | None = None
        self._identified = False
        self._pending: Command | None = None
        self._buffer = bytearray()
        self._discarding = False

    def _connected(self) -> SerialStream:
        if self._stream is None:
            raise OSError("Serial stream is disconnected")
        return self._stream

    def send(self, command: Command) -> None:
        if not self._identified or command.device_id != self.device_id:
            raise ValueError("Command needs a matching identified serial device")
        packet = command.model_dump_json().encode() + b"\n"
        try:
            if self._connected().write(packet) != len(packet):
                raise OSError("Incomplete serial command")
        except OSError:
            self._reset()
            raise
        self._pending = command

    def poll(self) -> list[Acknowledgment | Heartbeat | MeasurementEvent]:
        """Read one bounded chunk. The caller configures the stream read timeout."""
        try:
            chunk = self._connected().read(MAX_FRAME_BYTES)
        except OSError:
            self._reset()
            raise

        events = []
        for byte in chunk:
            if byte == 10:
                if not self._discarding:
                    event = self._parse_frame()
                    if event is not None:
                        events.append(event)
                self._buffer.clear()
                self._discarding = False
            elif not self._discarding:
                if len(self._buffer) < MAX_FRAME_BYTES:
                    self._buffer.append(byte)
                else:
                    self._buffer.clear()
                    self._discarding = True
        return events

    def _parse_frame(self):
        try:
            event = parse_event(json.loads(self._buffer))
        except ValueError:
            return None
        if event.device_id != self.device_id:
            if isinstance(event, Heartbeat):
                self._identified = False
                self._pending = None
            return None
        if isinstance(event, Heartbeat):
            self._identified = True
            return event
        if not self._identified:
            return None
        if isinstance(event, Acknowledgment):
            if (self._pending is None or event.operation_id != self._pending.operation_id
                    or event.configuration_version != self._pending.configuration_version):
                return None
        # Measurement run, configuration, and baseline correlation belong to the rollout service.
        return event
