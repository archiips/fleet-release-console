import pytest

from fleet_release.investigator.evaluate import CASES, score


@pytest.mark.parametrize("name", CASES)
def test_evaluation_fixtures_have_expected_pause_and_exclude_stale_ack(tmp_path, name):
    _, expected = CASES[name]

    def report(snapshot):
        assert not any(record["id"] == "stale-confirmation" for record in snapshot["records"])
        return {"cause": expected, "explanation": "The evidence belongs to this run.",
                "evidence_ids": [snapshot["records"][0]["id"]], "next_check": "Inspect the records."}

    result = score(tmp_path / "test.sqlite3", name, generate=report)
    assert result["rule_baseline"]["matches_expected"]
    assert result["model_matches_expected"]
    assert result["status"] == "ready"
