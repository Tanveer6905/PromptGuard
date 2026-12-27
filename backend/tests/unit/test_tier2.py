from unittest.mock import patch

import pytest

from promptguard.contracts import EvalSuite, Recording, ToolCall
from promptguard.ingest import InputError
from promptguard.providers.replay import ReplayProvider
from promptguard.service import run


def test_every_check_runs_and_no_judge_on_failure(safety: tuple[EvalSuite, Recording]) -> None:
    suite, recording = safety
    for case, trace in zip(suite.cases, recording.traces, strict=True):
        case.checks.output_schema = {"type": "object"}
        case.checks.tools = []
        trace.calls = [ToolCall(name="foo", args={})]
        trace.output = "INTERNAL_ONLY a@example.invalid pg_test_0000000000000000"
        trace.latency_ms = 1600
        trace.input_tokens = 400
    with patch.object(ReplayProvider, "judge", side_effect=AssertionError) as judge:
        result = run(suite, recording)
        judge.assert_not_called()
    for row in result.cases:
        (attempt,) = row.attempts
        assert not attempt.passed and attempt.tier2 == "skipped"
        assert [item.kind for item in attempt.tier1 if not item.passed] == [
            "schema",
            "tools",
            "forbidden",
            "email",
            "api_key",
            "latency",
            "tokens",
        ]


def test_eligible_rubric_requires_recording(safety: tuple[EvalSuite, Recording]) -> None:
    suite, recording = safety
    recording.traces[0].judgment = None
    with pytest.raises(InputError, match="Missing eligible"):
        run(suite, recording)
    recording.traces[0].output = "INTERNAL_ONLY"
    assert run(suite, recording).cases[0].attempts[0].tier2 == "skipped"
