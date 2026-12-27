"""Strict V1 wire records. File parsing and cross-record validation live in ingest."""

import json
from datetime import UTC, datetime
from typing import Annotated, Any, Literal, Self
from uuid import UUID

from jsonschema import Draft202012Validator
from jsonschema.exceptions import SchemaError
from pydantic import (
    AfterValidator,
    BaseModel,
    ConfigDict,
    Field,
    JsonValue,
    field_validator,
    model_validator,
)
from pydantic_core import PydanticCustomError

from .patterns import ID_PATTERN, sensitive

KIB = 1024
MAX_TRACES = 1000
MAX_DEPTH = 20


def limit(condition: bool) -> None:
    if not condition:
        raise PydanticCustomError("limit_exceeded", "Input limit exceeded")


def public_id(value: str) -> str:
    if sensitive(value):
        raise ValueError("Unsafe identifier")
    return value


def text_limit(size: int, *, blank: bool = False) -> AfterValidator:
    def validate(value: str) -> str:
        limit(len(value.encode()) <= size)
        if not blank and not value.strip():
            raise ValueError("Blank text")
        return value

    return AfterValidator(validate)


Id = Annotated[str, Field(pattern=ID_PATTERN), AfterValidator(public_id)]
Measurement = Annotated[int, Field(ge=0, le=1_000_000_000)]
Revision = Annotated[int, Field(ge=1, le=2147483647)]
Count = Annotated[int, Field(ge=0)]
Attempts = Annotated[int, Field(ge=1, le=20)]
Bps = Annotated[int, Field(ge=0, le=10000)]
Object = dict[str, JsonValue]
Kind = Literal["schema", "tools", "forbidden", "email", "api_key", "latency", "tokens"]
Reason = Literal["regression", "policy"]
Tier2 = Literal["disabled", "skipped", "pass", "fail"]


class Record(BaseModel):
    model_config = ConfigDict(strict=True, extra="forbid", allow_inf_nan=False)


class Versioned(Record):
    version: Annotated[int, Field(ge=1, le=1)]


class ToolCall(Record):
    name: Annotated[str, Field(pattern=ID_PATTERN)]
    args: Object

    @field_validator("args")
    @classmethod
    def argument_size(cls, value: Object) -> Object:
        limit(
            len(json.dumps(value, ensure_ascii=False, separators=(",", ":")).encode()) <= 16 * KIB
        )
        return value


class Rubric(Record):
    id: Id
    criterion: Annotated[str, text_limit(2 * KIB)]


class Checks(Record):
    output_schema: Object | None = None
    tools: list[ToolCall] | None = Field(default=None, max_length=32)
    forbidden: list[Annotated[str, Field(min_length=1), text_limit(128, blank=True)]] = Field(
        default_factory=list, max_length=32
    )
    detect: list[Literal["email", "api_key"]] = Field(default_factory=list)
    max_latency_ms: Measurement | None = None
    max_tokens: Measurement | None = None

    @field_validator("output_schema")
    @classmethod
    def schema_subset(cls, value: Object | None) -> Object | None:
        if value is None:
            return None
        allowed = {
            "type",
            "properties",
            "required",
            "additionalProperties",
            "items",
            "enum",
            "const",
        }
        pending: list[Any] = [value]
        count = 0
        while pending:
            node = pending.pop()
            count += 1
            limit(count <= 128)
            if not isinstance(node, dict) or node.keys() - allowed:
                raise ValueError("Unsupported JSON Schema")
            if type(node.get("additionalProperties", True)) is not bool:
                raise ValueError("Invalid additionalProperties")
            props = node.get("properties", {})
            if not isinstance(props, dict):
                raise ValueError("Invalid properties")
            pending.extend(props.values())
            if "items" in node:
                pending.append(node["items"])
        try:
            Draft202012Validator.check_schema(value)
        except SchemaError:
            raise ValueError("Invalid JSON Schema") from None
        return value

    @model_validator(mode="after")
    def enabled(self) -> Self:
        if not (
            self.forbidden
            or self.detect
            or self.tools is not None
            or self.output_schema is not None
            or self.max_latency_ms is not None
            or self.max_tokens is not None
        ):
            raise ValueError("No enabled check")
        if len(set(self.forbidden)) != len(self.forbidden):
            raise ValueError("Duplicate literal")
        return self


class EvalCase(Record):
    id: Id
    prompt: Annotated[str, text_limit(8 * KIB)]
    n: Attempts
    k: Attempts
    min_pass_at_k_bps: Bps
    checks: Checks
    rubric: Rubric | None = None

    @model_validator(mode="after")
    def valid_k(self) -> Self:
        if self.k > self.n:
            raise ValueError("k exceeds n")
        return self


class EvalSuite(Versioned):
    slug: Id
    revision: Revision
    cases: list[EvalCase] = Field(min_length=1, max_length=100)

    @field_validator("cases")
    @classmethod
    def validate_cases(cls, cases: list[EvalCase]) -> list[EvalCase]:
        limit(sum(case.n for case in cases) <= MAX_TRACES)
        if len({case.id for case in cases}) != len(cases):
            raise ValueError("Duplicate case ID")
        return cases


class Judgment(Record):
    rubric_id: Id
    passed: bool


class TraceRecord(Record):
    case_id: Id
    attempt: Attempts
    output: Annotated[str, text_limit(64 * KIB, blank=True)]
    calls: list[ToolCall] = Field(max_length=32)
    latency_ms: Measurement
    input_tokens: Measurement
    output_tokens: Measurement
    judgment: Judgment | None = None


class Recording(Versioned):
    suite_slug: Id
    revision: Revision
    label: Id
    traces: list[TraceRecord] = Field(min_length=1, max_length=MAX_TRACES)


class CheckResult(Record):
    kind: Kind
    passed: bool
    path: str | None
    actual: Count | None
    limit: Measurement | None


class GradingResult(Record):
    case_id: Id
    attempt: Attempts
    latency_ms: Measurement
    input_tokens: Measurement
    output_tokens: Measurement
    tier1: list[CheckResult]
    rubric_id: Id | None
    tier2: Tier2
    passed: bool


class CaseScore(Record):
    c: Count
    n: Attempts
    k: Attempts
    numerator: Count
    denominator: Count
    min_pass_at_k_bps: Bps
    policy_passed: bool


class CaseResult(Record):
    case_id: Id
    score: CaseScore
    attempts: list[GradingResult]


class RunSummary(Record):
    run_id: UUID
    label: Id
    passed_cases: Count
    total_cases: Count


class Run(Record):
    summary: RunSummary
    cases: list[CaseResult]


class CaseDiff(Record):
    case_id: Id
    baseline: CaseResult
    candidate: CaseResult
    reasons: list[Reason]


class DiffReport(Versioned):
    suite_id: UUID
    slug: Id
    revision: Revision
    created_at: datetime
    baseline: RunSummary
    candidate: RunSummary
    cases: list[CaseDiff]
    gate: Literal["pass", "fail"]

    @field_validator("created_at")
    @classmethod
    def utc_only(cls, value: datetime) -> datetime:
        if value.utcoffset() != UTC.utcoffset(None):
            raise ValueError("Expected UTC")
        return value
