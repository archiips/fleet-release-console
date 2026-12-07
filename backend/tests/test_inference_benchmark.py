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
