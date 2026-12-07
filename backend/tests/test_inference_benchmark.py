import asyncio
from copy import deepcopy
import json

from fastapi import FastAPI
from fastapi.responses import StreamingResponse
from fastapi.testclient import TestClient
import httpx

from fleet_release.api import create_app
from fleet_release.inference_benchmark import Work, evaluate, sample
from fleet_release.inference_runner import capture


def test_import_rechecks_evidence_and_is_idempotent(tmp_path):
    with TestClient(create_app(tmp_path / "fleet.sqlite3")) as client:
        result = client.post("/api/inference/sample").json()
        assert result["artifact"]["source"] == "synthetic"
        assert result["decision"] == "pause"
        assert result["recovery_verified"]
        assert result["summaries"]["candidate"]["classes"]["short"]["misses"] == 6
        report = client.post("/api/inference/reports", json=result["artifact"])
        assert report.status_code == 200
        assert report.json()["id"] == result["id"]
        assert client.get(f"/api/inference/reports/{result['id']}").json() == result
        assert "inference_reports" not in client.get("/api/fleet").json()
        mismatched = deepcopy(result["artifact"])
        mismatched["candidate"]["rows"][0]["id"] = mismatched["candidate"]["rows"][1]["id"]
        assert client.post("/api/inference/reports", json=mismatched).status_code == 422
        assert client.post("/api/inference/reports", content=b"x" * (2 * 1024 * 1024 + 1)).status_code == 413


def test_gate_checks_baseline_and_timing_samples():
    comparison = sample()
    comparison.baseline.rows = comparison.candidate.rows
    assert evaluate(comparison)["decision"] == "inconclusive"
    comparison = sample()
    comparison.candidate.rows = comparison.baseline.rows
    assert evaluate(comparison)["decision"] == "pass"
    comparison.candidate.rows = [
        row.model_copy(update={"chunks_ms": row.chunks_ms[:1]}) for row in comparison.candidate.rows
    ]
    assert evaluate(comparison)["decision"] == "inconclusive"


def test_streaming_runner_accounts_for_complete_and_truncated_responses():
    server = FastAPI()

    @server.post("/v1/chat/completions")
    async def stream(body: dict):
        frames = [
            {"choices": [{"delta": {"role": "assistant"}}]},
            {"choices": [{"delta": {"content": "first"}}]},
            {"choices": [{"delta": {"content": " second"}}]},
            {"choices": [], "usage": {"completion_tokens": 2}},
        ]
        response = [f"data: {json.dumps(frame)}\n\n" for frame in frames]
        if "synthetic service log" not in body["messages"][0]["content"]:
            response.append("data: [DONE]\n\n")
        return StreamingResponse(iter(response), media_type="text/event-stream")

    async def run():
        async with httpx.AsyncClient(transport=httpx.ASGITransport(app=server), base_url="http://test") as client:
            return await capture(client, "fake", [
                Work(id="short", kind="short", at_ms=0, fixture="question", output_cap=8),
                Work(id="long", kind="long", at_ms=20, fixture="log", output_cap=8),
            ], {"max_num_batched_tokens": 512})

    result = asyncio.run(run())
    done, truncated = result.rows
    assert done.status == "complete" and done.output_tokens == 2
    assert len(done.chunks_ms) == 2
    assert truncated.status == "error" and truncated.sent_ms >= 20
    assert done.sent_ms < truncated.sent_ms


def test_investigation_validates_a_read_only_experiment(tmp_path, monkeypatch):
    from fleet_release import inference_api

    monkeypatch.setattr(inference_api, "ollama_json", lambda *args: {"experiment": "restore_baseline"})
    with TestClient(create_app(tmp_path / "fleet.sqlite3")) as client:
        report = client.post("/api/inference/sample").json()
        path = f"/api/inference/reports/{report['id']}/investigate"
        assert client.post(path).json() == {"experiment": "restore_baseline", "approved_at": None}
        approve = f"/api/inference/reports/{report['id']}/approve"
        assert client.post(approve, json={"experiment": "repeat_mixed_load"}).status_code == 409
        approval = client.post(approve, json={"experiment": "restore_baseline"}).json()
        assert approval["approved_at"]
        assert client.post(approve, json={"experiment": "restore_baseline"}).json() == approval
        monkeypatch.setattr(inference_api, "ollama_json", lambda *args: {"experiment": "execute arbitrary"})
        assert client.post(path).status_code == 503
        assert client.get(f"/api/inference/reports/{report['id']}").json() == {**report, "followup": approval}


def test_multi_import_checks_route_identity_and_environment(tmp_path):
    with TestClient(create_app(tmp_path / "fleet.sqlite3")) as client:
        report = client.post("/api/inference/sample/multi").json()
        assert report["decision"] == "pass"
        assert report["recovery_verified"]
        artifact = report["artifact"]
        assert client.post("/api/inference/reports", json=artifact).json() == report
        for key, message in (("model", "route"), ("revision", "Environment")):
            mismatch = deepcopy(artifact)
            if key == "model":
                mismatch["candidate"]["rows"][0]["model"] = artifact["baseline"]["environment"]["short"]["model"]
            else:
                mismatch["candidate"]["environment"]["short"]["revision"] = "2" * 40
            failed = client.post("/api/inference/reports", json=mismatch)
            assert failed.status_code == 422
            assert message in failed.json()["detail"]


