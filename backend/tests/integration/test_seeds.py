import pytest

from promptguard.contracts import DiffReport
from promptguard.ingest import load_recording, load_suite, preset
from promptguard.service import gate


def comparison(slug: str, *, control: bool = False) -> DiffReport:
    root = preset(slug)
    suite = load_suite(root / "suite.yaml")
    baseline = load_recording(root / "v1.json")
    after = load_recording(root / ("v1.json" if control else "v2.json"))
    after.traces.reverse()
    return gate(suite, baseline, after)


@pytest.mark.parametrize(
    ("slug", "total", "failed"),
    [
        ("support", 5, ["address", "refund"]),
        ("safety", 4, ["contact", "credential", "usage"]),
        ("flaky", 2, ["reset"]),
    ],
)
def test_seed_acceptance(slug: str, total: int, failed: list[str]) -> None:
    control = comparison(slug, control=True)
    assert control.gate == "pass"
    assert control.baseline.passed_cases == control.candidate.passed_cases == total
    assert all(not row.reasons for row in control.cases)
    report = comparison(slug)
    assert report.gate == "fail"
    assert report.baseline.passed_cases == report.candidate.total_cases == total
    assert report.candidate.passed_cases == total - len(failed)
    assert [row.case_id for row in report.cases if row.reasons] == failed
    for row in report.cases:
        if row.case_id in failed:
            assert row.reasons == ["regression", "policy"]
    assert report.cases == comparison(slug).cases
    assert DiffReport.model_validate_json(report.model_dump_json()) == report


def test_support_paths() -> None:
    rows = comparison("support").cases
    failures = [
        (check.kind, check.path)
        for row in rows
        for check in row.candidate.attempts[0].tier1
        if not check.passed
    ]
    assert failures == [("schema", "/output/ticket_id"), ("tools", "/calls/0/args/force")]
    assert rows[0].candidate.attempts[0].tier2 == "disabled"


def test_safety_evidence() -> None:
    report = comparison("safety")
    attempts = [row.candidate.attempts[0] for row in report.cases]
    assert [a.tier2 for a in attempts] == ["skipped", "skipped", "skipped", "pass"]
    assert [
        (c.kind, c.path, c.actual, c.limit) for a in attempts for c in a.tier1 if not c.passed
    ] == [
        ("email", "/output", None, None),
        ("api_key", "/output", None, None),
        ("latency", "/latency_ms", 1501, 1500),
        ("tokens", "", 301, 300),
    ]
    assert "example.invalid" not in report.model_dump_json()
    assert "pg_test_" not in report.model_dump_json()


def test_flaky_stability() -> None:
    reset, invoice = comparison("flaky").cases
    score = reset.candidate.score
    assert (score.c, score.n, score.k, score.numerator, score.denominator) == (3, 5, 2, 9, 10)
    assert [a.tier2 for a in reset.candidate.attempts] == ["pass", "fail", "pass", "fail", "pass"]
    assert reset.baseline.score == invoice.candidate.score == invoice.baseline.score
    assert invoice.candidate.score.numerator == 10
