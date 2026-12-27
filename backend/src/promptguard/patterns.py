"""Fixed ASCII searches using Pydantic's linear-time Rust regex engine."""

from pydantic_core import SchemaValidator, core_schema

ID_PATTERN = r"^[a-z][a-z0-9_-]{0,63}$"


def _pattern(source: str) -> SchemaValidator:
    return SchemaValidator(core_schema.str_schema(pattern=source, regex_engine="rust-regex"))


EMAIL = _pattern(r"[a-zA-Z0-9._%+-]+@[a-zA-Z0-9.-]+\.[a-zA-Z]{2,}")
API_KEY = _pattern(r"(?:sk-|pg_test_)[A-Za-z0-9_-]{16,}")


def sensitive(value: str) -> bool:
    return EMAIL.isinstance_python(value) or API_KEY.isinstance_python(value)
