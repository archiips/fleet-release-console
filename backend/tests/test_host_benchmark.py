from fleet_release.host_benchmark import summarize, verdict


def test_unfinished_readings_count_against_deadline_gate():
    on_time = {"latency_us": "30", "deadline_us": "100", "queue_us": "20", "processing_us": "10"}
    late = {**on_time, "latency_us": "130", "queue_us": "120"}
    unfinished = {**on_time, "latency_us": "", "queue_us": "", "processing_us": ""}
    summary = summarize([on_time, late, unfinished])
    assert summary["late"] == summary["unfinished"] == 1
    assert summary["miss_rate"] == 2 / 3
    assert summary["mean_us"] == 80
    assert summary["p95_queue_us"] == 120


def test_gate_distinguishes_regression_from_unhealthy_control():
    healthy, unhealthy = {"miss_rate": 0.0}, {"miss_rate": 0.2}
    assert verdict(healthy, healthy) == "pass"
    assert verdict(healthy, unhealthy) == "pause"
    assert verdict(unhealthy, unhealthy) == "inconclusive"


def test_model_proposal_requires_operator_approval(tmp_path):
    from fleet_release.host_benchmark import investigate_burst

    trial = {"trial": 1}
    for proposal, expected in (
        ({"experiment": "restore_batch_size"}, "declined"),
        ({"experiment": "run arbitrary command"}, "invalid_proposal"),
    ):
        outcome = investigate_burst(
            "/nonexistent-benchmark", tmp_path, trial,
            propose=lambda *_: proposal, approve=lambda _: "no",
        )
        assert outcome["status"] == expected
    assert list(tmp_path.iterdir()) == []
