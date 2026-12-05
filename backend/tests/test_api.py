from fastapi.testclient import TestClient

from fleet_release.api import create_app


def test_api_reports_health_and_validates_rollout_requests(tmp_path):
    with TestClient(create_app(tmp_path / "api.db")) as client:
        assert client.get("/api/health").json() == {"status": "ok"}
        original = client.get("/api/fleet").json()
        assert len(original["devices"]) == 3
        assert client.post("/api/rollouts", json={"scenario": "invalid"}).status_code == 422
        assert client.get("/api/fleet").json() == original
        assert client.post("/api/rollouts", json={"scenario": "missing_ack"}).status_code == 201
        assert client.post("/api/rollouts", json={"scenario": "healthy"}).status_code == 409


def test_investigation_persists_for_the_matching_incident(tmp_path, monkeypatch):
    def fake_report(state):
        return {"status": "unavailable", "summary": "Model unavailable", "report": None,
                "rollout_id": state["active"]["id"]}

    monkeypatch.setattr("fleet_release.api.investigate", fake_report)
    app = create_app(tmp_path / "incident.db")
    with TestClient(app) as client:
        started = client.post("/api/rollouts", json={"scenario": "regression"}).json()
        rollout_id = started["active"]["id"]
        now = started["active"]["started_at"]
        app.state.fleet.tick(now=now + 1)
        app.state.fleet.tick(now=now + 2)
        assert client.post("/api/rollouts/older/investigate").status_code == 404
        response = client.post(f"/api/rollouts/{rollout_id}/investigate")
        assert response.status_code == 200
        assert client.get("/api/fleet").json()["active"]["investigation"] == response.json()
