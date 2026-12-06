from typing import Annotated, Literal

from pydantic import BaseModel, ConfigDict, Field, StringConstraints, TypeAdapter, model_validator

Identifier = Annotated[str, StringConstraints(min_length=1, max_length=100)]
Count = Annotated[int, Field(strict=True, ge=0)]
Scenario = Literal["healthy", "regression", "missing_ack", "missing_data", "host_benchmark"]


class Envelope(BaseModel):
    model_config = ConfigDict(extra="forbid")
    schema_version: Literal[1]
    device_id: Identifier


class Command(Envelope):
    operation_id: Identifier
    rollout_id: Identifier
    configuration_version: Identifier


class DeviceEvent(Envelope):
    event_id: Identifier


class Acknowledgment(DeviceEvent):
    kind: Literal["ack"]
    operation_id: Identifier
    configuration_version: Identifier


class Heartbeat(DeviceEvent):
    kind: Literal["heartbeat"]
    configuration_version: Identifier


class Measurement(BaseModel):
    scheduled: Count
    completed: Count
    late: Count

    @model_validator(mode="after")
    def check_counts(self):
        if not self.late <= self.completed <= self.scheduled:
            raise ValueError("Expected late ≤ completed ≤ scheduled")
        return self


class MeasurementEvent(DeviceEvent, Measurement):
    kind: Literal["measurement"]
    operation_id: Identifier
    configuration_version: Identifier
    run_id: Identifier


EVENT = TypeAdapter(Annotated[
    Acknowledgment | Heartbeat | MeasurementEvent, Field(discriminator="kind")
])


def parse_event(data):
    return EVENT.validate_python(data)
