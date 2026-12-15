"""The exception classes."""

from __future__ import annotations

from llmmend import LlmmendError, LlmmendJsonError
from llmmend._errors import LlmmendHttpError
from llmmend.json import Issue, SchemaIssue


def test_llmmend_error() -> None:
    error = LlmmendError("async_schema", "message")
    assert (error.code, str(error)) == ("async_schema", "message")


def test_json_error_is_a_value_error() -> None:
    error = LlmmendJsonError(
        "unparseable",
        "Cannot repair JSON: unparseable",
        [Issue(code="trailing_comma", at=1)],
        [SchemaIssue(message="m")],
        at=3,
        line=1,
        column=4,
    )
    assert isinstance(error, ValueError)
    assert isinstance(error, LlmmendError)
    assert error.issues == (Issue(code="trailing_comma", at=1),)
    assert error.schema_issues == (SchemaIssue(message="m"),)
    assert (error.at, error.line, error.column) == (3, 1, 4)
    bare = LlmmendJsonError("not_found", "Cannot extract JSON: not_found")
    assert (bare.issues, bare.schema_issues, bare.at, bare.line, bare.column) == (
        (),
        None,
        None,
        None,
        None,
    )


def test_http_error_lower_cases_headers() -> None:
    error = LlmmendHttpError(429, {"Retry-After": "2"}, "slow down")
    assert (error.code, str(error), error.status, error.body) == (
        "http_error",
        "HTTP 429",
        429,
        "slow down",
    )
    assert error.headers == {"retry-after": "2"}
