from promptguard.contracts import EvalSuite, Recording
from promptguard.ingest import load_recording, load_suite, preset
from promptguard.service import gate


def test_floor_and_independent_regression() -> None:
    root = preset("flaky")
    suite = load_suite(root / "suite.yaml")
    baseline = load_recording(root / "v1.json")
    candidate = load_recording(root / "v2.json")
    case = suite.cases[0]
    case.min_pass_at_k_bps = 9000
    report = gate(suite, baseline, candidate)
    assert report.gate == "fail" and report.cases[0].reasons == ["regression"]
    case.min_pass_at_k_bps = 9001
    assert gate(suite, candidate, candidate).cases[0].reasons == ["policy"]
    assert gate(suite, candidate, baseline).gate == "pass"
    case.k = 5
    assert gate(suite, baseline, candidate).cases[0].reasons == ["regression"]


def test_safety_overrides_zero_floor(safety: tuple[EvalSuite, Recording]) -> None:
    suite, baseline = safety
    suite.cases[0].min_pass_at_k_bps = 0
    baseline.traces[0].latency_ms = 2000
    candidate = baseline.model_copy(deep=True)
    candidate.traces[0].output = "a@example.invalid"
    row = gate(suite, baseline, candidate).cases[0]
    assert row.baseline.score.c == row.candidate.score.c == 0
    assert row.reasons == ["regression", "policy"]
