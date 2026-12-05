import asyncio
import os
import time
from contextlib import asynccontextmanager, suppress
from pathlib import Path
from typing import Literal

from fastapi import FastAPI, HTTPException
from pydantic import BaseModel

from .investigator import SUMMARIES, investigate
from .mqtt_transport import MqttTransport
from .protocol import Scenario
from .rollouts import ACTIVE, Rollouts


class StartRollout(BaseModel):
    scenario: Scenario


class SimulatorControl(BaseModel):
    action: Literal["delay_ack", "disconnect", "reconnect"]


def create_app(path=None, *, mqtt_port=None):
    path = Path(path or os.environ.get("FLEET_DB", "fleet.sqlite3"))

    @asynccontextmanager
    async def lifespan(app):
        app.state.fleet = Rollouts(path)
        transport = MqttTransport(app.state.fleet, mqtt_port) if mqtt_port is not None else None
        if transport:
            transport.start()

        async def drive():
            while True:
                state = app.state.fleet.snapshot()
                if state["active"] and state["active"]["status"] in ACTIVE:
                    state = app.state.fleet.tick(now=time.time(), simulate=transport is None)
                    if transport:
                        transport.publish_pending(state)
                await asyncio.sleep(0.5 if transport else 0.2)

        worker = asyncio.create_task(drive())
        try:
            yield
        finally:
            worker.cancel()
            with suppress(asyncio.CancelledError):
                await worker
            if transport:
                transport.close()

    app = FastAPI(lifespan=lifespan)

    @app.get("/api/health")
    def health():
        return {"status": "ok"}

    @app.get("/api/fleet")
    def fleet():
        return {**app.state.fleet.snapshot(), "transport": "mqtt" if mqtt_port is not None else "in-process"}

    @app.post("/api/rollouts", status_code=201)
    def start(body: StartRollout):
        try:
            return app.state.fleet.start(body.scenario, now=time.time())
        except ValueError as error:
            raise HTTPException(409, str(error)) from error

    @app.post("/api/rollouts/{rollout_id}/rollback", status_code=202)
    def rollback(rollout_id: str):
        try:
            return app.state.fleet.rollback(rollout_id, now=time.time())
        except ValueError as error:
            raise HTTPException(409, str(error)) from error

    @app.post("/api/rollouts/{rollout_id}/investigate")
    def investigation(rollout_id: str):
        state = app.state.fleet.snapshot()
        rollout = state["active"]
        if not rollout or rollout["id"] != rollout_id or rollout["reason"] not in SUMMARIES:
            raise HTTPException(404, "No matching incident")
        report = investigate(state)
        try:
            app.state.fleet.store_investigation(rollout_id, report)
        except ValueError as error:
            raise HTTPException(409, str(error)) from error
        return report

    @app.post("/api/simulator/devices/{device_id}")
    def simulator_control(device_id: str, body: SimulatorControl):
        try:
            return app.state.fleet.control(device_id, body.action, now=time.time())
        except KeyError as error:
            raise HTTPException(404, "Unknown virtual device") from error

    return app


app = create_app(mqtt_port=int(os.environ["FLEET_MQTT_PORT"]) if "FLEET_MQTT_PORT" in os.environ else None)
