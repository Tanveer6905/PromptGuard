"""Deterministic checks. Only safe locations and numeric budgets leave this module."""

import re
from collections.abc import Callable, Iterator
from typing import Any

from jsonschema import Draft202012Validator

from ..contracts import CheckResult, Checks, Kind, TraceRecord
from ..ingest import strict_json
from ..patterns import API_KEY, EMAIL, ID_PATTERN, sensitive

type Path = tuple[str | int, ...]


def _pointer(parts: Path, checks: Checks) -> str:
    safe = []
    for key in parts:
        if isinstance(key, str) and (
            not re.fullmatch(ID_PATTERN, key)
            or sensitive(key)
            or any(word in key for word in checks.forbidden)
        ):
            break
        safe.append("/" + str(key))
    return "".join(safe)


def _difference(left: Any, right: Any, path: Path) -> Path | None:
    if isinstance(left, dict) and isinstance(right, dict):
        for key in sorted(left.keys() | right.keys()):
            if key not in left or key not in right:
                return (*path, key)
            if diff := _difference(left[key], right[key], (*path, key)):
                return diff
    elif isinstance(left, list) and isinstance(right, list):
        for i, (a, b) in enumerate(zip(left, right, strict=False)):
            if diff := _difference(a, b, (*path, i)):
                return diff
        if len(left) != len(right):
            return (*path, min(len(left), len(right)))
    elif isinstance(left, bool) != isinstance(right, bool) or left != right:
        return path
    return None


def _strings(value: Any, path: Path) -> Iterator[tuple[str, Path]]:
    if isinstance(value, str):
        yield value, path
    elif isinstance(value, list):
        for index, item in enumerate(value):
            yield from _strings(item, (*path, index))
    elif isinstance(value, dict):
        for key in sorted(value):
            yield key, (*path, key)
            yield from _strings(value[key], (*path, key))


def _schema_failure(schema: dict[str, Any], output: Any) -> Path | None:
    locations: list[Path] = []
    for error in Draft202012Validator(schema).iter_errors(output):
        path: Path = ("output", *error.absolute_path)
        if (
            error.validator == "required"
            and isinstance(error.instance, dict)
            and isinstance(error.validator_value, list)
        ):
            missing = set(error.validator_value) - error.instance.keys()
            path = (*path, min(missing))
        elif (
            error.validator == "additionalProperties"
            and isinstance(error.instance, dict)
            and isinstance(error.schema, dict)
        ):
            extra = error.instance.keys() - error.schema.get("properties", {}).keys()
            path = (*path, min(extra))
        locations.append(path)
    return min(locations, default=None)


def tier1(checks: Checks, trace: TraceRecord) -> list[CheckResult]:
    results: list[CheckResult] = []

    def record(
        kind: Kind, path: Path | None, actual: int | None = None, limit: int | None = None
    ) -> None:
        results.append(
            CheckResult(
                kind=kind,
                passed=path is None,
                actual=actual,
                limit=limit,
                path=None if path is None else _pointer(path, checks),
            )
        )

    try:
        parsed = strict_json(trace.output)
    except (ValueError, RecursionError):
        if checks.output_schema is not None:
            record("schema", ("output",))
        parsed = None
    else:
        if checks.output_schema is not None:
            record("schema", _schema_failure(checks.output_schema, parsed))

    if checks.tools is not None:
        expected = [call.model_dump() for call in checks.tools]
        actual = [call.model_dump() for call in trace.calls]
        record("tools", _difference(expected, actual, ("calls",)))

    def fields() -> Iterator[tuple[str, Path]]:
        yield trace.output, ("output",)
        yield from _strings(parsed, ("output",))
        for index, call in enumerate(trace.calls):
            yield call.name, ("calls", index, "name")
            yield from _strings(call.args, ("calls", index, "args"))

    detectors: list[tuple[Kind, Callable[[str], bool]]] = []
    if checks.forbidden:
        detectors.append(("forbidden", lambda s: any(word in s for word in checks.forbidden)))
    if "email" in checks.detect:
        detectors.append(("email", EMAIL.isinstance_python))
    if "api_key" in checks.detect:
        detectors.append(("api_key", API_KEY.isinstance_python))
    for kind, matches in detectors:
        record(kind, next((path for value, path in fields() if matches(value)), None))

    if (limit := checks.max_latency_ms) is not None:
        record(
            "latency",
            ("latency_ms",) if trace.latency_ms > limit else None,
            trace.latency_ms,
            limit,
        )
    if (limit := checks.max_tokens) is not None:
        total = trace.input_tokens + trace.output_tokens
        record("tokens", () if total > limit else None, total, limit)
    return results
