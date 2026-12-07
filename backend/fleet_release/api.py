import asyncio
import logging
import subprocess
import os
import time
from contextlib import asynccontextmanager, suppress
from pathlib import Path
from typing import Literal

from fastapi import FastAPI, HTTPException, Response
from pydantic import BaseModel

from .inference_api import router as inference_router
from .investigator import SUMMARIES, investigate
from .live_benchmark import measure, report_archive
from .mqtt_transport import MqttTransport
from .protocol import Scenario
from .rollouts import ACTIVE, Rollouts


class StartRollout(BaseModel):
    scenario: Scenario


class SimulatorControl(BaseModel):
    action: Literal["delay_ack", "disconnect", "reconnect"]


def public_state(state):
    return {**{key: value for key, value in state.items() if key != "inference_reports"}, "events": [
        {key: value for key, value in event.items() if key != "trace_csv"}
        for event in state["events"]
    ]}


def create_app(path=None, *, mqtt_port=None, benchmark_binary=None):
    path = Path(path or os.environ.get("FLEET_DB", "fleet.sqlite3"))

    benchmark_binary = Path(benchmark_binary).resolve() if benchmark_binary else None
    benchmark_enabled = benchmark_binary is not None and mqtt_port is None

    @asynccontextmanager
    async def lifespan(app):
        app.state.fleet = Rollouts(path)
        transport = MqttTransport(app.state.fleet, mqtt_port) if mqtt_port is not None else None
        if transport:
            transport.start()

        async def drive():
            attempted_operation = None
            while True:
                state = app.state.fleet.snapshot()
                if state["active"] and state["active"]["status"] in ACTIVE:
                    state = app.state.fleet.tick(now=time.time(), simulate=transport is None)
                    if transport:
                        transport.publish_pending(state)
                    rollout = state["active"]
                    if (benchmark_enabled and rollout["scenario"] == "host_benchmark"
                            and rollout["status"] in {"observing", "verifying_recovery"}):
                        operation = state["commands"][-1]["operation_id"]
                        if operation != attempted_operation:
                            attempted_operation = operation
                            try:
                                records = await asyncio.to_thread(
                                    measure, benchmark_binary,
                                    recovery=rollout["status"] == "verifying_recovery",
                                )
                            except (OSError, ValueError, KeyError, TypeError, subprocess.SubprocessError):
                                logging.getLogger(__name__).exception("Laptop benchmark failed for %s", operation)
                            else:
                                app.state.fleet.receive_host_comparison(operation, records, now=time.time())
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
    app.include_router(inference_router)

    @app.get("/api/health")
    def health():
        return {"status": "ok"}

    @app.get("/api/fleet")
    def fleet():
        return {**public_state(app.state.fleet.snapshot()), "benchmark_enabled": benchmark_enabled,
                "transport": "mqtt" if mqtt_port is not None else "in-process"}

    @app.get("/api/benchmark/traces/{event_id}")
    def trace(event_id: str):
        for event in app.state.fleet.snapshot()["events"]:
            if event["event_id"] == event_id and event["accepted"] and "trace_csv" in event:
                return Response(event["trace_csv"], media_type="text/csv",
                                headers={"Content-Disposition": 'attachment; filename="timing-trace.csv"'})
        raise HTTPException(404, "No matching benchmark trace")

    @app.get("/api/rollouts/{rollout_id}/benchmark-report")
    def benchmark_report(rollout_id: str):
        archive = report_archive(app.state.fleet.snapshot(), rollout_id)
        if archive is None:
            raise HTTPException(404, "No matched benchmark report for this rollout")
        return Response(archive, media_type="application/zip", headers={
            "Content-Disposition": f'attachment; filename="fleet-run-{rollout_id}.zip"',
        })

    @app.post("/api/rollouts", status_code=201)
    def start(body: StartRollout):
        if body.scenario == "host_benchmark" and not benchmark_enabled:
            raise HTTPException(409, "Enable the laptop benchmark with FLEET_BENCHMARK_BINARY")
        try:
            return public_state(app.state.fleet.start(body.scenario, now=time.time()))
        except ValueError as error:
            raise HTTPException(409, str(error)) from error

    @app.post("/api/rollouts/{rollout_id}/rollback", status_code=202)
    def rollback(rollout_id: str):
        try:
            return public_state(app.state.fleet.rollback(rollout_id, now=time.time()))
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


app = create_app(
    mqtt_port=int(os.environ["FLEET_MQTT_PORT"]) if "FLEET_MQTT_PORT" in os.environ else None,
    benchmark_binary=os.environ.get("FLEET_BENCHMARK_BINARY"),
)
