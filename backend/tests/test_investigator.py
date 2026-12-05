import pytest

from fleet_release.investigator import investigate
from fleet_release.rollouts import Rollouts


def test_report_rejects_cross_incident_evidence(tmp_path):
    fleet = Rollouts(tmp_path / "fleet.db")
    fleet.start("regression", now=100)
    fleet.tick(now=101)
    incident = fleet.tick(now=102)
    report = investigate(incident, generate=lambda _: {
        "cause": "deadline_regression", "explanation": "The canary missed deadlines.",
        "evidence_ids": ["different-rollout:baseline"], "next_check": "Compare settings.",
    })
    assert report["status"] == "invalid"
    assert "baseline" in report["summary"]


def test_model_unavailable_preserves_incident_summary(tmp_path):
    fleet = Rollouts(tmp_path / "fleet.db")
    fleet.start("missing_ack", now=100)
    incident = fleet.tick(now=106)

    def offline(_):
        raise TimeoutError

    report = investigate(incident, generate=offline)
    assert report["status"] == "unavailable"
    assert "acknowledgment" in report["summary"]


def test_valid_report_returns_original_evidence(tmp_path):
    fleet = Rollouts(tmp_path / "fleet.db")
    fleet.start("regression", now=100)
    fleet.tick(now=101)
    incident = fleet.tick(now=102)
    measurement = next(item for item in incident["events"] if item["kind"] == "measurement")
    report = investigate(incident, generate=lambda _: {
        "cause": "deadline_regression", "explanation": "The versions had different miss counts.",
        "evidence_ids": [measurement["event_id"]], "next_check": "Review the comparison.",
    })
    assert report["status"] == "ready"
    assert report["report"]["evidence_ids"] == [measurement["event_id"]]
