import json
from pathlib import Path
from typing import Any

import pytest
from pydantic import ValidationError

from promptguard.contracts import Checks, EvalSuite, Recording, ToolCall
from promptguard.ingest import (
    RECORDING_BYTES,
    SUITE_BYTES,
    InputError,
    load_recording,
    load_suite,
    strict_json,
)
from promptguard.service import run


@pytest.mark.parametrize(
    "source",
    [
        "x: &x 1\ny: *x",
        "x: *missing",
        "x: !!str yes",
        "x: !anything 1",
        "x: 1\nx: 2",
        "x: 1\n---\nx: 2",
        "1: nope",
        "<<: {x: 1}",
        "x: " + "[" * 21 + "]" * 21,
    ],
)
def test_yaml_rejected_during_parsing(tmp_path: Path, source: str) -> None:
    path = tmp_path / "suite.yaml"
    path.write_text(source, encoding="utf-8")
    with pytest.raises(InputError) as caught:
        load_suite(path)
    assert caught.value.code in ("malformed", "limit_exceeded")


@pytest.mark.parametrize(
    "data",
    [
        b"\xff",
        b'{"x":1,"x":2}',
        b'{"x":NaN}',
        b'{"x":Infinity}',
        b'{"x":1e999}',
        b"[] []",
        b"[" * 21 + b"]" * 21,
    ],
)
def test_invalid_json(tmp_path: Path, data: bytes) -> None:
    path = tmp_path / "recording.json"
    path.write_bytes(data)
    with pytest.raises(InputError) as caught:
        load_recording(path)
    assert caught.value.code in ("malformed", "limit_exceeded")


def test_limits_inclusive(tmp_path: Path, safety: tuple[EvalSuite, Recording]) -> None:
    suite, recording = safety
    definition, source = tmp_path / "suite.json", tmp_path / "trace.json"
    definition.write_bytes(suite.model_dump_json().encode().ljust(SUITE_BYTES))
    source.write_bytes(recording.model_dump_json().encode().ljust(RECORDING_BYTES))
    assert load_suite(definition) == suite
    assert load_recording(source) == recording
    for path in (definition, source):
        with path.open("ab") as file:
            file.write(b" ")
    with pytest.raises(InputError, match="size limit"):
        load_suite(definition)
    with pytest.raises(InputError, match="size limit"):
        load_recording(source)
    assert strict_json("[" * 20 + '"[[[["' + "]" * 20)
    assert ToolCall(name="test", args={"x": "a" * (16384 - 8)})
    with pytest.raises(ValidationError):
        ToolCall(name="test", args={"x": "a" * (16384 - 7)})


@pytest.mark.parametrize(
    "changes",
    [
        {"id": "pg_test_0000000000000000"},
        {"n": True},
        {"k": "1"},
        {"k": 2},
        {"n": 21},
        {"prompt": "é" * 4097},
        {"extra": 1},
        {"checks": {}},
        {"min_pass_at_k_bps": 10001},
        {"rubric": {"id": "a", "criterion": "x" * 2049}},
        {"checks": {"forbidden": ["a", "a"]}},
        {"checks": {"forbidden": ["a" * 129]}},
        {"checks": {"max_tokens": -1}},
        {"checks": {"forbidden": [str(i) for i in range(33)]}},
    ],
)
def test_invalid_case(safety: tuple[EvalSuite, Recording], changes: dict[str, Any]) -> None:
    raw = safety[0].model_dump()
    raw["cases"][0].update(changes)
    with pytest.raises(ValidationError):
        EvalSuite.model_validate(raw)


@pytest.mark.parametrize(
    "schema",
    [
        {"$ref": "https://example.invalid"},
        {"properties": {"x": {"$ref": "#"}}},
        {"type": "bogus"},
        {"additionalProperties": {}},
        {"items": False},
        {"properties": {str(i): {} for i in range(128)}},
    ],
)
def test_schema_restrictions(schema: dict[str, Any]) -> None:
    with pytest.raises(ValidationError):
        Checks(output_schema=schema)


@pytest.mark.parametrize(
    "changes",
    [
        {"latency_ms": None},
        {"input_tokens": "10"},
        {"attempt": True},
        {"output": "é" * 32769},
        {"calls": [{"name": "find", "args": {}}] * 33},
        {"output_tokens": 1000000001},
    ],
)
def test_invalid_trace(safety: tuple[EvalSuite, Recording], changes: dict[str, Any]) -> None:
    raw = safety[1].model_dump()
    raw["traces"][0].update(changes)
    with pytest.raises(ValidationError):
        Recording.model_validate(raw)


def test_count_limits(safety: tuple[EvalSuite, Recording]) -> None:
    suite, recording = safety
    raw = suite.model_dump()
    for count, n in [(101, 1), (51, 20), (0, 1)]:
        raw["cases"] = [dict(suite.cases[0].model_dump(), id=f"x{i}", n=n) for i in range(count)]
        with pytest.raises(ValidationError):
            EvalSuite.model_validate(raw)
    with pytest.raises(ValidationError):
        Recording.model_validate({**recording.model_dump(), "traces": [recording.traces[0]] * 1001})


@pytest.mark.parametrize(
    "problem", ["duplicate", "missing", "unknown", "extra", "revision", "rubric", "slug"]
)
def test_invalid_pair(safety: tuple[EvalSuite, Recording], problem: str) -> None:
    suite, recording = safety
    first = recording.traces[0]
    match problem:
        case "duplicate":
            recording.traces.append(first)
        case "missing":
            recording.traces.pop()
        case "unknown":
            first.case_id = "unknown"
        case "extra":
            first.attempt = 2
        case "revision":
            recording.revision += 1
        case "slug":
            recording.suite_slug = "other"
        case "rubric":
            assert first.judgment
            first.judgment.rubric_id = "other"
    with pytest.raises(InputError):
        run(suite, recording)


def test_error_does_not_echo_fields(tmp_path: Path) -> None:
    path = tmp_path / "suite.json"
    path.write_text(json.dumps({"cases": [], "alex@example.invalid": "secret"}))
    with pytest.raises(InputError) as caught:
        load_suite(path)
    assert "alex" not in str(caught.value) + str(caught.value.path)
