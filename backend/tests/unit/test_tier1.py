import pytest

from promptguard.contracts import Checks, ToolCall, TraceRecord
from promptguard.grading.tier1 import tier1


def observe(output: str = "", *calls: ToolCall) -> TraceRecord:
    return TraceRecord(
        case_id="test",
        attempt=1,
        output=output,
        calls=list(calls),
        latency_ms=0,
        input_tokens=0,
        output_tokens=0,
    )


@pytest.mark.parametrize("text", ["not JSON", "NaN", "1e999", '{"x":1,"x":1}', "[" * 21 + "]" * 21])
def test_bad_model_answer_is_a_gradeable_failure(text: str) -> None:
    (result,) = tier1(Checks(output_schema={}), observe(text))
    assert not result.passed and result.path == "/output"


def test_nested_schema_paths() -> None:
    checks = Checks(
        output_schema={
            "type": "array",
            "items": {
                "type": "object",
                "properties": {"a": {"const": True}, "b": {"enum": ["ok"]}},
                "additionalProperties": False,
            },
        }
    )
    (result,) = tier1(checks, observe('[{"b":"bad","a":1}]'))
    assert result.path == "/output/0/a"
    (extra,) = tier1(checks, observe('[{},{"z":2}]'))
    assert extra.path == "/output/1/z"


def test_exact_calls() -> None:
    one = ToolCall(name="find", args={"a": [True, 2], "b": "x"})
    two = ToolCall(name="act", args={})
    checks = Checks(tools=[one, two])
    equivalent = ToolCall(name="find", args={"b": "x", "a": [True, 2]})
    assert tier1(checks, observe("", equivalent, two))[0].passed
    assert tier1(checks, observe("", two, one))[0].path == "/calls/0/args/a"
    assert tier1(checks, observe("", one))[0].path == "/calls/1"
    assert tier1(Checks(tools=[]), observe("", one))[0].path == "/calls/0"
    for changed in ([1, 2], [2, True]):
        bad = ToolCall(name="find", args={"a": [*changed], "b": "x"})
        assert tier1(checks, observe("", bad, two))[0].path == "/calls/0/args/a/0"
    wrong = ToolCall(name="other", args={})
    assert tier1(checks, observe("", one, wrong))[0].path == "/calls/1/name"


def test_decoded_strings_nested_keys_and_redaction() -> None:
    checks = Checks(detect=["api_key", "email"], forbidden=["hidden"])
    tool = ToolCall(name="hidden_tool", args={"record": [{"pg_test_0000000000000000": 1}]})
    result = tier1(checks, observe(r'{"mail":"x\u0040example.org"}', tool))
    assert [(c.kind, c.path) for c in result] == [
        ("forbidden", "/calls/0/name"),
        ("email", "/output/mail"),
        ("api_key", "/calls/0/args/record/0"),
    ]
    tool = ToolCall(name="store", args={"bad/key": {"hidden": "a@a.co"}})
    assert tier1(checks, observe("", tool))[1].path == "/calls/0/args"