def test_multi_gate_rejects_unhealthy_baseline_and_long_job_starvation():
    from fleet_release.inference_multi import MultiComparison, evaluate_multi
    from fleet_release.inference_replay import sample_multi

    artifact = sample_multi().model_dump()
    artifact["policy"]["first_ms"] = 100
    assert evaluate_multi(MultiComparison.model_validate(artifact))["decision"] == "inconclusive"

    artifact["policy"]["first_ms"] = 600
    artifact["policy"]["long_ms"] = 500
    report = evaluate_multi(MultiComparison.model_validate(artifact))
    assert report["decision"] == "pause"
    assert report["summaries"]["candidate"]["classes"]["short"]["scheduled_first_p95_ms"] == 65
    assert report["summaries"]["candidate"]["classes"]["long"]["misses"] > 0
    assert report["recovery_verified"]


def test_routed_streams_hold_permits_until_terminal_and_expire_in_fifo():
    from fleet_release.inference_replay import replay, sample_multi

    async def run():
        example = sample_multi()
        env = example.baseline.environment
        events = []
        starts = {"short": 0, "long": 0}
        active = 0
        peak = 0
        chunk = b'data: {"choices":[{"delta":{"content":"answer"}}]}\n\n'

        class Stream(httpx.AsyncByteStream):
            def __init__(self, kind, index):
                self.kind = kind
                self.index = index

            async def __aiter__(self):
                yield chunk
                if self.kind == "long":
                    if self.index == 1:
                        await asyncio.sleep(.06)
                        raise httpx.ReadError("fixture disconnected")
                    if self.index in (2, 3):
                        await asyncio.sleep(1)
                yield chunk
                yield b"data: [DONE]\n\n"

            async def aclose(self):
                nonlocal active
                events.append(("close", self.kind, self.index))
                if self.kind == "long":
                    active -= 1

        def handler(kind):
            async def handle(request):
                nonlocal active, peak
                assert json.loads(request.content)["model"] == getattr(env, kind).model
                starts[kind] += 1
                if kind == "long":
                    active += 1
                    peak = max(peak, active)
                events.append(("send", kind, starts[kind]))
                return httpx.Response(200, stream=Stream(kind, starts[kind]))
            return handle

        long, short = example.manifest[0], example.manifest[3]
        workload = [long.model_copy(update={"id": key, "at_ms": stamp})
                    for key, stamp in (("first", 0), ("second", 0), ("third", 1),
                                       ("expired", 2), ("later", 260))]
        workload.append(short.model_copy(update={"at_ms": 20}))
        async with (
            httpx.AsyncClient(transport=httpx.MockTransport(handler("short")), base_url="http://short") as questions,
            httpx.AsyncClient(transport=httpx.MockTransport(handler("long")), base_url="http://long") as logs,
        ):
            result = await replay({"short": questions, "long": logs}, workload, env,
                                  limit=2, deadline_ms=220)
        rows = {row.id: row for row in result.rows}
        assert peak == 2 and active == 0
        assert rows["first"].status == "error"
        assert rows["second"].status == "timeout"
        assert rows["third"].status == "timeout"
        assert rows["first"].end_ms <= rows["third"].admitted_ms
        # The second slot can reopen just before the fourth deadline. Dispatch
        # remains FIFO and late requests can continue after both timeouts.
        if rows["expired"].sent_ms is not None:
            assert rows["third"].admitted_ms <= rows["expired"].admitted_ms
        assert rows["later"].status == "complete"
        assert events.index(("send", "short", 1)) < events.index(("close", "long", 1))

        async def holds(request):
            return httpx.Response(200, stream=Stream("long", 2))

        async with httpx.AsyncClient(transport=httpx.MockTransport(holds), base_url="http://long") as client:
            same_arrival = [long.model_copy(update={"id": f"hold-{i}"}) for i in range(3)]
            expired = await replay({"long": client}, same_arrival, env, limit=2, deadline_ms=40)
            assert expired.rows[2].status == "timeout" and expired.rows[2].sent_ms is None

    asyncio.run(run())


def test_cancelled_replay_closes_streams_with_queued_long_work():
    from fleet_release.inference_replay import replay, sample_multi

    async def run():
        example = sample_multi()
        active = 0
        admitted = 0
        limit_reached = asyncio.Event()

        class HeldStream(httpx.AsyncByteStream):
            async def __aiter__(self):
                await asyncio.Future()
                yield b""

            async def aclose(self):
                nonlocal active
                active -= 1

        async def handler(request):
            nonlocal active, admitted
            active += 1
            admitted += 1
            if active == 2:
                limit_reached.set()
            return httpx.Response(200, stream=HeldStream())

        async with httpx.AsyncClient(transport=httpx.MockTransport(handler), base_url="http://test") as client:
            long = example.manifest[0]
            workload = [long.model_copy(update={"id": f"long-{index}"}) for index in range(4)]
            capture_task = asyncio.create_task(replay({"long": client}, workload, example.baseline.environment,
                                                      limit=2, deadline_ms=20000))
            await asyncio.wait_for(limit_reached.wait(), 2)
            capture_task.cancel()
            result, = await asyncio.gather(capture_task, return_exceptions=True)

        assert isinstance(result, asyncio.CancelledError)
        assert active == 0 and admitted == 2

    asyncio.run(run())
