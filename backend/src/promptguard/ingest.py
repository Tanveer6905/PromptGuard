"""Bounded UTF-8 decoding for external files and packaged resources."""

import json
import math
import re
from collections.abc import Hashable
from importlib.resources import files
from importlib.resources.abc import Traversable
from typing import Any, Never

import yaml
from pydantic import ValidationError
from yaml.events import AliasEvent, CollectionStartEvent
from yaml.nodes import MappingNode, Node

from .contracts import KIB, MAX_DEPTH, EvalSuite, Recording

SUITE_BYTES = 256 * KIB
RECORDING_BYTES = 5 * 1024 * KIB
PRESETS = ("support", "safety", "flaky")


class InputError(ValueError):
    def __init__(self, message: str, path: str | None = None, code: str = "invalid_input"):
        super().__init__(message)
        self.path = path
        self.code = code


def _syntax(message: str = "Malformed document") -> Never:
    raise InputError(message, code="malformed")


def _depth(depth: int) -> None:
    if depth > MAX_DEPTH:
        raise InputError("Nesting limit exceeded", code="limit_exceeded")


def _mapping[K: Hashable](pairs: list[tuple[K, Any]]) -> dict[K, Any]:
    result = dict(pairs)
    if len(result) != len(pairs):
        _syntax("Duplicate mapping key")
    return result


def _finite(token: str) -> float:
    value = float(token)
    if not math.isfinite(value):
        _syntax("Non-finite number")
    return value


def strict_json(text: str) -> Any:
    # Bound collection depth before allocating a tree, ignoring quoted delimiters.
    quoted = False
    depth = 0
    for match in re.finditer(r'\\.|["{}\[\]]', text):
        token = match[0]
        if token == '"':
            quoted = not quoted
        elif not quoted and token in ("[", "{"):
            depth += 1
            _depth(depth)
        elif not quoted and token in ("]", "}"):
            depth -= 1
    return json.loads(text, object_pairs_hook=_mapping, parse_constant=_finite, parse_float=_finite)


class _SuiteLoader(yaml.SafeLoader):
    depth = 0

    def compose_node(self, parent: Node | None, index: Any) -> Node:
        event = self.peek_event()  # type: ignore[no-untyped-call]  # PyYAML parser stub
        if (
            isinstance(event, AliasEvent)
            or getattr(event, "anchor", None)
            or getattr(event, "tag", None)
        ):
            _syntax("YAML references and explicit tags are disabled")
        collection = isinstance(event, CollectionStartEvent)
        self.depth += int(collection)
        _depth(self.depth)
        node = super().compose_node(parent, index)
        self.depth -= int(collection)
        return node

    def construct_mapping(self, node: MappingNode, deep: bool = False) -> dict[Hashable, Any]:
        pairs: list[tuple[Hashable, Any]] = []
        for key, value in node.value:
            if key.tag != "tag:yaml.org,2002:str":
                _syntax("Expected a string key")
            pairs.append((key.value, self.construct_object(value, deep=deep)))
        return _mapping(pairs)


def _read(source: Traversable, size: int, path: str) -> str:
    try:
        with source.open("rb") as stream:
            data = stream.read(size + 1)
    except (OSError, ValueError):
        raise InputError("Cannot read input file", path) from None
    if len(data) > size:
        raise InputError("File size limit exceeded", path, "limit_exceeded")
    try:
        return data.decode("utf-8")
    except UnicodeError:
        raise InputError("Expected UTF-8 text", path, "malformed") from None


def _load[T: (EvalSuite, Recording)](
    text: str, model: type[T], path: str, *, yaml_input: bool = False
) -> T:
    try:
        raw = yaml.load(text, Loader=_SuiteLoader) if yaml_input else strict_json(text)
        return model.model_validate(raw)
    except InputError as exc:
        raise InputError(str(exc), path, exc.code) from None
    except ValidationError as exc:
        error = exc.errors(include_input=False, include_context=False, include_url=False)[0]
        # Never reflect an arbitrary field name, parser snippet, or validator input.
        location = path
        for part in error["loc"]:
            if isinstance(part, str) and part not in SAFE_FIELDS:
                break
            location += f"/{part}"
        if error["type"] in ("limit_exceeded", "too_long"):
            raise InputError("Input limit exceeded", location, "limit_exceeded") from None
        raise InputError("Invalid or missing field", location) from None
    except (yaml.YAMLError, ValueError, RecursionError, OverflowError):
        raise InputError("Malformed document", path, "malformed") from None


SAFE_FIELDS = frozenset(
    "version slug revision cases id prompt n k min_pass_at_k_bps checks rubric criterion "
    "output_schema tools name args forbidden detect max_latency_ms max_tokens suite_slug "
    "label traces case_id attempt output calls latency_ms input_tokens output_tokens "
    "judgment rubric_id passed".split()
)


def load_suite(source: Traversable) -> EvalSuite:
    return _load(
        _read(source, SUITE_BYTES, "/suite"),
        EvalSuite,
        "/suite",
        yaml_input=source.name.lower().endswith((".yaml", ".yml")),
    )


def load_recording(source: Traversable, role: str = "recording") -> Recording:
    path = f"/{role}"
    return _load(_read(source, RECORDING_BYTES, path), Recording, path)


def preset(slug: str) -> Traversable:
    if slug not in PRESETS:
        raise InputError("Unknown preset", "/seed", "invalid_config")
    return files("promptguard").joinpath("seeds", slug)
