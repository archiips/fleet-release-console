import time
from copy import deepcopy

import pytest

from fleet_release.inference_benchmark import sample
from fleet_release.inference_draft import DraftComparison, evaluate_draft
from fleet_release.inference_incident import Incident, diagnose


def test_draft_evidence_requires_matched_fingerprints_and_output_checks():
    data = sample().model_dump()
    data.update(schema_version=3, changed_setting="draft_width", workload="mixed",
                min_improvement_ms=20, output_checks_passed=False, recovery=None)
    for role, width in (("baseline", 0), ("candidate", 4)):
        data[role].update(config={"draft_width": width}, environment=data["environment"])
    assert evaluate_draft(DraftComparison.model_validate(data))["decision"] == "inconclusive"
    bad = deepcopy(data)
    bad["candidate"]["environment"] = {"fixture": "different"}
    with pytest.raises(ValueError, match="fingerprints"):
        DraftComparison.model_validate(bad)


def test_incident_join_requires_local_citations_aligned_clocks_and_agreement():
    row = {"run": "test", "at_ms": 1000, "text": "fixture"}
    data = dict(schema_version=1, id="test", run="test", provenance="fixture",
                log_offset_ms=0, traces=[{**row, "id": "trace"}], logs=[{**row, "id": "log"}])

    def reply(role, records):
        return {"fault": "engine_crash", "evidence_ids": [row["id"] for row in records]}

    case = Incident.model_validate(data)
    for mode in ("combined", "serial", "parallel"):
        assert diagnose(case, reply, mode)["fault"] == "engine_crash"
    for offset in (None, 1000):
        assert diagnose(Incident.model_validate({**data, "log_offset_ms": offset}), reply, "parallel")["fault"] == "unknown"
    with pytest.raises(ValueError, match="another run"):
        Incident.model_validate({**data, "logs": [{**row, "run": "different", "id": "log"}]})
    outsiders = lambda role, records: {"fault": "engine_crash", "evidence_ids": ["other"]}
    assert diagnose(case, outsiders, "parallel")["fault"] == "unknown"

    def inconsistent(role, records):
        return {**reply(role, records), "fault": "queue_delay" if role == "logs" else "engine_crash"}

    def slow(role, records):
        if role == "logs":
            time.sleep(.15)
        return reply(role, records)

    assert diagnose(case, inconsistent, "serial")["fault"] == "unknown"
    result = diagnose(case, slow, "parallel", timeout=.05)
    assert result["fault"] == "unknown" and result["timed_out"] == ["logs"]
    assert result["findings"]["trace"]


def test_combined_specialist_rejects_swapped_source_citations(monkeypatch):
    from fleet_release import investigator
    from fleet_release.inference_incident import evidence_specialist

    records = [{"id": "timing", "source": "trace"}, {"id": "event", "source": "log"}]
    monkeypatch.setattr(investigator, "ollama_json", lambda *_, **__: {
        "fault": "queue_delay", "trace_evidence_ids": ["event"], "log_evidence_ids": ["timing"],
    })
    with pytest.raises(ValueError, match="outside its trace source"):
        evidence_specialist("combined", records)
    monkeypatch.setattr(investigator, "ollama_json", lambda *_, **__: {
        "fault": "queue_delay", "trace_evidence_ids": ["timing"], "log_evidence_ids": ["event"],
    })
    assert evidence_specialist("combined", records)["evidence_ids"] == ["timing", "event"]
